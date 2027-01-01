"""Local dialogue replacement with an explicit clean bed. Copy video packets unchanged."""
import re
import shutil
import wave
from tempfile import TemporaryDirectory

from project import insist, local, media, load, save, sha, runtime
from local_media import main_stream, run, streams, ratio
from review_audio import source_info
import cut
import tts_bailian as api

runtime()
import numpy as np

R = 48000


def frame(t):
    return round(t*R)


def pcm(f, n=None, filters=None):
    opt = ["-af", filters] if filters else []
    data, _ = run("ffmpeg", "-nostdin", "-v", "error", "-xerror", *cut.input_args(f),
                  "-map", "0:a:0", "-vn", *opt, "-ar", R, "-ac", 2, "-f", "s32le", "pipe:1")
    x = np.frombuffer(data,"<i4").reshape(-1,2).astype("float64") / 2147483648
    insist(len(x) and (n is None or len(x)==n), f"{f.name} 需要与画面等长的干净分轨")
    return x


def write(f, x):
    insist(np.isfinite(x).all() and np.max(abs(x)) <= 1, "混音峰值越界")
    raw = np.clip(np.rint(x*8388608), -8388608, 8388607).astype("<i4")
    with wave.open(str(f),"wb") as wf:
        wf.setparams((2,3,R,0,"NONE",""))
        wf.writeframes(raw.view("u1").reshape(-1,4)[:,:3].tobytes())


def prepare(root, base, tl, cfg, video=None):
    n = frame(tl["frames"]/tl["rate"])
    motion = load(media(base,"motion/edit.json"))
    insist(all(motion[k]==tl[k] for k in ("rate","frames","cuts","dialogue")), "剪辑表与渲染工程不同步")
    if cfg.get("voice_patch"):
        load(media(root,cfg["voice_patch"]))
    if not video:
        video = "motion.mp4" if (base/"motion.mp4").is_file() else "film.mp4"
        f = media(base,video)
    else:
        f = media(root,video)
    v = main_stream(streams(f),"video")
    insist(v and int(v["width"]) == tl["width"] and int(v["height"]) == tl["height"]
           and ratio(v["avg_frame_rate"]) == tl["rate"] and int(v.get("nb_frames",0))==tl["frames"],
           "视频与时间线不一致，拒绝下单")
    files = ["timeline.json","film.srt","motion/index.jsx","motion/edit.json",
             "motion/package.json","motion/package-lock.json"]
    for c in tl["cuts"]:
        insist(re.fullmatch(r"c[0-9]+\.mp4",c["src"]), "请使用标准中间片")
        files.append("motion/public/"+c["src"])
    material = [(x, media(base,x)) for x in dict.fromkeys(files)]
    master = media(base,"motion/public/master.wav")
    tracks = cfg.get("bed_tracks", [])
    insist(isinstance(tracks,list) and (tracks or cfg.get("dry_speech_only") is True),
           "请指定等长无目标人声底轨。只有纯对白原片才可明确选择干声模式")
    if cfg.get("finish"):
        info = cfg["finish"]
        finished = media(root,info["file"])
        audio = main_stream(streams(finished),"audio")
        insist(sha(finished)==info["sha256"] and finished.suffix.lower()==".wav" and
               audio["channels"]==2 and int(audio["sample_rate"])==R and audio["codec_name"].startswith("pcm_"),
               "外部母带文件、采样率或摘要不匹配")
        pcm(finished,n)
    original = pcm(master,n)
    bed = np.zeros_like(original)
    for item in tracks:
        path = media(root,item)
        insist(path != master and sha(path) != sha(master), "禁止把原终混当作无对白底轨")
        bed += pcm(path,n)
    gain = cfg.get("bed_gain_db",0)
    insist(type(gain) in (int,float) and -60 <= gain <= 12, "底轨增益不合法")
    bed *= 10**(gain/20)
    insist(np.max(abs(bed))<=1, "底轨削波")
    return dict(source=f, source_sha=sha(f), original=original, bed=bed, files=material,
                binding={name:sha(p) for name,p in material}, master_sha=sha(master))


def active(x):
    # Remove boundary silence only. Keep breaths, stop closures and pauses in the line.
    k = R//200
    v = np.max(np.abs(x), axis=1)
    a = np.maximum.reduceat(v, np.arange(0,len(v),k))
    live = np.flatnonzero(a > max(.0006, .004*a.max()))
    insist(len(live)>1, "语音没有可听内容")
    return x[max(0,(live[0]-3)*k):min(len(x),(live[-1]+5)*k)].copy()


def level(x):
    win = R//50
    y = x[:len(x)//win*win]
    insist(len(y)>0, "语音区间太短")
    return float(np.percentile(np.sqrt(np.mean(y.reshape(-1,win*2)**2, axis=1)),80))


def tighten(raw, gaps):
    """Time points are in raw take seconds. Never delete voiced samples."""
    if not gaps:
        return raw
    ceiling = np.max(abs(raw))*.035
    joined = raw.copy()
    fade = frame(.003)
    for a,b in reversed(gaps):
        l, r = frame(a),frame(b)
        insist(fade < l < r < len(joined)-fade and np.max(abs(joined[l-fade:r+fade])) < ceiling,
               "停顿剪点有声或越界，重新听对照，拒绝截字")
        w = np.linspace(0,1,fade)[:,None]
        joined[l-fade:l] = joined[l-fade:l]*(1-w)+joined[r:r+fade]*w
        joined = np.concatenate([joined[:l],joined[r+fade:]])
    return joined


def place(old, bed, voice, spec, source, tmp, *, joined_left=False, joined_right=False):
    lo,hi = map(frame,spec["window"])
    start, stop = map(frame,spec["sync"])
    room = stop-start
    insist(0<=lo<=start<hi<=len(old) and room>R//15, "配音区间太短")
    raw = pcm(source)
    selected = tighten(raw,spec["pauses"])
    if spec.get("use") is not None:
        left,right = map(frame,spec["use"])
        insist(not spec["pauses"] and 0 <= left < right <= len(raw), "核实回片区间，避免混用两种剪法")
        selected = raw[left:right]
    clip = active(selected)
    speed = 1
    if spec["fit"]=="window":
        speed = len(clip)/(room-.012*R)
        insist(.85 <= speed <= 1.15, f"字幕 {spec['rows']} 原速时长 {len(clip)/R:.3f}s，检查可用空隙或重排，未裁尾")
        write(tmp,clip)
        clip = pcm(tmp,filters=f"atempo={speed:.7f}")
        if len(clip)>room:
            speed *= (len(clip)+.014*R)/room
            insist(speed<=1.15, "原声过长，检查时间线")
            clip = pcm(tmp,filters=f"atempo={speed:.7f}")
    insist(len(clip)<=room, f"字幕 {spec['rows']} 原速 {len(clip)/R:.3f}s，空档 {room/R:.3f}s。调整起声或剪点，不自动变速或截尾")
    before = old[lo:hi]-bed[lo:hi]
    vol = level(clip)
    insist(vol>.0001, "语音有效电平过低")
    desired = np.clip(level(before), .025, .20) * 10**(spec["gain_db"]/20)
    gain = min(desired/vol, .87/np.max(abs(clip)))
    def envelope(n,fade):
        fade=min(n//2,fade)
        v=np.ones((n,1))
        v[:fade,0] = np.sin(np.linspace(0,np.pi/2,fade))**2
        v[-fade:,0]=v[:fade,0][::-1]
        return v
    mix = envelope(hi-lo, frame(.012))
    # An interior splice is already surrounded by replacement audio. A crossfade
    # there would bring the original speaker back underneath the next take.
    if joined_left:
        mix[:frame(.012)]=1
    if joined_right:
        mix[-frame(.012):]=1
    old[lo:hi] = old[lo:hi]*(1-mix) + bed[lo:hi]*mix
    track = slice(start, start+len(clip))
    line = clip * gain * envelope(len(clip),frame(.004))
    peak = np.max(abs(old[track]+line))
    if peak > .96:
        line *= min(1,max(0,.96-np.max(abs(old[track])))/np.max(abs(line)))
        insist(level(line)>.01,"底轨过响，请先调整分轨")
    voice[track] = line
    return dict(rows=spec["rows"], raw_s=round(len(raw)/R,4), inserted=[start/R,(start+len(clip))/R],
                tempo=round(speed,5), rms_db=round(20*np.log10(level(line)),2))


def render(root,base,dest,tl,cfg,scene,report,*,parts=None):
    bed = scene["original"].copy()
    voice = np.zeros_like(bed)
    windows = []
    with TemporaryDirectory(dir=root/"private") as tmp:
        from pathlib import Path
        rows = report["turns"] if parts is None else parts
        for i,row in enumerate(rows):
            src, _ = api.cached(root,row["body"])
            lo,hi=map(frame,row["window"])
            aligned=place(bed,scene["bed"],voice,row,src,Path(tmp)/"tmp.wav",
                          joined_left=i>0 and frame(rows[i-1]["window"][1])==lo,
                          joined_right=i+1<len(rows) and frame(rows[i+1]["window"][0])==hi)
            if windows:
                aligned["gap_from_previous_dub_s"]=round(aligned["inserted"][0]-windows[-1]["inserted"][1],4)
            windows.append(aligned)
    original = scene["source"]
    insist(sha(original)==scene["source_sha"] and sha(media(base,"motion/public/master.wav"))==scene["master_sha"]
           and all(sha(f)==scene["binding"][name] for name,f in scene["files"]), "合成期间原件有变，保留配音待重新对位")
    dest.mkdir(exist_ok=False)
    for name,path in scene["files"]:
        target = local(dest,name)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,target)
    master = dest/"motion/public/master.wav"
    if cfg.get("voice_patch"):
        from voice import patch
        path = media(root,cfg["voice_patch"])
        write(dest/"unpatched.wav",voice)
        report["voice_patch"] = patch(dest/"unpatched.wav",path,dest/"voice.wav")
        voice = pcm(dest/"voice.wav",len(bed))
    else:
        write(dest/"voice.wav",voice)
    write(dest/"backing.wav",bed)
    if cfg.get("finish"):
        info = cfg["finish"]
        # Verify the exact input and output of a local mastering pass before muxing.
        premaster = dest/"premaster.wav"
        write(premaster,bed+voice)
        insist(sha(premaster)==info["input_sha256"], "本次配音与送调声的混音不一致，请重新核对")
        shutil.copyfile(media(root,info["file"]),master)
        insist(sha(master)==info["sha256"], "响度处理后的母带已变")
        report["finish"] = dict(input_sha256=sha(premaster),sha256=sha(master))
    else:
        write(master,bed+voice)
    movie = dest/"dub.mp4"
    cut.ff(movie,*cut.input_args(original),*cut.input_args(master),"-map","0:v:0","-map","1:a:0",
           "-c:v","copy","-c:a","aac","-b:a","256k","-movflags","+faststart")
    report.update(alignment=windows, original=source_info(root,original), video=source_info(root,movie),
                  master=source_info(root,master), preview_input=source_info(root,movie))
    save(dest/"tts.json",report)
    result = cut.verify(root,dest.name,movie,original,"listen-"+dest.name)
    return dict(result, new_requests=report["new_requests"], estimate_cny=report["estimate_cny"],
                metered_list_cny=report["metered_list_cny"], video=report["video"], alignment=windows,
                next="先听新旧版，再复核口型与动作。原片完整保留，未自动定声。")
