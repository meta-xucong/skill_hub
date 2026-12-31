"""Local dailies. Compare continuous excerpts, preserving internal timing and dynamics."""
import json

from dialogue_qa import samples, acoustic, relative
from dialogue_timing import number
from local_media import run, probe, main_stream
from project import rev, save, media, sha, insist, read, HOME
from review_audio import source_info


def tracks(root, name):
    src = media(root, name)
    data = probe(src, "-show_format", "-show_streams")
    audio, video = (main_stream(data["streams"], k) for k in ("audio", "video"))
    insist(audio or video, "素材没有可用的声画轨")
    base = float(data["format"].get("start_time", 0))
    offset = float((audio or video).get("start_time", base)) - base
    return src, audio, video, offset, data["format"]


def describe(root, args, *, whole=False):
    name, *marks = args
    if whole:
        src,audio,video,offset,fmt=tracks(root,name)
        duration=number(fmt.get("duration") or (audio or video).get("duration"),"原件时长",True)
        # No seek and no cut: the primary tracks may start or finish at different times.
        return src,audio,video,0,duration,None,[(0,duration)]
    insist(marks and len(marks) % 2 == 0, "每段提供成对的起止秒数")
    src, audio, video, offset, fmt = tracks(root, name)
    times = [number(t, "选段时间") for t in marks]
    windows = list(zip(times[::2], times[1::2]))
    insist(all(s < e for s,e in windows) and times == sorted(times), "选段倒置或重叠")
    # Same timebase as audition (audio sample zero). A silent take uses video zero.
    track = audio or video
    start, end = times[0], times[-1]
    if track.get("duration") is not None:
        insist(end <= float(track["duration"])+.001, "选段超过所用主轨")
    elif fmt.get("duration") is not None:
        insist(end+offset <= float(fmt["duration"])+.001, "选段超出素材")
    return src, audio, video, start, end, offset, windows


def preview(path, target, a, v, start, end, offset):
    # Preserve VFR presentation times. Never time-stretch, freeze or pad.
    cmd = ["-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe","-i",path]
    if offset is not None:
        cmd += ["-ss",format(start+offset,".9f"),"-t",format(end-start,".9f")]
    cmd += ["-map_metadata","-1","-map_chapters","-1","-sn","-dn"]
    if v:
        cmd += ["-map",f"0:{v['index']}","-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v","libx264","-crf","16","-preset","veryfast","-pix_fmt","yuv420p",
                "-fps_mode","vfr","-movflags","+faststart"]
    if a:
        cmd += ["-map",f"0:{a['index']}","-c:a","aac" if v else "pcm_s16le","-ar","48000","-ac","1"]
        if v:
            cmd += ["-b:a","192k"]
    run("ffmpeg",*cmd,"-n",target)
    d = probe(target,"-show_format","-show_streams")
    for kind, track in (("audio",a),("video",v)):
        if track:
            insist(main_stream(d["streams"],kind), "所选区间缺少 "+kind+"，复核起点和时长")
    if not v:
        return []
    run("ffmpeg","-v","error","-nostdin","-xerror","-protocol_whitelist","file,pipe","-i",target,
        "-frames:v","1","-q:v","2","-update","1","-n",target.with_suffix(".jpg"))
    pts = probe(target,"-select_streams","v:0","-show_frames","-show_entries","frame=best_effort_timestamp_time")
    frames = [float(f["best_effort_timestamp_time"]) for f in pts["frames"]]
    insist(frames, "选段没有视频帧")
    return frames


def contour(pitch,start,end):
    """Descriptive only. Keep gaps where unvoiced, never interpolate a tone."""
    if pitch is None:
        return None
    import numpy as np
    t,f = pitch
    result = []
    bounds = np.linspace(start,end,7)
    for a,b in zip(bounds,bounds[1:]):
        voiced = f[(t>=a)&(t<b)&(f>0)&np.isfinite(f)]
        result.append(round(float(np.median(voiced)),1) if len(voiced)>=3 else None)
    return result


def make(root, version, parts, *, labels=None, screening=False):
    sources = [describe(root, part,whole=screening and len(part)==1) for part in parts]
    folder = rev(root,"reviews",version)
    clips = []
    for index,(src,a,v,start,end,offset,windows) in enumerate(sources,1):
        digest = sha(src)
        dest = folder / (f"{index:02d}" + (".mp4" if v else ".wav"))
        pts = preview(src,dest,a,v,start,end,offset)
        clip = dict(name=src.name,source_sha256=digest,preview=dest.name,video=bool(v),audio=bool(a),
                    start=start,end=end,frames=pts,spans=[],level=None)
        if labels:
            clip.update(labels[index-1])
        if a:
            if offset is None:
                # AAC container durations can round past the last decoded sample.
                raw,pitch = samples(src,analyze=False)
                insist(len(raw)>0,"原件音轨解码为空")
                clip["decoded_audio_s"]=len(raw)/48000
            else:
                raw,pitch = samples(src,(start,end),analyze=not screening)
                insist(len(raw) >= round(end*48000)-round(start*48000), "音轨短于选段")
            clip["level"] = acoustic(raw,None,0,len(raw)/48000)["rms_dbfs"]
        prev = None
        for s,e in windows:
            item = dict(start=s,end=e,duration=round(e-s,4),gap_s=None if not prev else round(s-prev["end"],4))
            if a:
                item.update(acoustic(raw,pitch,s-start,e-start))
                item["pitch_trace_hz"] = contour(pitch,s-start,e-start)
                if prev and not screening:
                    relative(item,prev)
            clip["spans"].append(item)
            prev = item
        insist(sha(src)==digest, "对照期间素材已改变")
        clips.append(clip)
    levels = [c["level"] for c in clips if c["level"] is not None]
    for c in clips:
        # One gain per excerpt incl. intervening pauses. Never pump individual phrases.
        c["gain"] = (10 ** ((min(levels)-c["level"])/20)) if c["level"] is not None else 1
    payload = json.dumps(clips,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    page = read(HOME/"assets/dailies.html").replace("/*SCREEN*/false","true" if screening else "false")
    page = page.replace("/*DATA*/",payload)
    save(folder/"measurements.json",clips)
    view=save(folder/"index.html",page)
    return dict(review_only=True,view=str(view),measurements=str(folder/"measurements.json"),
                preview_inputs=[source_info(root,folder/c["preview"]) for c in clips if c["audio"]],
                excerpts=len(clips),note="原速对照副本。保留区间内停顿，按整段匹配电平，结论按源片与成片复核。")
