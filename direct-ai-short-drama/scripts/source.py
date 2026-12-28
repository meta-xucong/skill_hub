"""Local evidence first. Downloads only on explicit public URL input. No logins or cookie extraction."""
import csv, io, re, json, math, os, sys, wave, shutil, subprocess
from urllib.parse import urlsplit
from local_media import run, binary, probe, main_stream, streams, sha, file, ratio
from project import SETUP, runtime, save, rev, load, media, insist, duration

def public_share(url,folder):
    """Use only the unchanged playback URL exposed on the public mobile share page."""
    import requests
    headers={"User-Agent":"Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"}
    try:
        with requests.get(url,headers=headers,timeout=18) as r:
            r.raise_for_status()
            match=re.search(r"/(?:share/)?video/(\d+)",urlsplit(r.url).path)
            insist(match and urlsplit(r.url).hostname in ("www.iesdouyin.com","www.douyin.com","m.douyin.com"),"分享页未给出作品编号")
            body=r.content.decode("utf8")
        data=json.JSONDecoder().raw_decode(re.split(r"_ROUTER_DATA\s*=\s*",body,maxsplit=1)[1])[0]
        def records(x):
            if isinstance(x,dict):
                if str(x.get("aweme_id"))==match[1] and isinstance(x.get("video"),dict):yield x
                for v in x.values():yield from records(v)
            elif isinstance(x,list):
                for v in x:yield from records(v)
        item=next(records(data))
        insist((item.get("video_control") or {}).get("allow_download") is not False,"分享页不允许下载")
        link=item["video"]["play_addr"]["url_list"][0]
        host=urlsplit(link)
        insist(host.scheme=="https" and host.hostname and host.hostname.endswith((".snssdk.com",".douyinvod.com",".douyin.com",".iesdouyin.com")),"非预期媒体链接")
        dest=folder/"original.mp4"
        with requests.get(link,headers=headers,timeout=(10,55),stream=True) as res:
            res.raise_for_status()
            insist(res.headers.get("Content-Type","").split(";")[0] in ("video/mp4","application/octet-stream"),"未返回可播放文件")
            with dest.open("xb") as f:
                for part in res.iter_content(262144): f.write(part)
            if res.headers.get("Content-Length") and not res.headers.get("Content-Encoding"):
                insist(dest.stat().st_size==int(res.headers["Content-Length"]),"传输不完整")
        video=item["video"]
        save(folder/"source.json",dict(origin="douyin-share",work_id=match[1],file=dest.name,sha256=sha(dest),
             advertised_s=video["duration"]/1000 if video.get("duration") else None))
        return dest
    except Exception:
        raise ValueError("分享页未能提供可用文件。保留原链接和已获授权的本地原件，不自动绕过验证或改写播放 URL") from None

def acquire(root,source,key):
    folder=rev(root,"inputs",key)
    if source.startswith("https://"):
        origin=urlsplit(source)
        insist(origin.hostname and not origin.username and not origin.password,"请输入获准获取的公开 HTTPS 分享链接")
        runtime()
        if origin.hostname in ("v.douyin.com","www.iesdouyin.com"):
            return public_share(source,folder)
        try:
            import yt_dlp
        except ImportError:
            raise ValueError("需要本机 yt-dlp，或用获授权的原文件")
        class Quiet:
            def debug(self,s): pass
            info=warning=error=debug
        try:
            opts=dict(quiet=True,logger=Quiet(),noplaylist=True,restrictfilenames=True,
                outtmpl=str(folder/"original.%(ext)s"),socket_timeout=25,retries=1,fragment_retries=1,
                ffmpeg_location=binary("ffmpeg"),overwrites=False,
                format="bv*+ba/b",merge_output_format="mp4")
            with yt_dlp.YoutubeDL(opts) as y:
                data=y.extract_info(source,download=True)
            files=[f for f in folder.glob("original.*") if f.suffix in (".mp4",".webm",".mkv",".mov",".m4v")]
            insist(len(files)==1,"未取得唯一视频")
            video=files[0]
        except Exception:
            raise ValueError("提取失败。用用户允许的公开下载或已有文件，不绕过登录、权限或 DRM。换新版本号再导入。") from None
        origin=origin.hostname
        expected=data.get("duration")
    else:
        original=file(source)
        video=folder/("original"+original.suffix.lower())
        shutil.copyfile(original,video)
        insist(sha(video)==sha(original),"导入不完整")
        origin="local"
        expected=None
    save(folder/"source.json",dict(origin=origin,file=video.name,sha256=sha(video),advertised_s=expected))
    return video

def transcript(audio,out,model):
    runtime()
    try:
        import numpy as np
        import sherpa_onnx
    except ImportError:
        raise ValueError("缺本地 sherpa-onnx 或 numpy。保留 WAV，可用其它已授权转写或逐句听写")
    folder=model or SETUP/"sensevoice"
    onnx=next(folder.glob("*int8*.onnx"),None)
    insist(onnx and (folder/"tokens.txt").is_file(),"未找到本地 SenseVoice 模型")
    engine=sherpa_onnx.OfflineRecognizer.from_sense_voice(model=str(onnx),tokens=str(folder/"tokens.txt"),num_threads=3,use_itn=True)
    with wave.open(str(audio)) as w:
        insist(w.getframerate()==16000 and w.getnchannels()==1 and w.getsampwidth()==2,"需 16k 单声道 PCM")
        x=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype("float32")/32768
    rows=[]
    a=0
    while a<len(x):
        b=min(a+16000*13,len(x))
        if b<len(x):
            q=x[b-5*16000:b].reshape(-1,1600)
            b=b-len(q)*1600+int(np.argmin((q*q).mean(axis=1)))*1600+800
        if b-a>=1600:
            s=engine.create_stream()
            s.accept_waveform(16000,x[a:b])
            engine.decode_stream(s)
            rows.append(dict(start=a/16000,end=b/16000,text=s.result.text.strip(),status="待听校"))
        a=b
    save(out,rows)
    return rows

def analyse(root,video,key,threshold=.24,asr=False,model=None,cuts=None):
    insist(0<threshold<1,"cut threshold 需在 0 和 1 之间")
    out=rev(root,"analysis",key)
    info=probe(video,"-show_streams","-show_format")
    v=main_stream(info["streams"],"video")
    a=main_stream(info["streams"],"audio")
    insist(v,"缺视频流")
    idx=str(v["index"])
    times=probe(video,"-select_streams",idx,"-show_frames","-show_entries","frame=best_effort_timestamp_time")["frames"]
    ts=[float(t["best_effort_timestamp_time"]) for t in times]
    insist(len(ts)>1 and all(x<=y for x,y in zip(ts,ts[1:])),"帧数或时间戳异常")
    ts=[j-ts[0] for j in ts]
    if str(v.get("nb_frames","")).isdigit():
        insist(len(ts)==int(v["nb_frames"]),"解码帧数和文件声明不符")
    d=float(v.get("duration",ts[-1]+ts[-1]-ts[-2]))
    insist(d>ts[-1],"检查文件时长或时间基")
    ts.append(d)
    common=["-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe","-i",str(video)]
    raw,_=run("ffmpeg",*common,"-map","0:"+idx,"-vf",
        f"setpts=PTS-STARTPTS,scale=320:-2,select='gt(scene,{threshold})',metadata=print:file=-",
        "-an","-fps_mode","passthrough","-f","null","-")
    import bisect
    scores=[(float(x),float(s)) for x,s in re.findall(r'pts_time:([\d.e+-]+)\s+lavfi.scene_score=([\d.]+)',raw.decode("utf8"))]
    def fr(t):
        k=bisect.bisect_left(ts,t)
        return max(0,min(len(ts)-2,k-1 if k and (k>=len(ts) or t-ts[k-1]<ts[k]-t) else k))
    auto=sorted({fr(t) for t,_ in scores if 0<t<d})
    marks=[0]+[k for k in auto if k>0]+[len(times)]
    if cuts:
        marks=load(cuts)
        insist(marks[0]==0 and marks[-1]==len(times) and all(type(m) is int for m in marks)
                and all(u<w for u,w in zip(marks,marks[1:])),"复核切点必须严格递增，从 0 到解码总帧")
    save(out/"cuts.json",marks)
    save(out/"pts.json",ts)
    issues=[]
    imported=video.parent/"source.json"
    if imported.is_file():
        orig=load(imported)
        insist(orig["sha256"]==sha(video),"导入文件已改变")
        if orig.get("advertised_s") and abs(d-float(orig["advertised_s"]))>1: issues.append("页面时长与视频差超过一秒")
    speech=[]
    if a:
        wav=out/"speech.wav"
        run("ffmpeg",*common,"-map",f'0:{a["index"]}',"-vn","-ar","16000","-ac","1","-c:a","pcm_s16le","-n",wav)
        delta=float(a.get("start_time",0))-float(v.get("start_time",0))
        if abs(delta)>.04: issues.append(f"音轨起点相对画面 {delta:+.3f} 秒，听写需校正")
        if asr:
            speech=transcript(wav,out/"transcript.json",model)
    else:
        issues.append("未见音轨，核对原片")
    # Sample exact frame numbers before/within/after each candidate interval.
    frames=set()
    shots=[]
    for i,(x,y) in enumerate(zip(marks,marks[1:]),1):
        samples=sorted({x,(x+y-1)//2,y-1}|set(range(x,y,max(1,round((y-x)/max(1,(ts[y]-ts[x])/2))))))
        frames.update(samples)
        shots.append([f"R{i:02}",x,y,duration(ts[x]),duration(ts[y])," ".join(map(str,samples))])
    selected=sorted(frames)
    sel="+".join("eq(n\\,"+str(n)+")" for n in selected)
    save(out/"sample.ff","select='"+sel+"',scale=400:320:force_original_aspect_ratio=decrease,pad=400:320:(ow-iw)/2:(oh-ih)/2,setsar=1,tile=3x4:nb_frames=12:padding=2:color=black")
    vf=(out/"sample.ff").read_text(encoding="utf-8").strip()
    filter_args=["-vf",vf] if len(vf)<22000 else ["-/filter:v",out/"sample.ff"]
    run("ffmpeg",*common,"-map","0:"+idx,*filter_args,"-fps_mode","passthrough","-q:v",2,"-an","-n",out/"page-%03d.jpg")
    insist(len(list(out.glob("page-*.jpg")))==math.ceil(len(selected)/12),"联系表数量不足")
    save(out/"page-index.json",[dict(page=k//12+1,cell=k%12+1,frame=n,sec=duration(ts[n])) for k,n in enumerate(selected)])
    buf=io.StringIO()
    csvout=csv.writer(buf,lineterminator="\n")
    csvout.writerow("镜号 入帧 出帧不含 入秒 出秒 取样帧 画面事实 机位运镜 动作前后 台词及声源 音乐拟音 剪辑动机 情绪转折 改编功能 证据范围".split())
    for row in shots: csvout.writerow(row+[""]*9)
    save(out/"director.csv","\ufeff"+buf.getvalue())
    meta=dict(file=str(video.relative_to(root).as_posix()),sha256=sha(video),seconds=duration(d),frames=len(times),
        fps=v.get("avg_frame_rate"),size=[v["width"],v["height"]],audio=bool(a),sampled_frames=len(selected),
        candidate_cuts=auto,intervals=len(shots),transcript_windows=len(speech),issues=issues,
        status="仅机器分析。结合原片、帧页和声音校正切点、对白与片尾，人工填写导演表")
    save(out/"evidence.json",meta)
    return meta

def take_frame(vid,frame,out,fit=None,aspect=None):
    insist(frame>=0 and out.suffix.lower()==".png","帧号从零起，导出 PNG")
    receipt=out.with_suffix(".origin.json")
    insist(not out.exists() and not receipt.exists(),"目标图片或来源记录已存在，请换新文件名")
    vf=f"select=eq(n\\,{frame})"
    edit={}
    if fit is not None:
        insist(re.fullmatch(r"[1-9]\d{0,3}x[1-9]\d{0,3}",fit),"请用 720x1280 这样的尺寸")
        w,h=map(int,fit.split("x"))
        insist(not w%2 and not h%2 and w<=8192 and h<=8192 and aspect and ratio(f"{w}:{h}")==ratio(aspect),
               "须为符合项目比例的偶数尺寸，每边最多 8192 像素")
        stream=main_stream(probe(file(vid),"-show_streams")["streams"],"video")
        insist(stream and stream.get("sample_aspect_ratio") in (None,"N/A","1:1"),"请先核对源片像素比例")
        vf+=f",scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}:exact=1,setsar=1"
        edit=dict(original_size=[stream["width"],stream["height"]],fit=fit,video_filter=vf)
    out.parent.mkdir(parents=True,exist_ok=True)
    run("ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe","-i",file(vid),
        "-map","0:V:0","-vf",vf,"-frames:v",1,"-n",out)
    insist(out.exists(),"目标帧不存在")
    result=dict(frame=frame,from_take_sha256=sha(vid),image_sha256=sha(out),**edit)
    save(receipt,result)
    return result
