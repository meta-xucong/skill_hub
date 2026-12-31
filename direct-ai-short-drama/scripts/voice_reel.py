"""Local audio-only comparisons. Never upload a reference or infer identity."""
import array
import math
import random
import sys
import wave

from compare_takes import describe, tracks
from dialogue_qa import samples
from dialogue_timing import number
from project import insist, load, media, rev, safeid, save, sha
from review_audio import source_info

RATE = 48000


def options(q):
    mode = q.add_mutually_exclusive_group(required=True)
    mode.add_argument("--edit", help="用 edits 下的时间线版本选对白")
    mode.add_argument("--part", action="append", nargs=3, metavar=("FILE", "IN", "OUT"),
                      help="不同剪点时手选同一句，每个候选一段，秒数从音轨起算")
    q.add_argument("--source", action="append", help="与该时间线对齐的成片，多个版本重复指定")
    q.add_argument("--speaker", help="按时间线中的说话人筛选")
    q.add_argument("--context", help="对白两端保留的上下文秒数，止于相邻角色")
    q.add_argument("--anchor", nargs=3, metavar=("FILE", "IN", "OUT"), help="可选本地对照声音，先听")


def spans(timeline, speaker, context):
    rate = number(timeline["rate"], "rate", True)
    length = number(timeline["frames"], "frames", True) / rate
    rows = []
    for row in timeline["dialogue"]:
        insist(isinstance(row, list) and len(row) >= 3, "时间线对白格式错误")
        start, end = (number(t, "对白帧") / rate for t in row[:2])
        who = row[3] if len(row) > 3 else ""
        insist(0 <= start < end <= length and (not rows or start >= rows[-1][1]),
               "时间线有重叠、倒置或越界，请用 --part 手选听段")
        rows.append((start, end, who))
    result = []
    for i, (start, end, who) in enumerate(rows):
        if speaker and who != speaker:
            continue
        prev = rows[i - 1] if i else None
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        left = max(0, start-context, prev[1] if prev and (not who or prev[2] != who) else 0)
        right = min(length, end+context, nxt[0] if nxt and (not who or nxt[2] != who) else length)
        if prev and who and prev[2] == who and result[-1][1] >= left:
            result[-1] = (result[-1][0], right)
        else:
            result.append((left, right))
    insist(result, "没有对应的对白，请核对说话人或改用 --part")
    return result, length, rate


def source(root, part, timeline=None):
    if timeline:
        path, track, _, offset, _ = tracks(root, part)
        insist(track, "需要实际音轨")
        windows, length, rate = timeline
        insist(abs(offset) <= 1/rate and track.get("duration") is not None and
               abs(float(track["duration"])+offset-length) <= 1/rate,
               "音轨与剪辑时长或起点不符，请用 --part 手选听段")
        windows = [(max(0, a-offset), min(float(track["duration"]), b-offset)) for a,b in windows]
    else:
        path, track, _, start, end, _, _ = describe(root, part)
        insist(track, "需要实际音轨")
        windows = [(start, end)]
    digest = sha(path)
    sections = []
    for a,b in windows:
        raw, _ = samples(path, (a,b), analyze=False)
        insist(len(raw) == round(b*RATE)-round(a*RATE) and raw, "截取到的音轨不完整")
        power = sum(v*v for v in raw)
        insist(power > 0 and math.isfinite(power), "选段静音或采样无效，检查原片与时间")
        sections.append((raw, power))
    insist(sha(path) == digest, "制作期间素材有变动")
    level = math.sqrt(sum(p for _,p in sections) / sum(len(x) for x,_ in sections))
    return dict(path=path.relative_to(root.resolve()).as_posix(), sha256=digest, windows=windows,
                level=level, peak=max(max(map(abs,x)) for x,_ in sections), audio=[x for x,_ in sections])


def check_sibling(root, name, timeline):
    # Equal duration alone does not imply that the speakers enter on the same frames.
    source_path = media(root, name)
    if source_path.parent.parent != (root/"edits").resolve():
        return None
    other = source_path.parent/"timeline.json"
    if not other.is_file():
        return None
    other = media(root, other)
    digest = sha(other)
    data = load(other)
    def layout(t):
        return t["rate"], t["frames"], [(r[0],r[1],r[3] if len(r)>3 else "") for r in t["dialogue"]]
    insist(layout(data)==layout(timeline),"版本的对白时间或说话人不同，请用 --part 各自选段")
    return other, digest


def make(root, args):
    bound = {}
    if args.edit:
        insist(args.source, "按剪辑选段需 --source 指定成片")
        path = media(root, "edits/"+safeid(args.edit)+"/timeline.json")
        digest = sha(path)
        timeline = load(path)
        windows = spans(timeline, args.speaker, number(args.context if args.context is not None else .2, "context"))
        checked = [check_sibling(root,name,timeline) for name in args.source]
        candidates = [source(root, name, windows) for name in args.source]
        insist(all(not p or sha(p[0])==p[1] for p in checked),"选段期间候选时间线变化")
        insist(sha(path) == digest, "时间线已改变")
        bound = dict(edit=args.edit, timeline_sha256=digest, speaker=args.speaker)
    else:
        insist(not args.source and not args.speaker and args.context is None, "手选听段只用 --part 和可选的 --anchor")
        candidates = [source(root, p) for p in args.part]
    keys = [(c["sha256"],c["windows"]) for c in candidates]
    insist(len(keys) == len({(s,tuple(w)) for s,w in keys}), "重复的声音与起止点")
    anchor = source(root, args.anchor) if args.anchor else None
    all_sources = candidates + ([anchor] if anchor else [])
    # One RMS gain per rendition. Preserve differences across turns, pauses and consonants.
    target = min(c["level"]/max(1, c["peak"]) for c in all_sources)
    for c in all_sources:
        c["gain"] = target/c["level"]
    folder = rev(root, "reviews", args.version)
    audio = folder/"blind.wav"
    public, answer = [], []
    rng = random.SystemRandom()
    with wave.open(str(audio), "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", ""))
        def write(c, index, group, slot):
            if public:
                gap = .65 if group != public[-1]["group"] else .32
                out.writeframes(b"\0\0" * round(RATE*gap))
            start = out.tell()
            pcm = array.array("h", (round(v * 32767 * c["gain"]) for v in c["audio"][index]))
            if sys.byteorder != "little":
                pcm.byteswap()
            out.writeframes(pcm.tobytes())
            public.append(dict(group=group, slot=slot, start_sample=start, end_sample=out.tell()))
            answer.append(dict(group=group, slot=slot, file=c["path"], sha256=c["sha256"],
                               window=c["windows"][index], gain=c["gain"]))
        if anchor:
            write(anchor, 0, 0, "reference")
        for index in range(len(candidates[0]["windows"])):
            order = list(candidates)
            rng.shuffle(order)
            for pos,c in enumerate(order, 1):
                write(c, index, index+1, pos)
    checksum = sha(audio)
    save(folder/"listen.json", dict(rate=RATE, audio_sha256=checksum, clips=public))
    save(folder/"reveal.json", dict(**bound, audio_sha256=checksum, clips=answer))
    return dict(review_only=True, audio=str(audio), marks=str(folder/"listen.json"),
                preview_input=source_info(root,audio,checksum),
                groups=len(candidates[0]["windows"]), per_group=len(candidates),
                note="每组独立打乱。先记组号、位置和实听差异，再打开 reveal.json。各版整段匹配均方根电平，最终回听原混音。")
