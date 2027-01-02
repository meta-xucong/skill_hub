"""Local-only 720p Wokey transport. The approved original stays the visual authority."""
import hashlib
from pathlib import Path
from fractions import Fraction
from project import insist, local, sha
from local_media import run, probe, main_stream

PNG=b"\x89PNG\r\n\x1a\n"
JPEG=b"\xff\xd8\xff"


def mime(data):
    if data.startswith(PNG):
        return "png","image/png"
    insist(data.startswith(JPEG) and data.endswith(b"\xff\xd9"),"传输图格式异常")
    return "jpg","image/jpeg"


def wire(root, path, original, digest, ratio, resolution):
    """Never enlarge a source or silently flatten alpha. No upload, retry or approval."""
    insist(hashlib.sha256(original).hexdigest()==digest, "首帧有变化，重新核对原件")
    ext,content=mime(original)
    data=original
    preview=path
    # An operational threshold for this route, not a claimed server limit.
    if resolution=="720p" and ext=="png" and len(original)>1024**2:
        v=main_stream(probe(path,"-count_frames","-show_streams")["streams"],"video")
        insist(v and v["codec_name"]=="png" and v["nb_read_frames"]=="1","传输需要单帧 PNG")
        w,h=v["width"],v["height"]
        ar=Fraction(ratio.replace(":","/"))
        insist(abs(w/h/float(ar)-1)<=.01,"传输前发现画幅变化")
        size=min(720,w,h)
        x,y=(round(size*ar),size) if ar>=1 else (size,round(size/ar))
        x,y=min(x,w),min(y,h)
        insist(abs((x/y)/(w/h)-1)<=.01,"请按成片画幅重新准备首帧")
        fmt=v.get("pix_fmt")
        if fmt=="rgba":
            alpha,_=run("ffmpeg","-v","error","-i",path,"-vf","alphaextract","-frames:v","1","-f","rawvideo","pipe:1")
            insist(len(alpha)==w*h and min(alpha)==255,"先确认透明区域的背景，不能直接压成 JPEG")
        else:
            insist(fmt in {"rgb24","gray"},"首帧包含透明或特殊色彩信息，先核对可传输的 RGB 原件")
        data,_=run("ffmpeg","-v","error","-i",path,"-vf",f"scale={x}:{y}:flags=lanczos,setsar=1",
                   "-frames:v","1","-threads","1","-c:v","mjpeg","-q:v","2","-pix_fmt","yuvj444p","-f","image2pipe","pipe:1")
        ext,content=mime(data)
        insist(ext=="jpg" and len(data)<=1024**2,"传输副本仍偏大，保留原图，先核对细节再送拍")
        insist(sha(path)==digest,"转码期间首帧已改变")
        hx=hashlib.sha256(data).hexdigest()
        preview=local(root,f"private/transport/{digest}-{hx}.jpg")
        preview.parent.mkdir(parents=True,exist_ok=True)
        if not preview.exists():
            try:
                with preview.open("xb") as dst:
                    dst.write(data)
            except FileExistsError:
                pass
        insist(sha(preview)==hx,"传输图已被改变，请重新核对")
        check=main_stream(probe(preview,"-show_streams")["streams"],"video")
        insist(check and (check["width"],check["height"])==(x,y),"传输图尺寸有误")
    return data,dict(file=preview.relative_to(Path(root).resolve()).as_posix(),content_type=content,
                     sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),source_sha256=digest,
                     converted=preview!=path)
