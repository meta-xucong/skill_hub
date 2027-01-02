"""Plan and render one optional dubbed edition. Source media and reviews stay immutable."""
from decimal import Decimal
import math
import re

from dialogue import stage_note
from dialogue_qa import transcript
from project import load, media, local, safeid, lock, insist, fingerprint
import tts_bailian as api
import voice_context
import series
from review_audio import source_info


def options(q):
    q.add_argument("--edit", required=True, help="原剪辑版本")
    q.add_argument("--config", default="tts.json", help="项目内的角色、表演与底轨配置")
    q.add_argument("--video", help="与该版一致的项目内成片，默认 motion.mp4，次选 film.mp4")
    mode = q.add_mutually_exclusive_group()
    mode.add_argument("--synthesize", action="store_true", help="已授权按所给上限送出缺少的台词")
    mode.add_argument("--cached-only", action="store_true", help="只用已取回语音重混")
    q.add_argument("--max-cny", help="新增请求的发送前估价上限，输出令牌按回执结算")
    q.add_argument("--voices-from",help="仅本次配音使用指定系列档案，旧工程不回写")
    single = q.add_mutually_exclusive_group()
    single.add_argument("--first", action="store_true", help="只试第一句，完整版复用同一条缓存")
    single.add_argument("--line",type=int,help="按字幕行号试听所在整句，编号从 1 开始")


def clean(s):
    insist(isinstance(s, str) and not re.search(r"(?i)sk-[a-z0-9_.-]{8,}|[<>]|[\x00-\x1f]", s),
           "台词、音色与指令只允许纯文本，不能带凭据")
    return stage_note(s.strip(), "TTS")


def number(v):
    insist(type(v) in (int, float) and math.isfinite(v), "时间、增益须为有限数字")
    return v


def align(plan, tl):
    """Match only unambiguous, verbatim runs of captions in one shot and one role."""
    shots = {s['id']: s for s in plan["shots"]}
    rows = tl["dialogue"]
    matches = {}
    for cut in tl["cuts"]:
        lines = shots.get(cut["id"], {}).get("lines", [])
        indices = [i for i,r in enumerate(rows) if cut["start"] <= r[0] < cut["stop"]]
        if not indices or not lines:
            continue
        pos = 0
        choices = {}
        for line in lines:
            wanted = transcript(line["say"])
            current, first = "", pos
            while pos < len(indices) and len(current) < len(wanted):
                r = rows[indices[pos]]
                if len(r) < 4 or r[3] != line["who"]:
                    break
                current += transcript(r[2])
                pos += 1
            if not current or current != wanted:
                choices.clear()
                break
            choices[indices[first]+1] = (indices[pos-1]+1, line)
        if pos == len(indices):
            matches.update(choices)
    return matches


def script(root, plan, tl, cfg, *, override=None):
    cast = cfg["voices"]
    insist(isinstance(cast, dict) and cast, "先为本次要配的角色选音色")
    cast = series.casting(root,cast,override)
    rate, total = tl["rate"], tl["frames"]
    rows = tl["dialogue"]
    notes = voice_context.effective(root, plan)
    if override:
        notes.update(override[0].get("voice_defaults",{}))
        notes.update(override[0].get("timbre_notes",{}))
    last = 0
    for r in rows:
        insist(len(r) >= 4 and r[3] and type(r[0]) is int and type(r[1]) is int
               and last <= r[0] < r[1] <= total, "每行需要起止帧和说话人，重叠对白请先分轨")
        last = r[1]
    matches = align(plan, tl)
    changes = dict(cfg.get("turns", {}))
    parts = []
    i = 1
    while i <= len(rows):
        r = rows[i-1]
        role = r[3]
        if role not in cast:
            i += 1
            continue
        default_end, line = matches.get(i, (i, {}))
        opt = changes.pop(str(i), {})
        insist(set(opt) <= {"through","window","duration","text","direction","pronunciation","gain_db","start","fit","rate","sync","pauses","use","seed"},
               "有无法识别的配音选项")
        end = opt.get("through", default_end)
        insist(type(end) is int and i <= end <= len(rows) and all(a[3] == role for a in rows[i-1:end]),
               "合并台词不能跨越其他角色")
        original = "".join(a[2] for a in rows[i-1:end])
        if end != default_end:
            line = {}
        text = clean(opt.get("text", line.get("say", original)))
        insist(transcript(text) and transcript(text) == transcript(original), "仅可调标点，改词需同步更新剧本与字幕")
        lo, hi = map(number, opt.get("window", [r[0]/rate, rows[end-1][1]/rate]))
        insist(0 <= lo < hi <= total/rate + 1e-7 and (not parts or parts[-1]["window"][1] <= lo),
               "换声区间重叠或越界")
        for j, a in enumerate(rows, 1):
            if i <= j <= end:
                insist(lo < a[1]/rate and hi > a[0]/rate, "换声区间和字幕错位")
            elif a[3] != role:
                insist(hi <= a[0]/rate or lo >= a[1]/rate, "换声区间覆盖了其他演员")
        speaker = cast[role]
        voice = clean(speaker["voice"])
        reading = [line.get("reading")] + [b.get("reading") for b in line.get("beats", [])]
        hints = [speaker.get("character", notes.get(role)), opt.get("direction", line.get("cue")), *reading]
        instruction = " ".join(clean(v) for v in hints if v)
        start = number(opt.get("start", lo))
        duration = number(opt["duration"]) if "duration" in opt else None
        insist(lo <= start < hi and (duration is None or 0 < duration <= hi-start+.001), "检查起声位置与可用时长")
        gain = number(opt.get("gain_db", speaker.get("gain_db", 0)))
        insist(-24 <= gain <= 12, "配音增益超出范围")
        body = api.build(text, voice, instruction, duration, opt.get("pronunciation"),
                         model=speaker["model"],seed=opt.get("seed",speaker.get("seed")))
        if "rate" in opt:
            insist(body["model"] != api.QWEN3, "Qwen3 TTS Flash 使用自然语速，不传 rate")
            speed = number(opt["rate"])
            insist(.5 <= speed <= 2, "源头语速应在 0.5 到 2 之间")
            body["input"]["rate"] = speed
        # 2.10 implicitly targeted the subtitle duration. Keep exact local receipts
        # (including uncertain requests) visible when reopening that edit.
        if duration is None and body["model"] == api.MODEL and not local(root,"private/tts/"+fingerprint(body)).exists():
            prior = dict(body,input=dict(body["input"],duration=round(hi-start,3)))
            if local(root,"private/tts/"+fingerprint(prior)).exists():
                body = prior
        fit = opt.get("fit", "natural")
        insist(fit in ("natural", "window"), "fit 仅支持 natural 或 window")
        sync = list(map(number,opt.get("sync",[start,hi])))
        insist(len(sync)==2 and lo<=sync[0]<sync[1]<=hi, "核对本地起止点与原声替换区间")
        pauses = []
        for a,b in opt.get("pauses",[]):
            insist(0<number(a)<number(b) and (not pauses or pauses[-1][1] < a), "核对回片停顿位置")
            pauses.append([a,b])
        use = opt.get("use")
        if use is not None:
            insist(len(use)==2 and 0<=number(use[0])<number(use[1]), "核对选用的回片秒数")
        insist(not (use and pauses), "选段和缩短停顿不能混用")
        parts.append(dict(private_source=speaker["private_source"],use=use,sync=sync,pauses=pauses,rows=[i,end], role=role, window=[lo,hi], start=start, fit=fit, gain_db=gain, body=body))
        i = end + 1
    insist(not changes, "有未匹配的 TTS 指令，请按首条字幕编号填写")
    insist(parts and {x["role"] for x in parts} == set(cast), "配音角色和剪辑表不匹配")
    return parts


def check_price(cost, limit):
    insist(limit and re.fullmatch(r"\d+(\.\d+)?", limit) and Decimal(limit)>=cost,
           f"缺少本次标价授权或上限不足，预计新增 {cost} 元，未发送")


def summary(root):
    bases = local(root, "private/tts")
    holds, received = [], []
    for path in sorted(bases.glob("*/receipt.json")):
        r = load(local(root,path))
        if r["state"] == "received":
            received.append(r)
        else:
            holds.append([path.parent.name[:10], r["state"]])
    prices = [api.amount(r) for r in received]
    meta = load(root/"project.json") if (root/"project.json").is_file() else {}
    return dict(received=len(received),models=series.models(meta), known_list_cny=str(sum((x for x in prices if x is not None),Decimal(0))),
                unpriced=prices.count(None), configured=local(root,"tts.json").is_file(), editions=sorted(
        x.parent.name for x in local(root,"edits").glob("*/tts.json")), unsettled=holds)


def make(root, args):
    with lock(root):
        return process(root, args)


def process(root, args):
    cfg = load(media(root,args.config))
    insist(len(args.version)<=40, "配音版本名过长")
    base = local(root,"edits/"+safeid(args.edit))
    dest = local(root,"edits/"+safeid(args.version))
    insist(base != dest and not dest.exists(), "选择尚未使用的配音版本名，保留原版和旧试听")
    tl = load(media(base,"timeline.json"))
    plan = load(root/"plan.json")
    profile = getattr(args,"voices_from",None)
    parts = script(root, plan, tl, cfg, override=series.prepare(profile) if profile else None)
    line = getattr(args,"line",None)
    preview = args.first or line is not None
    if args.first:
        parts = parts[:1]
    elif line is not None:
        parts = [p for p in parts if p["rows"][0] <= line <= p["rows"][1]]
        insist(len(parts)==1, "指定的字幕不在本次配音角色范围内")
    requests = {fingerprint(p["body"]):p["body"] for p in parts}
    outstanding = {k:v for k,v in requests.items() if api.cached(root,v) is None}
    cost = sum((api.estimate(v) for v in outstanding.values()), Decimal(0))
    models = {p["role"]:p["body"]["model"] for p in parts}
    public=[]
    for part in parts:
        data=dict(part["body"]["input"])
        if part["private_source"] or data["voice"].startswith(("cosyvoice-",part["body"]["model"]+"-")):
            data["voice"]="[本地定声]"
        public.append(dict(part,body=dict(part["body"],input=data)))
    result = dict(model=next(iter(models.values())) if len(set(models.values()))==1 else "mixed",
                  models=models,new_requests=len(outstanding),estimate_cny=str(cost),
                  cache_hits=sum(fingerprint(p["body"]) not in outstanding for p in parts),turns=public)
    if api.FLASH in models.values():
        result["pricing_note"]="输出令牌按回执计价。预算仅限发送前预估，单条实耗可能超出，不会自动续单。"
    if not (args.synthesize or args.cached_only):
        return dict(result, mode="offline", note="只核对发音、角色、时长与新增标价。确认授权后才能调用。")
    if cfg.get("finish"):
        insist(args.cached_only and not preview, "沿用外部响度母带时只允许本地复用整片")
    if args.cached_only:
        insist(not outstanding, "缺少缓存，未发起网络请求")
    elif outstanding:
        check_price(cost, args.max_cny)
    if not preview:
        try:
            import tts_mix
        except ImportError as exc:
            raise ValueError("先按安装指南准备 NumPy 和当前 Python 的音频环境") from exc
        insist(not local(root,"reviews/listen-"+args.version).exists(),"终混听审版本已存在，换一个配音版本名")
        scene = tts_mix.prepare(root, base, tl, cfg, args.video)
    output = []
    spent, remaining = Decimal(0),cost
    for digest, payload in requests.items():
        if digest in outstanding:
            insist(spent is not None and spent+remaining <= Decimal(args.max_cny),
                   "已取回的语音已缓存，计量不明或剩余预算不足，停止后续请求")
            take = api.fetch(root,payload)
            remaining -= api.estimate(payload)
        else:
            take = api.cached(root,payload)
        insist(take, "本地回片意外消失，请恢复")
        path, info = take
        price = api.amount(info)
        if digest in outstanding:
            spent = spent+price if price is not None else None
        output.append(dict(hash=digest, sha256=info["sha256"], characters=info.get("characters"),
                           model=payload["model"],list_cny=str(price) if price is not None else None,
                           new=digest in outstanding, request_id=info.get("request_id")))
    result.update(receipts=output, mode="synthesis" if outstanding else "local",
                  metered_list_cny=str(spent) if spent is not None else None)
    if outstanding and (spent is None or spent>Decimal(args.max_cny)):
        result["pricing_warning"]="实耗缺少计量或超出预估授权，请核对本次回执。"
    if preview:
        return dict(result, preview_input=source_info(root,path))
    result["project_usage_before_delivery"] = summary(root)
    return tts_mix.render(root,base,dest,tl,cfg,scene,result,parts=parts)
