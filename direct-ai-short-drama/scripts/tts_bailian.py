"""One Beijing DashScope speech request at a time. No SDK, redirects or implicit retries."""
import base64
from decimal import Decimal
import json
import os
import re
from urllib import request, error
import wave
import io

from project import fingerprint, insist, local, now, save, sha, load

MODEL = "qwen-audio-4-tts"
FLASH = "qwen-audio-3.1-tts-flash"
COSY = "cosyvoice-v3.5-plus"
QWEN3 = "qwen3-tts-flash"
RATE = 24000
PRICE = Decimal("0.00014")  # estimate in CNY per input unit, Beijing, before discounts
MAX_BYTES = 12 * 1024 * 1024


def setting(name):
    value = os.getenv(name, "").strip()
    if not value and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as reg:
                value = winreg.QueryValueEx(reg, name)[0].strip()
        except OSError:
            pass
    return value


def endpoint(model=None):
    space = setting("DASHSCOPE_WORKSPACE_ID")
    if space:
        insist(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", space), "业务空间 ID 无效")
    host = space + ".cn-beijing.maas.aliyuncs.com" if space else "dashscope.aliyuncs.com"
    if model == QWEN3:
        return "https://" + host + "/api/v1/services/aigc/multimodal-generation/generation"
    return "https://" + host + "/api/v1/services/audio/tts/SpeechSynthesizer"


def units(text):
    return sum(2 if '\u3400' <= c <= '\u9fff' or '\U00020000' <= c <= '\U000323af' or '\uf900' <= c <= '\ufaff' else 1 for c in text)


PRICES = {MODEL: PRICE, COSY: Decimal("0.00015"), QWEN3: Decimal("0.00008")}


def amount(receipt):
    model = receipt.get("model", MODEL)
    if model == FLASH:
        meter = receipt.get("meter") or {}
        x,y = meter.get("input_tokens"),meter.get("output_tokens")
        if all(type(i) is int and i >= 0 for i in (x,y)):
            return Decimal("0.0000015")*x + Decimal("0.000012")*y
    elif model in PRICES:
        n = receipt.get("characters")
        if type(n) is int and n >= 0:
            return PRICES[model] * n
    return None


def estimate(body):
    """Local reserve only. Output tokens are unknown until the provider replies."""
    model, data = body["model"], body["input"]
    if model != FLASH:
        return PRICES[model]*units(data["text"])
    # Over-reserve short spoken lines. Never set a target duration for billing.
    n = len(data["text"])
    meter = dict(input_tokens=len(json.dumps(data,ensure_ascii=False).encode("utf8")),
                 output_tokens=int(50 + 15*n/data.get("rate",1)))
    return amount(dict(model=model,meter=meter))


def build(text, voice, instruction, duration=None, readings=None, *, model=MODEL, seed=None):
    insist(model in (MODEL,FLASH,COSY,QWEN3), "当前不支持此百炼模型，请按档案核对")
    insist(isinstance(voice,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", voice)
           and not voice.lower().startswith("sk-"), "无效音色 ID")
    if voice.startswith("cosyvoice-"):
        insist(voice.startswith(model+"-"),"音色和模型不匹配")
    if model == QWEN3:
        insist(seed is None and duration is None and not readings and not voice.startswith("cosyvoice-"),
               "Qwen3 TTS Flash 使用预置音色和自然时长，不支持指定种子、时长或读音表")
        return dict(model=model, input=dict(text=text, voice=voice, language_type="Chinese"))
    data = dict(text=text, voice=voice, format="pcm", sample_rate=RATE, word_timestamp_enabled=True)
    if seed is not None:
        insist(type(seed) is int and 0 <= seed <= 65535, "seed 须为 0 到 65535 的整数")
        data["seed"] = seed
    if instruction:
        data["instruction"] = instruction
    if duration is not None:
        insist(model == MODEL, "该音源不支持 duration，请让它自然说完")
        insist(0 < duration <= 60, "目标配音时长须在 0 至 60 秒内")
        data["duration"] = round(duration, 3)
    if readings:
        values = []
        for word, phones in readings.items():
            insist(word and word in text and len(word) == len(phones.split()) and
                   all(re.fullmatch("[a-zv]+[1-5]", p) for p in phones.split()), "检查指定词和带数字声调的拼音")
            values.append({word: phones})
        data["hot_fix"] = {"pronunciation": values}
    return dict(model=model, input=data)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Rejected(ValueError):
    pass


def safe_code(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{0,72}", value) and not value.startswith("sk-") else "unspecified"


def decode(lines, *, qwen3=False):
    pcm, timing = bytearray(), {}
    meter = {}
    rid = None
    done = False
    for line in lines:
        if not line.startswith(b"data:"):
            continue
        chunk = line[5:].strip()
        if chunk == b"[DONE]":
            break
        event = json.loads(chunk)
        if event.get("code") and not event.get("output"):
            raise ValueError("流返回错误 " + safe_code(event["code"]))
        rid = event.get("request_id") or rid
        usage = event.get("usage") or {}
        for k in ("characters","input_tokens","output_tokens","total_tokens"):
            if type(usage.get(k)) is int and usage[k] >= 0:
                meter[k] = usage[k]
        out = event.get("output") or {}
        sentence = out.get("sentence") or {}
        if sentence.get("words"):
            timing[str(sentence.get("index", 0))] = [
                {k: w.get(k) for k in ("text", "begin_time", "end_time")} for w in sentence["words"]]
        payload = (out.get("audio") or {}).get("data")
        if payload:
            pcm.extend(base64.b64decode(payload, validate=True))
            insist(len(pcm) <= MAX_BYTES, "音频超过单句限制")
        if out.get("finish_reason") == "stop":
            done = True
            break
    insist(done and len(pcm) >= 960 and not len(pcm) % 2 and any(pcm), "未收到完整的 PCM 音频或流未结束")
    if qwen3 and pcm.startswith(b"RIFF"):
        # The stream uses placeholder lengths until the provider sends stop.
        streaming = (pcm[4:8] == bytes.fromhex("bfffff7f") and pcm[36:44] == bytes.fromhex("646174619bffff7f"))
        with wave.open(io.BytesIO(pcm), "rb") as f:
            insist((f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, RATE), "音频格式与角色配音不一致")
            count = f.getnframes()
            if streaming:
                count = (len(pcm)-44)//2
            pcm = f.readframes(min(count,MAX_BYTES//2))
            insist(960 <= len(pcm) == 2*count and any(pcm), "缺少完整的波形数据")
    insist(not pcm.startswith((b"RIFF", b"ID3", b"OggS", b"fLaC")), "返回编码与请求不一致")
    req = rid if isinstance(rid,str) and re.fullmatch(r"[a-fA-F0-9-]{6,72}",rid) else None
    return bytes(pcm), dict(characters=meter.get("characters"), meter=meter, request_id=req, words=timing)


def synthesize(payload, key):
    qwen3 = payload.get("model") == QWEN3
    req = request.Request(endpoint(QWEN3) if qwen3 else endpoint(), data=json.dumps(payload, ensure_ascii=False).encode(),
              headers={"Authorization":"Bearer " + key, "Content-Type":"application/json", "X-DashScope-SSE":"enable"})
    try:
        with request.build_opener(NoRedirect()).open(req, timeout=65) as response:
            if "application/json" in response.headers.get("Content-Type", ""):
                obj = json.loads(response.read(65536))
                raise ValueError("合成未返回请求的音频流 " + safe_code(obj.get("code")))
            return decode(response, qwen3=True) if qwen3 else decode(response)
    except error.HTTPError as exc:
        try:
            code = safe_code(json.loads(exc.read(16384)).get("code"))
        except Exception:
            code = "unspecified"
        cls = Rejected if exc.code in (400,401,402,403,404,422,429) else ValueError
        raise cls(f"百炼 HTTP {exc.code} {code}") from None


def cached(root, payload):
    key = fingerprint(payload)
    folder = local(root, "private/tts/" + key)
    receipt = folder / "receipt.json"
    if not receipt.exists():
        insist(not folder.exists(), "有未完成的语音请求，请先核实原单")
        return None
    r = load(receipt)
    insist(r["state"] == "received" and r["hash"] == key, f"语音 {key[:10]} 状态 {r['state']}，先查原单，禁止重复发送")
    path = local(root, folder / "take.wav")
    insist(path.is_file() and sha(path) == r["sha256"], "语音缓存有变化，先恢复原件")
    return path, r


def fetch(root, payload):
    previous = cached(root, payload)
    if previous:
        return previous
    key = setting("DASHSCOPE_API_KEY")
    insist(key and not re.search(r"[\s\x00-\x1f]", key) and key.isascii(), "请在本地配置北京地域 DASHSCOPE_API_KEY")
    endpoint()
    digest = fingerprint(payload)
    folder = local(root, "private/tts/" + digest)
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / "take.wav"
    rec = folder / "receipt.json"
    meta = dict(state="pending", hash=digest, at=now(), model=payload["model"], estimated_units=units(payload["input"]["text"]))
    save(rec, meta)
    try:
        pcm, fields = synthesize(payload, key)
        with wave.open(str(path), "wb") as f:
            f.setparams((1, 2, RATE, 0, "NONE", ""))
            f.writeframes(pcm)
        meta.update(fields, state="received", sha256=sha(path))
        save(rec, meta, True)
        return path, meta
    except Exception as exc:
        why = str(exc) if type(exc) in (Rejected, ValueError) and str(exc).startswith(("百炼 HTTP ", "流返回错误 ", "合成未返回")) else type(exc).__name__
        save(rec, dict(meta, state="rejected" if isinstance(exc, Rejected) else "unknown", issue=why), True)
        raise ValueError(f"{why}，语音 {digest[:10]} 已停止。先核实该请求，不自动重发") from None
