"""Make a local listening copy of the actual export. No TTS and no automatic verdict."""
from dialogue_qa import transcript
from dialogue import stage_note
from local_media import main_stream, run, streams
from project import fingerprint, insist, load, local, media, rev, safeid, save, sha
import voice_context


def script(plan, timeline):
    """Preserve even reused dialogue. Exact text alignment tolerates new subtitle breaks."""
    shots = {s["id"]: s for s in plan.get("shots", [])}
    order = list(dict.fromkeys(c.get("id") for c in timeline.get("cuts", []) if c.get("id") in shots))
    turns = []
    for key in (order or shots):
        for line in shots[key].get("lines", []):
            parts = line.get("beats") or []
            if parts:
                insist("".join(b["text"] for b in parts) == line["say"], "表演分段与原词不一致")
            if "reading" in line and any("reading" in part for part in parts):
                raise ValueError("请在整句或对应语段中只指定一次读音")
            scoped = parts if any("reading" in part for part in parts) else [line]
            for part in scoped:
                cues = [stage_note(part["reading"], "reading")] if "reading" in part else []
                turns.append(dict(shot=key, speaker=line["who"], text=part["text"] if parts and part is not line else line["say"],
                                  readings=cues, voice=plan.get("voice_notes", {}).get(line["who"], "")))
    return turns


def guide(plan, timeline, offset=0):
    """When words change, leave mappings unknown rather than guess from shot position."""
    turns = script(plan, timeline)
    rows = timeline.get("dialogue", [])
    fps = timeline["rate"]
    insist(fps > 0 and timeline["frames"] > 0, "剪辑时间线不完整")
    ranges = []
    pos = 0
    for turn in turns:
        length = len(transcript(turn["text"]))
        if length:
            ranges.append((pos, pos+length, turn))
        pos += length
    original = "".join(transcript(t["text"]) for t in turns)
    rendered = "".join(transcript(r[2]) for r in rows)
    aligned = bool(original and original == rendered)
    notes = []
    if not aligned:
        notes.append("台本与字幕未能逐字对应。保留原词提示，按终混核查删改、画外音与角色，不猜说话人。")
    result = []
    pos = 0
    previous = 0
    first = 0
    for i,row in enumerate(rows,1):
        a,b,words = row[:3]
        insist(type(a) is int and type(b) is int and previous <= a < b <= timeline["frames"], "对白帧越界或重叠")
        previous = b
        declared = row[3] if len(row) >= 4 else ""
        length = len(transcript(words))
        overlaps = []
        if aligned and length:
            while first < len(ranges) and ranges[first][1] <= pos:
                first += 1
            j = first
            while j < len(ranges) and ranges[j][0] < pos+length:
                overlaps.append(ranges[j][2])
                j += 1
        pos += length
        people = list(dict.fromkeys(t["speaker"] for t in overlaps))
        conflict = len(people)>1 or (declared and people and declared not in people)
        if conflict:
            notes.append(f"第 {i} 条含多位角色或署名冲突，回看谁在开口。")
        who = declared or (people[0] if len(people)==1 else "")
        start = round(a/fps-offset,6)
        end = round(b/fps-offset,6)
        if start < 0:
            notes.append(f"第 {i} 条起点早于音轨，核查首字。")
        result.append(dict(index=i, frames=[a,b], audio_s=[max(0,start),max(0,end)], text=words,
                           speaker=who, script_speakers=people, voice=plan.get("voice_notes",{}).get(who,""),
                           readings=list(dict.fromkeys(c for t in overlaps for c in t["readings"]))))
    return dict(text_aligned=aligned, script=turns, cues=result, review=notes)


def snapshot(root, edit, video):
    folder = local(root,"edits/"+safeid(edit))
    path = media(root,video)
    tl = media(folder,"timeline.json")
    sub = folder/"film.srt"
    plan = voice_context.resolved(root,load(root/"plan.json"))
    timeline = load(tl)
    audio_video = streams(path)
    a,v = (main_stream(audio_video,kind) for kind in ("audio","video"))
    insist(a and v, "终混听审需要成片的主画面和声音")
    offset = float(a.get("start_time",0))-float(v.get("start_time",0))
    if v.get("duration") is not None:
        insist(abs(float(v["duration"])*timeline["rate"]-timeline["frames"])<=1,
               "视频与所选终剪的时长不同，请核对剪辑版本")
    info = guide(plan,timeline,offset)
    bind = dict(edit=edit, video_sha256=sha(path), timeline_sha256=sha(tl),
                subtitle_sha256=sha(media(folder,"film.srt")) if sub.exists() else None,
                guide_sha256=fingerprint(info), audio_stream=a["index"])
    return path,bind,info


def make(root, edit, video, version):
    path,bind,info = snapshot(root,edit,video)
    dst = rev(root,"reviews",version)
    audio = dst/"mix.wav"
    run("ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe","-i",path,
        "-map",f"0:{bind['audio_stream']}","-vn","-sn","-dn","-map_metadata","-1",
        "-c:a","pcm_s24le","-n",audio)
    insist(snapshot(root,edit,video)[1]==bind,"导出、剪辑或声音设定在提取时变化，重新核对")
    sheet = save(dst/"mix.json",dict(binding=bind, wav_sha256=sha(audio), **info))
    return dict(audio=str(audio), guide=str(sheet), version=version, review_only=True,
                lines=len(info["cues"]), review=info["review"],
                next="先完整盲听 mix.wav，再查 mix.json，回看实际成片。确认后 deliver 带 --listened 和本次版本名，随原有说明记下实听结论。")


def confirm(root, edit, video, version):
    folder = local(root,"reviews/"+safeid(version))
    sheet = load(media(folder,"mix.json"))
    _,bind,info = snapshot(root,edit,video)
    insist(sheet["binding"]==bind and all(sheet.get(k)==v for k,v in info.items()),
           "成片、时间线、字幕、声线、读法或听审提示有变，请针对当前成片重新听审")
    insist(sheet["wav_sha256"]==sha(media(folder,"mix.wav")),"试听声音已变，请重新从成片提取")
    return dict(review=version, **bind, wav_sha256=sheet["wav_sha256"],
                evidence="交付者声明已听该版，见 review.txt。文件校验仅用于确认版本。")
