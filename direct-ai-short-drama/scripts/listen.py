"""Join matched excerpts for listening. Always writes a NEW mono review WAV, never replaces a master."""
import argparse
import array
import math
from pathlib import Path
import sys
import wave
from local_media import cli, file, report, run
from review_audio import track_for, validate

SR = 24000


def excerpt(path,start,end):
    start,end=map(float,(start,end))
    if not (0 <= start < end and end-start <= 120):
        raise ValueError("请提供以秒计的有效短句窗口，每段最长两分钟")
    index=track_for(path)["index"]
    raw,_=run("ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe",
              "-ss",start,"-i",file(path),"-t",end-start,"-map",f"0:{index}","-vn","-ac","1","-ar",SR,
              "-f","f32le","pipe:1")
    samples=array.array("f",raw)
    if sys.byteorder!="little":
        samples.byteswap()
    if not samples or len(samples)<(end-start-.04)*SR:
        raise ValueError(f"{Path(path).name} 试听超出可用音轨")
    step=SR//50
    energy=[sum(t*t for t in samples[i:i+step])/step for i in range(0,len(samples),step)]
    threshold=max(1e-9, max(energy)*.005)
    active=[v for v in energy if v>threshold]
    if not active:
        raise ValueError(f"{Path(path).name} 所选区域无有效声音")
    scale=min(.145/math.sqrt(sum(active)/len(active)),.86/max(map(abs,samples)))
    fade=min(int(.009*SR),len(samples)//2)
    for j in range(fade):
        samples[j]*=j/fade
        samples[-1-j]*=j/fade
    y=array.array("h",(round(x*32767*scale) for x in samples))
    if sys.byteorder!="little":
        y.byteswap()
    return y.tobytes(),round(20*math.log10(scale),2)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--part",action="append",nargs=3,required=True,metavar=("FILE","START","END"))
    p.add_argument("--out",required=True)
    p.add_argument("--gap",type=float,default=.42)
    args=p.parse_args()
    path=Path(args.out)
    if not 0<=args.gap<=5 or path.suffix.lower()!=".wav":
        raise ValueError("间隔为 0 到 5 秒，输出须为新 WAV 文件")
    if path.exists():
        raise FileExistsError(path)
    cuts=[]; buf=bytearray()
    for name,a,b in args.part:
        part,change=excerpt(name,a,b)
        if buf:
            buf.extend(b"\x00\x00"*round(args.gap*SR))
        cuts.append({"source":Path(name).name,"from_s":a,"to_s":b,"at_s":round(len(buf)/2/SR,4),"gain_dB":change})
        buf.extend(part)
    with path.open("xb") as handle, wave.open(handle,"wb") as target:
        target.setparams((1,2,SR,0,"NONE","not compressed"))
        target.writeframes(buf)
    report({"review_only":True, "duration":round(len(buf)/2/SR,4),"parts":cuts,
            "ready":True,"path":str(path.resolve()),**validate(path,len(buf)/2/SR)})


if __name__=="__main__":
    sys.exit(cli(main))
