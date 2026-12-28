"""One authored dialogue plan, rendered into Studio beats and native-video directions."""
import hashlib
import re
from dialogue_timing import estimate, number

PITCH = {"up": "相对本人上一段抬高声调", "down": "相对本人上一段压低声调", "level": "保持声区"}
ENERGY = {"burst": "突然发力", "restrained": "克制着说", "natural": "自然接话"}


def clean(s):
    return s.strip() if isinstance(s, str) else ""


def clock(shot):
    panels = shot.get("panels") or []
    cut = sum(number(p["seconds"],"panel.seconds",True) for p in panels) if panels else shot.get("edit_seconds", shot.get("seconds"))
    return number(cut,"edit_seconds",True)


def stage_note(value, name):
    if not isinstance(value,str) or not value.strip() or any(x in value for x in ("\n","\r","{{dialogue}}")):
        raise ValueError(name+" 请用一行简短的自然语言说明")
    if re.search(r"(?i)(?:[\x00-\x1f]|\{\{dialogue\}\}|https?://|\bfile:|[a-z]:[\\/]|(?:^|\s)(?:/|\.\.?[\\/]|\\\\)|\.(?:wav|mp3|m4a|mp4|flac|aac|ogg|opus|wma|aiff|mkv|mov|webm)\b|\bBearer\s+\S+|\bsk-[\w-]{16,})",value):
        raise ValueError(name+" 只写听感或读法，参考文件留在本地")
    return value.strip()


def acting(shot):
    """A short, playable scene direction. No prescribed emotion or time curve."""
    value = shot.get("performance_note")
    if value is None:
        return ""
    try:
        text = stage_note(value,"performance_note")
    except ValueError:
        raise ValueError("performance_note 只写一行表演提示，不带路径、链接或凭据") from None
    if any(len(l["say"]) >= 4 and l["say"] in text for l in shot.get("lines", [])):
        raise ValueError("表演提示不重复整句台词，原词留给说话者")
    return text


def delivery(beat):
    extra=[]
    if beat.get("voice_note"):
        extra.append("声线"+beat["voice_note"])
    if beat.get("reading"):
        extra.append("读音提示，"+beat["reading"])
    if not extra:
        return beat["delivery"]
    return "以下提示不念出，"+"，".join(x.rstrip("。，") for x in [*extra,beat["delivery"]] if x)


def flatten(shot, holds, voices=None):
    if voices is not None and not isinstance(voices,dict):
        raise ValueError("voice_notes 按说话人记录听感")
    voices=voices or {}
    introduced=set()
    items = []
    for i, line in enumerate(shot.get("lines", [])):
        base = f"L{i+1}"
        parts = line.get("beats", [line])
        directed = line.get("key") is True
        if not isinstance(parts, list) or not parts:
            raise ValueError(base+" 缺表演段")
        if "beats" in line and "".join(x.get("text","") for x in parts) != line["say"]:
            raise ValueError(base+" 各段 text 按原顺序拼接须与 say 完全一致，保留标点")
        for j, raw in enumerate(parts):
            tag = base+f".{j+1}" if "beats" in line else base
            text = raw["text"] if "beats" in line else line["say"]
            if not clean(text):
                raise ValueError(tag+" 缺原文")
            cue = clean(raw.get("cue")) or clean(line.get("cue"))
            face = clean(raw.get("face"))
            intent = clean(raw.get("subtext"))
            stress = clean(raw.get("stress"))
            pitch = clean(raw.get("pitch"))
            energy = clean(raw.get("energy"))
            avoid = raw.get("avoid", [])
            if isinstance(avoid, str):
                avoid = [avoid]
            if not isinstance(avoid, list):
                raise ValueError(tag+" avoid 需为字符串或列表")
            avoid = [clean(a) for a in avoid if clean(a)]
            key = directed or raw.get("key") is True or bool(energy or pitch)
            if pitch and pitch not in PITCH or energy and energy not in ENERGY:
                raise ValueError(tag+" 未知 pitch 或 energy")
            if pitch in ("up","down") and not any(a["speaker"] == line["who"] for a in items):
                holds.append(tag+" 需有同一人前段作音高参照，单段内部升降用 cue 描写")
            if stress and stress not in text:
                holds.append(tag+" 重音词须出自本段原词")
            gap = number(raw.get("pause_before_s",0),"pause_before_s")
            parts_of_cue = [f"先停 {gap:g} 秒" if gap else "", cue, PITCH.get(pitch), ENERGY.get(energy),
                            "重读“"+stress+"”" if stress else "", face]
            instruction = "，".join(x.rstrip("。，") for x in parts_of_cue if x)
            if key and not instruction:
                holds.append(tag+" 已标为关键表演，补充想要的演法")
            beat = dict(id=tag, speaker=line["who"], line=text, line_index=i, key=key, off=line.get("off",False),
                        delivery=instruction, subtext=intent, face=face, stress=stress, avoid=avoid,
                        cue=cue, pause_before_s=gap, pitch=pitch, energy=energy,
                        reaction=clean(raw.get("reaction",line.get("reaction") if j==len(parts)-1 else "")),
                        timing=clean(raw.get("timing",line.get("timing") if j==0 else "")))
            for k in ("cps","spoken_s"):
                if k in raw:
                    beat[k]=raw[k]
            # Notes apply to the actor, never to the spoken words or their length.
            if line["who"] in voices and line["who"] not in introduced:
                beat["voice_note"]=stage_note(voices[line["who"]],"voice_notes")
                introduced.add(line["who"])
            if "reading" in line and "beats" in line and any("reading" in x for x in parts):
                raise ValueError(base+" 整句或分段选择一处标明读音，以免重复或冲突")
            if "reading" in raw or (j==0 and "reading" in line):
                beat["reading"]=stage_note(raw.get("reading",line.get("reading")),tag+" reading")
            items.append(beat)
    return items


def plan(shot, voices=None):
    """Drafting works without a still. Only unresolved issues prevent a new take."""
    holds = []
    beats = flatten(shot, holds, voices)
    if not beats:
        return None
    sec = number(shot["seconds"],"seconds",True)
    edit = clock(shot)
    timing = estimate(beats,sec,edit,shot.get("lead_s",0),shot.get("tail_s",0),shot.get("rehearsal_s"))
    holds.extend(timing["holds"])
    offsets = timing["items"]
    panels = shot.get("panels") or []
    if panels:
        if "edit_seconds" in shot and abs(edit-number(shot["edit_seconds"],"edit_seconds",True))>.001:
            holds.append("分镜秒数之和与 edit_seconds 不一致，统一入片时长")
        pos, offsets, ids = 0, [], []
        for idx, panel in enumerate(panels):
            span = number(panel["seconds"],"panel.seconds",True)
            refs = panel.get("line_ids",list(range(len(shot["lines"]))) if len(panels)==1 else [])
            ids.extend(refs)
            group = [b for b in beats if b["line_index"] in refs]
            if group and pos >= sec:
                holds.append("对白分镜位于生成时长之外")
            elif group and len(panels)==1:
                offsets.extend(timing["items"])
            elif group:
                end = min(sec,edit)
                part = estimate(group,min(span,sec-pos),lead_s=max(0,timing["lead_s"]-pos),
                                tail_s=max(0,min(pos+span,sec)-end+timing["tail_s"]))
                holds += [str(panel["id"])+" "+x for x in part["holds"]]
                offsets.extend([dict(x,start=round(pos+x["start"],4),end=round(pos+x["end"],4)) for x in part["items"]])
            pos += span
        if ids != list(range(len(shot["lines"]))):
            raise ValueError("分镜 line_ids 需按序且各用一次")
    for item,b in zip(offsets,beats):
        b.update(start=item["start"],end=item["end"])
    if panels and offsets:
        timing["required_s"] = max(timing["required_s"],round(offsets[-1]["end"]+timing["tail_s"],4))
    timing["items"] = offsets
    timing["holds"] = list(dict.fromkeys(holds))
    result = dict(beats=beats,timing=timing)
    if acting(shot):
        result["performance_note"] = acting(shot)
    return result


def directions(info, index):
    """Keep audience text independent of editorial instructions."""
    selected = [b for b in info["beats"] if b["line_index"]==index]
    phrases = []
    for j,b in enumerate(selected):
        value = "，".join(x.rstrip("。，") for x in (b.get("timing"), delivery(b)) if x)
        if b["reaction"] and len(selected)>1 and j<len(selected)-1:
            value += "，"+b["reaction"].rstrip("。")
        if len(selected)>1 and value:
            value = f"第{j+1}段"+value
        if b["subtext"]:
            value += "，意在"+b["subtext"].rstrip("。")
        if value: phrases.append(value)
    return "。".join(phrases)+"。" if phrases else ""


def final_text(shot, draft, dialogue_block, info):
    """Always audit the exact text used by quote, multipart submit and the review file."""
    raw = shot.get("final_prompt",draft)
    if not isinstance(raw,str) or not raw.strip():
        raise ValueError("最终提示词为空")
    if raw.count("{{dialogue}}")>1 or ("{{dialogue}}" in raw and not info):
        raise ValueError("{{dialogue}} 只能在有对白的镜头使用一次")
    prompt = raw.replace("{{dialogue}}",dialogue_block).strip()
    errors = []
    note = acting(shot)
    if note and note not in prompt:
        prompt = "表演提示，不念出。"+note+"\n"+prompt
    if note and prompt.count(note) != 1:
        errors.append("表演提示重复或缺失，核对实际正文")
    if info:
        # Compare the sent words, without trying to infer emotion from keywords.
        rest = prompt.replace(dialogue_block,"",1) if dialogue_block else prompt
        pos = 0
        for i,l in enumerate(shot["lines"]):
            at = prompt.find(l["say"],pos)
            if at < 0:
                errors.append("最终稿台词遗漏或顺序改变")
                break
            pos = at+len(l["say"])
            if dialogue_block not in prompt and clean(l.get("cue")) and clean(l["cue"]) not in prompt:
                errors.append(f"L{i+1} 送拍稿未保留已审语气，改用 {{{{dialogue}}}} 或同步修订导演稿")
        scoped = any("beats" in l for l in shot["lines"]) or any(
            b.get("voice_note") or b.get("reading") or b["key"] or b["face"] or b["stress"] or b["subtext"] or b["pause_before_s"] or b["timing"]
            for b in info["beats"])
        if scoped and dialogue_block not in prompt:
            errors.append("关键表演段必须原样随台词送拍，使用 {{dialogue}} 插入")
        if dialogue_block and prompt.count(dialogue_block)>1:
            errors.append("最终稿重复插入对白")
        if any(len(l["say"])>=4 and l["say"] in rest for l in shot["lines"]) and dialogue_block in prompt:
            errors.append("最终稿对白块外重复原词")
        if re.search(r"(?:所有人|全体|所有角色|全员)全程(?:保持)?(?:沉默|闭口|不说话)|全片无对白|全程无对白", rest):
            errors.append("静默要求与同期对白冲突，限定不说话的角色或时间段")
    return prompt,hashlib.sha256(prompt.encode("utf-8")).hexdigest(),errors
