"""Reproducible CFR edit, separate PCM master, SRT, Remotion data and local delivery."""
import json, csv, shutil, subprocess, sys, math, zipfile, os, hashlib
from pathlib import Path
from local_media import run, streams, main_stream, ratio, sha
from project import media, load, save, safeid, rev, local, text1, insist, HOME, HERE, file
from slate import audit
import final_listen, visual, performance

def integer(x):
    insist(type(x)==int and x>=0,"帧以非负整数计")
    return x
def db(v):
    v=float(v)
    insist(-100<=v<=24,"检查增益")
    return v
def stamp(t):
    return f"{t//3600000:02}:{t//60000%60:02}:{t//1000%60:02},{t%1000:03}"
def ff(out,*args):
    run("ffmpeg","-hide_banner","-nostdin","-xerror","-v","error","-n",*args,out)
def input_args(src):
    return ["-protocol_whitelist","file,pipe","-i",src]
def checkfilm(video,tl,srt,report,base=None):
    a=load(tl)
    cmd=[sys.executable,"-B",str(HERE/"filmcheck.py"),str(video),"--timeline",str(tl),"--fps",str(a["rate"]),
        "--size",f'{a["width"]}x{a["height"]}',"--frames",str(a["frames"]),"--out",str(report)]
    if srt:cmd.extend(["--srt",str(srt)])
    if base:cmd.extend(["--same-picture",str(base)])
    c=subprocess.run(cmd,capture_output=True)
    insist(c.returncode in (0,1),c.stderr.decode("utf8","replace")[-450:])
    return load(report)["technical_result"]

def build(root,version,edl):
    data=load(edl)
    p=load(root/"plan.json")
    results=audit(root/"plan.json")
    refs={s["id"]:s for s in p["shots"]}
    take={a["attempt"]:a for a in p.get("orders",[])}
    approved={}
    for x in results["shots"]:
        if x["result"]=="reuse":
            approved[x["id"]]=take[x["selected"]] if x.get("selected") else refs[x["id"]]
    w,h=integer(data["width"]),integer(data["height"])
    fps=integer(data["fps"])
    insist(w*h>0 and w%2==h%2==0 and 1<=fps<=120,"检查尺寸和帧率")
    insist(abs(w/h/float(ratio(p["ratio"]))-1)<.01,"成片画幅与项目不符")
    insist(data["clips"],"缺剪辑区间")
    folder=rev(root,"edits",version)
    motion=folder/"motion"
    public=motion/"public"
    public.mkdir(parents=True)
    shutil.copyfile(HOME/"assets"/"index.jsx",motion/"index.jsx")
    shutil.copyfile(HOME/"assets"/"package.json",motion/"package.json")
    shutil.copyfile(HOME/"assets"/"package-lock.json",motion/"package-lock.json")
    timeline=dict(rate=fps,width=w,height=h,cuts=[],events=data.get("events",[]),dialogue=data.get("dialogue",[]))
    save(folder/"edit.json",data)
    ranges=[]
    cursor=0
    args=[]
    af=[]
    vf=[]
    master=data.get("master")
    for i,clip in enumerate(data["clips"]):
        name=safeid(clip["id"])
        insist(name in approved,name+" 不是已验收回片")
        chosen=approved[name]
        source=media(root,chosen["file"])
        v=main_stream(streams(source),"video")
        rate=ratio(v["avg_frame_rate"])
        insist(rate==ratio(v["r_frame_rate"]) and v.get("nb_frames"),"先将变帧率或缺少帧信息的素材按时间戳转为已验的恒帧率中间片")
        lo,hi=map(integer,[clip["in"],clip["out"]])
        insist(lo<hi<=int(v["nb_frames"]),name+" 入出帧错误")
        visual.interval(chosen,lo,hi)
        if chosen.get("performance") or chosen.get("screening") or refs[name].get("performance_note"):
            timeline["performance_required"]=True
        if chosen.get("visual_input") or visual.needed(p,refs[name]):
            timeline["visual_required"]=True
        hold=integer(clip.get("freeze_frames",0))
        insist(not hold or hi==lo+1,"定格只选一帧")
        n=hold or round((hi-lo)*fps/rate)
        insist(n>0,"片段过短")
        c=clip.get("fit","contain")
        insist(c in ("contain","cover"),"fit 使用 contain 或 cover")
        scale=(f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
            if c=="contain" else f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}")
        fname=f"c{i:03}.mp4"
        chain=(f"trim=start_frame={lo}:end_frame={hi},setpts=PTS-STARTPTS,{scale},setsar=1,"
               f"tpad=stop_mode=clone:stop_duration={n/fps+1:.6f},fps={fps},trim=end_frame={n},setpts=N/({fps}*TB)")
        ff(public/fname,*input_args(source),"-map",f'0:{v["index"]}',"-an","-vf",chain,
           "-c:v","libx264","-preset","veryfast","-crf","15","-pix_fmt","yuv420p","-movflags","+faststart")
        insist(int(main_stream(streams(public/fname),"video")["nb_frames"])==n,"中间片帧数异常")
        row=dict(id=name,src=fname,start=cursor,stop=cursor+n,source_in=lo,source_out=hi,source_sha256=chosen["sha256"],
                 source_rate=str(rate),freeze_frames=hold)
        timeline["cuts"].append(row)
        begin=round(48000*cursor/fps)
        cursor+=n
        samples=round(48000*cursor/fps)-begin
        if not master:
            if hold or clip.get("mute"):
                af.append(f"anullsrc=r=48000:cl=stereo,atrim=end_sample={samples}[a{i}]")
            else:
                audio=main_stream(streams(source),"audio")
                insist(audio,name+" 缺原声，明确 mute 或使用外部总混")
                j=sum(str(x)=="-i" for x in args)
                args+=input_args(source)
                offset=float(audio.get("start_time",0))-float(v.get("start_time",0))
                st=round(48000*(float(lo/rate)-offset))+int(clip.get("audio_shift_samples",0))
                af.append(f'[{j}:{audio["index"]}]aresample=48000,aformat=channel_layouts=stereo,atrim=start_sample={max(0,st)},asetpts=PTS-STARTPTS,adelay={max(0,-st)}S:all=1,volume={db(clip.get("gain",0))}dB,apad=whole_len={samples},atrim=end_sample={samples}[a{i}]')
        # The MP4 format duration can round to milliseconds. Give concat the
        # exact cut length to avoid a timestamp jump at non-integral seconds.
        ranges.append("file '"+fname+"'\n"+f"duration {n/fps:.9f}")
    timeline["frames"]=cursor
    samples=round(48000*cursor/fps)
    if master:
        src=media(root,master)
        info=main_stream(streams(src),"audio")
        insist(info and abs(float(info["duration"])*48000-samples)<=max(1,48000/fps),"外部母带与画面时长相差过大")
        args+=input_args(src)
        af.append(f"[0:a:0]aresample=48000,aformat=channel_layouts=stereo,apad=whole_len={samples},atrim=end_sample={samples}[base]")
    else:
        af.append("".join(f"[a{i}]" for i in range(len(ranges)))+f"concat=n={len(ranges)}:v=0:a=1[base]")
    extra=data.get("layers",[])
    for i,m in enumerate(extra):
        j=sum(str(x)=="-i" for x in args)
        args+=input_args(media(root,m["file"]))
        at=round(integer(m["frame"])*48000/fps)-integer(m.get("trim_samples",0))
        insist(at<samples,"音效超出片尾")
        af.append(f"[{j}:a:0]aresample=48000,aformat=channel_layouts=stereo,volume={db(m['gain'])}dB,atrim=start_sample={max(0,-at)},asetpts=PTS-STARTPTS,adelay={max(at,0)}S:all=1[e{i}]")
    af.append("[base]"+"".join(f"[e{i}]" for i in range(len(extra)))+
              f"amix=inputs={len(extra)+1}:duration=first:normalize=0,volume={db(data.get('gain',0))}dB[mix]")
    ff(public/"master.wav",*args,"-filter_complex",";".join(af),"-map","[mix]","-ar",48000,"-ac",2,"-c:a","pcm_s24le")
    save(public/"concat.txt","\n".join(ranges)+"\n")
    ff(folder/"silent.mp4","-protocol_whitelist","file,pipe","-f","concat","-safe",1,"-i",public/"concat.txt","-an","-c:v","copy")
    subs=[]; captions=[]; last=0
    for i,line in enumerate(timeline["dialogue"],1):
        a,b=map(integer,line[:2])
        insist(last<=a<b<=cursor,"字幕冲突或越界")
        last=b
        a,b=round(1000*a/fps),round(1000*b/fps)
        label=text1(line[2])
        subs.append(f"{i}\n{stamp(a)} --> {stamp(b)}\n{label}\n")
        captions.append(dict(text=label,startMs=a,endMs=b,timestampMs=None,confidence=None))
    for event in timeline["events"]:
        insist(integer(event[1])<cursor,"动作标记越界")
    for fx in data.get("fx",[]):
        insist(fx["type"] in ("number","spark","card") and integer(fx["at"])<cursor and integer(fx["frames"])>0
               and fx["at"]+fx["frames"]<=cursor,"动效类型或区间错误")
        insist(0<=fx["x"]<=1 and 0<=fx["y"]<=1,"动效中心需为归一化坐标")
    srt=save(folder/"film.srt","\n".join(subs)) if subs else None
    tl=save(folder/"timeline.json",timeline)
    save(motion/"edit.json",dict(**timeline,fx=data.get("fx",[]),captions=captions))
    target=folder/"film.mp4"
    ff(target,*input_args(folder/"silent.mp4"),*input_args(public/"master.wav"),"-map","0:v:0","-map","1:a:0",
       "-c:v","copy","-c:a","aac","-b:a","256k","-movflags","+faststart")
    status=checkfilm(target,tl,srt,folder/"technical.json")
    return dict(technical=status,frames=cursor,folder=str(folder),preview="film.mp4 仅外置字幕、无动效。含动效请输出 motion 成片",audio="master.wav")

def use_master(root, version, video, digest, label, listen):
    """One existing locked picture and one approved mix. Never re-time or layer old dialogue."""
    from project import lock
    with lock(root):
        folder=local(root,"edits/"+safeid(version))
        picture=media(root,video)
        master=media(folder,"motion/public/master.wav")
        out=local(folder,safeid(label)+".mp4")
        proof=out.with_suffix(".master.json")
        insist(not any(p.exists() for p in (out,proof,out.with_suffix(".qa.json"),
                                             local(root,"reviews/"+safeid(listen)))),"保留已有导出，换新版本名")
        insist(sha(master)==digest,"母带与核定版本不一致")
        tl=load(media(folder,"timeline.json"))
        edit=load(media(folder,"motion/edit.json"))
        insist(all(tl[k]==edit[k] for k in ("rate","frames","cuts","dialogue")),"时间线与剪辑工程不一致")
        tracks=streams(picture)
        videos=[v for v in tracks if v["codec_type"]=="video"]
        audio=streams(master)
        insist(len(videos)==1 and len(audio)==1 and audio[0]["codec_type"]=="audio" and
               audio[0]["codec_name"].startswith("pcm_") and int(audio[0]["sample_rate"])==48000 and
               audio[0]["channels"]==2,"需要单画面视频及 48 kHz 双声道 PCM 母带")
        v=videos[0]
        duration=tl["frames"]/tl["rate"]
        insist(int(v.get("nb_frames",0))==tl["frames"] and ratio(v["avg_frame_rate"])==tl["rate"] and
               abs(float(v.get("duration",0))-duration)<.001 and
               abs(float(audio[0].get("duration",0))-duration)<.001,"声画时长不一致，请调整剪点或重新对位，未变速")
        ff(out,"-i",picture,"-i",master,"-map","0:v:0","-map","1:a:0","-map_metadata","-1",
           "-map_chapters","-1","-c:v","copy","-c:a","aac","-b:a","256k","-movflags","+faststart")
        insist(sha(master)==digest and sum(t["codec_type"]=="audio" for t in streams(out))==1,
               "母带已改变或出现多条音轨，请隔离本次输出")
        result=verify(root,version,str(out),picture,listen)
        save(proof,dict(master_sha256=digest,video_sha256=sha(picture),output_sha256=sha(out),
                        technical=result["technical"],listening=listen))
        return dict(result,video=out.relative_to(root).as_posix(),master_sha256=digest)


def verify(root,v,rendered,base=None,listen=None):
    folder=local(root,"edits/"+safeid(v))
    srt=folder/"film.srt"
    path=media(root,rendered)
    report=folder/(safeid(path.stem)+".qa.json")
    if listen:
        insist(not local(root,"reviews/"+safeid(listen)).exists(),"听审版本已存在，请用新名字")
    status=checkfilm(path,folder/"timeline.json",srt if srt.exists() else None,report,base)
    result=dict(technical=status,report=str(report))
    if status=="pass" and listen:
        result["listening"]=final_listen.make(root,v,rendered,listen)
    elif status=="pass" and load(folder/"timeline.json").get("dialogue"):
        result["next"]="技术检查通过。对实际导出运行 listen-final，听完并复看后再交付。"
    return result

def deliver(root,v,label,rendered,note,listened=None,look=None,screen=None):
    folder=local(root,"edits/"+safeid(v))
    video=media(root,rendered)
    report=folder/(safeid(video.stem)+".qa.json")
    if not report.exists() and video==folder/"film.mp4":report=folder/"technical.json"
    q=load(report)
    insist(q["sha256"]==sha(video) and q["technical_result"]=="pass","验收对象不一致或技术检查未通过")
    insist(not load(folder/"motion/edit.json").get("fx") or video!=folder/"film.mp4","有动效，请验收并选用渲染版")
    note=text1(note)
    srt=folder/"film.srt"
    receipt=final_listen.confirm(root,v,rendered,listened) if listened else None
    approval=audit(root/"plan.json")
    timeline=load(folder/"timeline.json")
    visual_receipt=None
    plan=load(root/"plan.json")
    used={c["id"] for c in timeline["cuts"]}
    if look or timeline.get("visual_required") or any(visual.needed(plan,visual.find(plan,k)) for k in used):
        insist({a["id"] for a in approval["shots"] if a["result"]=="reuse"} >= used,
               "入剪回片或外观依据已改变，先复核")
        current=visual.edit_data(root,plan,v,rendered)
        if look:
            visual_receipt=visual.confirm(root,look,current)
        else:
            visual.check_drift(root,{"binding":visual.fingerprint(current)})
    acting=None
    if screen or timeline.get("performance_required") or any(visual.find(plan,k).get("performance_note") for k in used):
        insist({a["id"] for a in approval["shots"] if a["result"]=="reuse"} >= used,
               "表演依据或选片有变，先复核原片")
        acting=performance.confirm(root,screen,performance.edit_key(root,plan,v,rendered))
    dest=rev(root,"delivery",label)
    result=checkfilm(video,folder/"timeline.json",srt if srt.exists() else None,dest/"qa.json")
    insist(result=="pass","最终复核未通过")
    shutil.copyfile(video,dest/"film.mp4")
    insist(sha(dest/"film.mp4")==q["sha256"]==load(dest/"qa.json")["sha256"],"交付时成片发生了变化")
    if srt.exists():shutil.copyfile(srt,dest/"film.srt")
    if receipt:
        insist(receipt["video_sha256"]==q["sha256"] and
               (sha(dest/"film.srt") if (dest/"film.srt").exists() else None)==receipt["subtitle_sha256"],
               "听审素材和交付内容不一致")
        save(dest/"listened.json",receipt)
    if visual_receipt:save(dest/"visual.json",visual_receipt)
    if acting:save(dest/"performance.json",{k:acting[k] for k in ("version","sheet","verdict","observation")})
    save(dest/"review.txt",note+"\n")
    costs={k:approval[k] for k in ("currency","settled_known","unsettled_or_unreported","freeze")}
    if (folder/"tts.json").exists():
        t=load(folder/"tts.json")
        insist(t["video"]["sha256"]==q["sha256"] and t["master"]["sha256"]==sha(media(folder,"motion/public/master.wav")),
               "换声片或配音母带已变，需核对版本")
        costs["tts"]={k:t[k] for k in ("model","new_requests","estimate_cny","metered_list_cny","cache_hits")}
    save(dest/"cost.json",costs)
    items=[Path(n) for n in ["timeline.json","motion/index.jsx","motion/package.json","motion/package-lock.json","motion/edit.json","motion/public/master.wav"]]
    items.extend(Path("motion/public")/i["src"] for i in load(folder/"timeline.json")["cuts"])
    pack=dest/"edit.zip"
    with zipfile.ZipFile(pack,"x",zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        for rel in items:
            insist(rel.as_posix() in ("timeline.json","motion/index.jsx","motion/package.json","motion/package-lock.json","motion/edit.json","motion/public/master.wav") or
                   __import__("re").fullmatch("motion/public/c[0-9]+[.]mp4",rel.as_posix()),"归档路径不在许可清单")
            z.write(media(folder,rel),rel.as_posix())
    with zipfile.ZipFile(pack) as z:
        insist(z.testzip() is None and len(z.namelist())==len(items),"压缩包校验失败")
    save(dest/"sha256.json",{f.name:sha(f) for f in dest.iterdir() if f.is_file()})
    return {"delivery":str(dest),"final_listening":listened or "未关联终混听审记录","editable":"标准化分镜、中间片、总混、字幕与动效，原回片和私有订单留在本项目"}
