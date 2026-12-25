"""Local, fixed-length dialogue repair on PCM stems. No voice cloning. Time is absolute in seconds."""
import argparse, math, sys, hashlib, subprocess
from pathlib import Path
from project import runtime, load, save, insist, file, sha, HERE
from local_media import cli, report, run, streams, main_stream

def patch(source,recipe,output):
    runtime()
    import numpy as np
    src=file(source)
    v=main_stream(streams(src),"audio")
    insist(v and v["channels"] in (1,2) and v["codec_name"] in ("pcm_s16le","pcm_s24le","pcm_s32le"),"用 16/24/32 位单声道或双声道 PCM 整数 WAV 原声或母带")
    rate=int(v["sample_rate"])
    chans=v["channels"]
    out=Path(output)
    insist(out.suffix.lower()==".wav" and not out.exists() and not out.with_suffix(".patch.json").exists(),"输出必须是新 WAV")
    a,_=run("ffmpeg","-v","error","-xerror","-protocol_whitelist","file,pipe","-i",src,"-map","0:a:0","-f","s32le","pipe:1")
    pcm=np.frombuffer(a,dtype="<i4").reshape(-1,chans)
    changed=pcm.copy()
    edits=load(recipe)
    prior=0
    detail=[]
    def pos(t):return round(float(t)*rate)
    for item in edits:
        begin,end=pos(item["start"]),pos(item["end"])
        insist(prior<=begin<end<=len(pcm) and end-begin>=rate*.04,"修订窗口无效、重叠或过短")
        prior=end
        base=pcm[begin:end].astype("float64")/2147483648
        n=end-begin
        x=base.mean(axis=1)
        act=x.copy()
        times=(np.arange(n)+begin)/rate
        def points(key):
            arr=np.array(item[key],dtype=float)
            insist(len(arr)>0 and arr.ndim==2 and arr.shape[1]==2 and np.isfinite(arr).all() and
                   np.all(np.diff(arr[:,0])>0) and arr[0,0]>=begin/rate-.0001 and arr[-1,0]<=end/rate+.0001,
                   "曲线按绝对秒递增并限制在窗口内")
            return arr[:,0],arr[:,1]
        if "pitch_st" in item or "duration" in item:
            import parselmouth as pm
            from parselmouth.praat import call
            snd=pm.Sound(x,sampling_frequency=rate)
            obj=call(snd,"To Manipulation",.005,float(item.get("floor",85)),float(item.get("ceiling",640)))
            if "pitch_st" in item:
                secs,steps=points("pitch_st")
                tier=call(obj,"Extract pitch tier")
                pairs=[(call(tier,"Get time from index",i),call(tier,"Get value at index",i))
                       for i in range(1,call(tier,"Get number of points")+1)]
                insist(pairs,"未检出有声段，换窗口或调整 pitch 范围")
                call(tier,"Remove points between",0.,snd.xmax)
                for at,hz in pairs:
                    offset=float(np.interp(at+begin/rate,secs,steps))
                    call(tier,"Add point",float(at),float(hz)*2**(offset/12))
                call([obj,tier],"Replace pitch tier")
            if "duration" in item:
                secs,vals=points("duration")
                insist(min(vals)>0 and max(vals)<=3,"时值比例异常")
                tier=call(obj,"Extract duration tier")
                for t,w in zip(secs,vals):call(tier,"Add point",max(0.,float(t-begin/rate)),float(w))
                call([obj,tier],"Replace duration tier")
            y=call(obj,"Get resynthesis (overlap-add)").values[0]
            insist(abs(n-len(y))<=max(96,.01*n),"时值曲线需在窗口内补偿，不让尾字被截断")
            act=np.interp(np.linspace(0,len(y)-1,n),np.arange(len(y)),y)
        if "gain_db" in item:
            t,gain=points("gain_db")
            act=act*10**(np.interp(times,t,gain)/20)
        fade=min(n//3,max(2,pos(item.get("fade_ms",12)/1000)))
        weight=np.ones(n)
        weight[:fade]=np.sin(np.linspace(0,np.pi/2,fade))**2
        weight[-fade:]=weight[:fade][::-1]
        new=base+((act-x)*weight)[:,None]
        insist(np.isfinite(new).all() and np.max(np.abs(new))<.99999,"峰值过高，调低局部增益")
        changed[begin:end]=np.rint(new*2147483648).astype("<i4")
        detail.append(dict(start_sample=begin,end_sample=end,reason=item["why"]))
    insist(len(edits) and not np.array_equal(changed,pcm),"没有实际变化")
    import wave
    # Write 32-bit PCM to preserve the exact original sample values outside the edit.
    with out.open("xb") as fh, wave.open(fh,"wb") as w:
        w.setparams((chans,4,rate,0,"NONE","none"))
        w.writeframes(changed.tobytes())
    with wave.open(str(out),"rb") as w:
        test=np.frombuffer(w.readframes(w.getnframes()),dtype="<i4").reshape(-1,chans)
        insist(test.shape==pcm.shape,"声道或长度异常")
    prior=0
    for d in detail:
        insist(np.array_equal(test[prior:d["start_sample"]],pcm[prior:d["start_sample"]]),"窗口外有差异")
        prior=d["end_sample"]
    insist(np.array_equal(test[prior:],pcm[prior:]),"片尾差异")
    info=dict(samples=len(test),sample_rate=rate,source=sha(src),fixed=sha(out),windows=detail,unchanged_elsewhere=True)
    save(out.with_suffix(".patch.json"),info)
    return info
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source");p.add_argument("recipe");p.add_argument("output")
    a=p.parse_args()
    report(patch(a.source,a.recipe,a.output))
if __name__=="__main__":sys.exit(cli(main))
