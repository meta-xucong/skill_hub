"""Offline review of native acting. A pitch measurement is evidence, never a verdict."""
import array
import math
import sys
import unicodedata

from project import load, save, rev, safeid, text1, runtime, media, fingerprint, insist, sha
from local_media import run
import review_audio
from dialogue_timing import number
import dialogue


def transcript(s):
    return "".join(c for c in s if not c.isspace() and not unicodedata.category(c).startswith("P"))


def contract(root,job):
    if "voice_plan" in job:
        return job["voice_plan"]
    # Older pending receipts have no snapshot. Recheck before accepting, never resubmit.
    shot=next((s for s in load(root/"plan.json")["shots"] if s["id"]==job["shot"]),None)
    insist(shot is not None,"缺原拍摄计划，先恢复该镜")
    return dialogue.plan(shot)


def actor_notes(plan):
    # A director describes the actor once per shot. Check all that actor's lines.
    return {b["speaker"]:b["voice_note"] for b in plan["beats"] if b.get("voice_note")}


def template(plan,digest,attempt):
    sheet=dict(attempt=attempt,take_sha256=digest,plan_sha256=fingerprint(plan),
                audio_only_checked=False,picture_checked=False,
                beats=[dict(id=b["id"],speaker=b["speaker"],target=b["line"],delivery=b["delivery"],
                            avoid=b["avoid"],stress=b["stress"],start=None,end=None,
                            heard="",acting="",sync="",audio_ok=None,av_ok=None,explain="")
                       for b in plan["beats"]])
    if plan.get("performance_note"):
        sheet["performance_note"]=plan["performance_note"]
    notes=actor_notes(plan)
    for b,row in zip(plan["beats"],sheet["beats"]):
        if b.get("subtext"):
            row["subtext"]=b["subtext"]
        if b.get("reading"):
            row.update(reading=b["reading"],heard_reading="",reading_ok=None)
        if b["speaker"] in notes:
            row.update(voice_note=notes[b["speaker"]],voice_ok=None)
    return sheet


def audio_args(path):
    index=review_audio.track_for(path)["index"]
    return [*review_audio.audio_args(path,index),"-ac",1,"-ar",48000]


def audition(root,attempt,version):
    from takes import paths
    job=load(paths(root,attempt)[0])
    insist(job["state"] in ("retrieved","shortlisted","accepted","rejected"),"先取回实片")
    plan=contract(root,job)
    insist(plan,"本镜无计划对白")
    path=media(root,job["file"])
    insist(sha(path)==job["sha256"],"回片变更")
    folder=rev(root,"reviews",version)
    wav=folder/(attempt+".wav")
    run("ffmpeg",*audio_args(path),"-n","-c:a","pcm_s16le",wav)
    insist(sha(path)==job["sha256"],"听审期间回片改变")
    source=review_audio.source_info(root,wav)
    sheet=save(folder/(attempt+".listen.json"),dict(template(plan,job["sha256"],attempt),wav_sha256=source["sha256"]))
    return dict(wav=str(wav),sheet=str(sheet),beats=len(plan["beats"]),preview_input=source,
                next="先原速盲听，再看画面。按实听记录，用 compare-takes 可连上下文核对不同演法和剪点。")


def resume(root, job):
    """Describe the next local step without polling or changing a receipt."""
    if job["state"] != "retrieved":
        return dict(action="poll", note="只核对原单，未确认前不重发")
    try:
        attempt=safeid(job["attempt"])
        path=media(root,job["file"])
        insist(sha(path)==job["sha256"],"回片变更")
        plan=contract(root,job)
    except (OSError,ValueError,TypeError,KeyError):
        return dict(action="verify-original", note="核对原回单、素材与拍摄计划，不重发")
    if not plan:
        return dict(action="review", note="复看原片，核对环境声和画面")
    if job.get("has_audio") is False:
        return dict(action="verify-original", note="对白镜缺声音，核查原单和音轨")
    matches=[]
    for file in sorted((root/"reviews").glob("*/"+attempt+".listen.json")):
        try:
            sheet=load(media(root,file))
            wav=media(root,file.parent/(attempt+".wav"))
            if (sheet["attempt"]==attempt and sheet["take_sha256"]==job["sha256"]
                    and sheet["plan_sha256"]==fingerprint(plan) and sheet["wav_sha256"]==sha(wav)):
                matches.append(dict(sheet=file.relative_to(root).as_posix(),
                                    preview_input=review_audio.source_info(root,wav,sheet["wav_sha256"])))
        except (OSError,ValueError,TypeError,KeyError):
            continue
    if matches:
        return dict(action="resume-listening", reviews=matches, note="续用原听审单，未听完先复听")
    return dict(action="audition", note="用新版本名从本地回片提取，保留旧听审记录")


def samples(path,window=None,*,analyze=True):
    args=audio_args(path)
    if window:
        a,b=(round(t*48000) for t in window)
        insist(0<=a<b,"无效采样区间")
        args+=["-af",f"aresample=48000,atrim=start_sample={a}:end_sample={b},asetpts=N/SR/TB"]
    raw,_=run("ffmpeg",*args,"-f","f32le","pipe:1")
    a=array.array("f")
    a.frombytes(raw)
    if sys.byteorder!="little":a.byteswap()
    if not analyze:
        return a,None
    pitch=None
    runtime()
    try:
        import numpy as np
        import parselmouth as pm
        if len(a)>=4800:
            f=pm.Sound(np.asarray(a,dtype=float),48000).to_pitch(time_step=.002,pitch_floor=72,pitch_ceiling=820)
            pitch=f.xs(),f.selected_array["frequency"]
    except (ImportError,RuntimeError,OSError,ValueError):
        pass
    return a,pitch


def acoustic(a,pitch,start,end):
    x=a[round(start*48000):round(end*48000)]
    power=sum(i*i for i in x)/max(1,len(x))
    rms=round(10*math.log10(power),2) if power>0 and math.isfinite(power) else None
    f0=None
    if pitch is not None:
        import numpy as np
        t,f=pitch
        voiced=f[(t>=start)&(t<end)&(f>0)]
        if len(voiced)>=12:f0=round(float(np.median(voiced)),2)
    return dict(rms_dbfs=rms,median_hz=f0)


def relative(report,prev):
    """Within one voice and one recording. Do not translate measurements into emotions."""
    if report["median_hz"] and prev["median_hz"]:
        report["delta_st"]=round(12*math.log2(report["median_hz"]/prev["median_hz"]),2)
    if report["rms_dbfs"] is not None and prev["rms_dbfs"] is not None:
        report["delta_db"]=round(report["rms_dbfs"]-prev["rms_dbfs"],2)


def evidence(path,plan,sheet,attempt):
    digest=sha(path)
    insist(sheet.get("attempt")==attempt and sheet.get("take_sha256")==digest and
           sheet.get("plan_sha256")==fingerprint(plan),"听审单与实际回片或下单时的对白要求不符")
    beats=sheet["beats"]
    insist([x["id"] for x in beats]==[x["id"] for x in plan["beats"]],"听审缺段、重复或顺序改变")
    a,pitch=samples(path)
    notes=actor_notes(plan)
    last=0
    details=[]
    holds=[]
    if sheet.get("audio_only_checked") is not True or sheet.get("picture_checked") is not True:
        holds.append("缺独立听审或声画复看")
    for b,obs in zip(plan["beats"],beats):
        k=b["id"]
        insist(obs.get("target")==b["line"] and obs.get("speaker")==b["speaker"],k+" 听审单改了原词或说话人")
        start=number(obs["start"],k+" 实听起点")
        end=number(obs["end"],k+" 实听终点",True)
        insist((not details or start>=details[-1]["start"]) and start<end
               and round(end*48000)<=len(a),k+" 实听区间越界或重叠")
        active=[old for old in details if old["end"]>start]
        if active:
            insight=obs.get("overlap")
            insist(isinstance(insight,str) and insight.strip() and
                   all(old["speaker"]!=b["speaker"] for old in active),
                   k+" 实听区间重叠。确有不同角色抢话时在后句 overlap 说明听见的交叠")
        gap=round(start-last,4)
        report=acoustic(a,pitch,start,end)
        report.update(id=k,speaker=b["speaker"],start=start,end=end,gap_s=gap,flags=[],
                      delivery=b.get("delivery",""))
        if report["rms_dbfs"] is None:
            holds.append(k+" 选中区间无有效音频")
        heard=text1(obs.get("heard"))
        if transcript(heard)!=transcript(b["line"]):
            holds.append(k+" 实听台词与原词有出入")
        # The recorded plan decides which concerns must be checked. A matching
        # transcript and even a pitch trace cannot establish pronunciation or identity.
        if b.get("reading"):
            heard_reading=obs.get("heard_reading")
            if obs.get("reading")!=b["reading"]:
                holds.append(k+" 读音目标与送拍时不同")
            if not isinstance(heard_reading,str) or not heard_reading.strip() or obs.get("reading_ok") is not True:
                holds.append(k+" 需复听实际读法并确认 reading_ok")
            report.update(reading=b["reading"],heard_reading=heard_reading,reading_ok=obs.get("reading_ok"))
        if b["speaker"] in notes:
            if obs.get("voice_note")!=notes[b["speaker"]] or obs.get("voice_ok") is not True:
                holds.append(k+" 角色声线待复听 voice_ok")
            report.update(voice_note=notes[b["speaker"]],voice_ok=obs.get("voice_ok"))
        for flag in ("audio_ok","av_ok"):
            if obs.get(flag) is not True:
                holds.append(k+" 未通过 "+flag)
        for field in ("acting","sync"):
            val=obs.get(field)
            if not isinstance(val,str) or not val.strip() or val.strip().lower() in ("通过","ok","良好","可用","正常","同上","是","无"):
                holds.append(k+" 缺具体证据 "+field)
            else:report[field]=text1(val)
        if active:
            report["overlap"]=text1(insight)
            for item in [*active,report]:
                item["mixed_voices"]=True
                item["median_hz"]=None
        report["spoken_s"]=round(end-start,4)
        if "start" in b and "end" in b:
            report["planned_s"]=round(b["end"]-b["start"],4)
        if obs.get("explain"):
            report["explain"]=text1(obs["explain"])
        report["heard"]=heard
        last=max(last,end)
        details.append(report)
    # Complete intervals first. A later interruption also contaminates the earlier line.
    history={}
    for item in details:
        if item.get("mixed_voices"):
            continue
        previous=history.get(item["speaker"])
        if previous:
            relative(item,previous)
        history[item["speaker"]]=item
    insist(sha(path)==digest,"核验过程中回片改变")
    return dict(attempt=attempt,take_sha256=digest,plan_sha256=fingerprint(plan),sheet_sha256=fingerprint(sheet),
                beats=details,holds=holds,ready_for_review=not holds,
                limits="以听审结论为准。数值只描述主声轨的相对变化，不能鉴定读音、音色身份、情绪或口型。多人重叠和混音会干扰测量。")


def check(root,job,sheet_path):
    plan=contract(root,job)
    insist(plan and sheet_path,"有对白的回片需先 audition，再用 --listening 指定已填写的听审单")
    path=media(root,job["file"])
    insist(job["sha256"]==sha(path),"回片已变化")
    return evidence(path,plan,load(sheet_path),job["attempt"])
