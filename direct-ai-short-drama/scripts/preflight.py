"""Preflight for one stage or the full film. Only --live can query providers."""
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import project
from project import fingerprint, insist, load, local, save, state
import probe_media as media
import probe_services as services

SCOPES = ("plan","analyse","voice","edit","render","studio","image","video","full")
DEFAULT_MOTION = getattr(project, "DEFAULT_MOTION", project.SETUP.parent/"motion")
RECORD = "private/preflight.json"


def options(parser):
    parser.add_argument("--scope",choices=SCOPES,default="full")
    parser.add_argument("--live",action="store_true",help="仅只读查询已授权的接口")
    parser.add_argument("--record",action="store_true",help="保存完整流程检查结果并启用付费前检查")
    parser.add_argument("--host-stdin",action="store_true",help="从标准输入接收本次宿主证据")
    parser.add_argument("--new-studio",action="store_true",help="仅限尚未创建的制作")
    parser.add_argument("--motion",type=Path,default=Path(os.getenv("DRAMA_MOTION_DIR") or DEFAULT_MOTION))
    parser.add_argument("--min-free-gib",type=float)
    parser.add_argument("--asr",action="store_true")
    parser.add_argument("--voice",action="store_true")
    parser.add_argument("--model",type=Path)
    parser.add_argument("--source",choices=("local","douyin","web"),default="local")
    parser.add_argument("--image-route",choices=("builtin","api","skip"),default="builtin")
    parser.add_argument("--image-tool",type=Path,default=services.IMAGE_TOOL)
    parser.add_argument("--exact-image",action="store_true")
    parser.add_argument("--video-route",choices=("wokey","skip"),default="wokey")


class Checks:
    def __init__(self):
        self.items = []

    def add(self,name,status,message):
        self.items.append(dict(id=name,status=status,detail=message))
        return status == "pass"

    def ok(self,key,note):
        return self.add(key,"pass",note)

    def warn(self,key,note):
        return self.add(key,"warning",note)

    def block(self,key,note):
        return self.add(key,"blocked",note)

    def skip(self,key,note):
        return self.add(key,"skipped",note)

    def check(self,key,condition,good,repair):
        return self.ok(key,good) if condition else self.block(key,repair)

    def fail(self,key,exc,repair):
        # Never serialize exceptions, server response bodies or subprocess logs.
        code = str(exc)
        if code == "BALANCE_INSUFFICIENT":
            repair = "余额或密钥额度不足。停新增计费并告知用户，继续取回原单"
        elif not re.fullmatch(r"HTTP_\d{3}|BALANCE_UNVERIFIED",code):
            code = "timeout" if isinstance(exc,(TimeoutError,subprocess.TimeoutExpired)) else type(exc).__name__
        return self.block(key, f"{code} · {repair}")

    def test(self,key,fn,repair):
        try:
            return self.ok(key,fn())
        except Exception as exc:
            return self.fail(key,exc,repair)

    def result(self,scope):
        blocked = [i["id"] for i in self.items if i["status"]=="blocked"]
        warning = any(i["status"]=="warning" for i in self.items)
        return dict(scope=scope,status="blocked" if blocked else ("review" if warning else "pass"),
                    blocked=blocked,checks=self.items)


def storage(root, minimum):
    base = root
    while not base.exists() and base.parent != base:
        base = base.parent
    insist(base.is_dir() and math.isfinite(minimum) and minimum >= 0,"目录或空间要求无效")
    free = shutil.disk_usage(base).free / (1024**3)
    insist(free >= minimum, "空间不足")
    with tempfile.TemporaryDirectory(dir=base,prefix="drama-write-") as tmp:
        p = Path(tmp)/"check"
        p.write_bytes(b"ok")
        insist(p.read_bytes() == b"ok","无法写回")
    return base, free


def dependencies(log,root,args):
    scope = args.scope
    full = scope == "full"
    log.check("python",sys.version_info >= (3,10),sys.version.split()[0],"使用 Python 3.10 或更新版本")
    minimum = args.min_free_gib
    if minimum is None:
        minimum = 0.001 if scope in ("studio","plan") else 0.125
    base = None
    try:
        base, free = storage(root,minimum)
        log.ok("storage",f"工作卷可读写，余 {free:.2f} GiB，检查下限 {minimum:g} GiB")
        if free < 5 and scope not in ("studio","plan"):
            log.warn("storage.reserve","余量低于 5 GiB，按实际素材与中间文件重新估算")
    except Exception as exc:
        log.fail("storage",exc,f"检查工作卷写入权限、路径和可用空间，至少 {minimum:g} GiB")
    if scope in ("plan","studio"):
        return
    ff = log.test("ffmpeg",lambda:media.version("ffmpeg"),"安装 FFmpeg 并配置 PATH 或 FFMPEG_EXE")
    fp = log.test("ffprobe",lambda:media.version("ffprobe"),"配置同版 FFPROBE_EXE 或 PATH")
    if scope == "image":
        return
    if ff and fp and base:
        log.test("codecs",lambda:media.codec_check(base),"核对 lavfi、libx264、AAC、PCM 和完整解码能力")
    else:
        log.skip("codecs","先修复媒体工具与工作卷")
    if (full or scope=="analyse") and args.source!="local":
        pkg = "requests" if args.source=="douyin" else "yt_dlp"
        log.test("source."+pkg,lambda:media.module_check(pkg),"检查当前 Python 环境和 "+pkg)
    if args.asr or args.model:
        log.test("asr",lambda:media.speech("asr",args.model),"核对 DRAMA_RUNTIME、NumPy、sherpa-onnx、int8 模型和 tokens.txt")
    elif full or scope=="analyse":
        log.skip("asr","未选本地听写，按需加 --asr")
    if args.voice or scope=="voice":
        log.test("voice",lambda:media.speech("voice"),"安装 NumPy 和 praat-parselmouth，核对 DRAMA_RUNTIME")
    elif full or scope=="edit":
        log.skip("voice","未选变调，按需加 --voice")
    if full or scope=="render":
        motion = args.motion.expanduser().resolve()
        node = log.test("node",lambda:media.execute(media.node(),"--version").decode().strip(),"安装支持模板的 Node.js")
        log.test("npm",media.npm_version,"检查 Node 配套 npm")
        deps = log.test("remotion.packages",lambda:media.packages(motion),
                        "指定可信 --motion 目录，使用随附锁文件在空目录执行 npm ci")
        browser = node and deps and log.test("remotion.browser",lambda:media.browser(motion),
                       "在渲染目录用本地 Remotion CLI 准备配套浏览器并核对启动权限")
        if browser and ff and fp and base:
            log.test("remotion.render",lambda:media.render(motion),
                     "检查渲染目录权限、浏览器、媒体编解码与中文字体，参见 preflight.md")
        else:
            log.block("remotion.render","先修复上游依赖，再实渲模板和中文声画")


def run(root,args,stream=None):
    full = args.scope == "full"
    studio = full or args.scope == "studio"
    image = args.scope == "image" or (full and args.image_route != "skip")
    video = args.scope == "video" or (full and args.video_route != "skip")
    insist(not args.record or full,"只有全流程可用 --record，局部检查不能代替全流程")
    insist(not (image and args.image_route=="skip" or video and args.video_route=="skip"),
           "专项检查不能跳过该专项")
    log = Checks()
    snapshot = {}
    if studio or (image and args.image_route=="builtin"):
        try:
            snapshot = services.host(root,stream,studio)
            log.ok("host","已匹配当前项目与时间")
        except Exception as exc:
            log.fail("host",exc,"由当前宿主执行 host_probe.js，经 --host-stdin 传入十分钟内的正确项目检查结果")
    if args.record:
        # Do not retain an earlier success after starting another run.
        with project.lock(root):
            project_id = state(root)["localId"]
            marker = dict(status="incomplete",started=time.time_ns())
            save(local(root,RECORD),marker,True)
    dependencies(log,root,args)
    if studio and snapshot:
        services.check_studio(log,snapshot,args.new_studio)
    if image:
        services.check_image(log,args,snapshot)
    elif full:
        log.skip("image","此次不生成新首帧")
    if video:
        services.check_video(log,args,root)
    elif full:
        log.skip("video","此次不生成新视频")
    if snapshot and not services.fresh(snapshot["observed"]):
        log.block("host.expired","宿主检查结果已过期，请刷新")
    result = log.result(args.scope)
    if args.record:
        record = dict(result, schema=1,localId=project_id,checked=time.time(),
                      observed=snapshot.get("observed"),studio=fingerprint(snapshot.get("projectId")),
                      image=args.image_route,video=args.video_route)
        with project.lock(root):
            insist(load(local(root,RECORD))==marker and project_id==state(root)["localId"],
                   "已有后续预检或项目已改变，使用最新检查")
            save(local(root,RECORD),record,True)
    return result


def summary(root):
    f = local(root,RECORD)
    if not f.is_file():
        return {"status":"required" if state(root).get("full") else "not_recorded"}
    try:
        data = load(f)
        if (data.get("schema") != 1 or data["localId"] != state(root)["localId"]
                or data["studio"] != fingerprint(services.binding(root))
                or not services.fresh(data["checked"]) or not services.fresh(data["observed"])):
            return {"status":"expired"}
        return dict(status=data["status"],blocked=data["blocked"],checked=data["checked"])
    except (KeyError,TypeError,ValueError,OSError,AttributeError):
        return {"status":"invalid"}


def before_charge(root,route):
    """Full jobs must have a recent successful check for the relevant stages."""
    if not state(root).get("full") and not local(root,RECORD).exists():
        return
    data = load(local(root,RECORD)) if local(root,RECORD).is_file() else {}
    category = "video" if route=="wokey" else "image"
    insist(data.get(category)==route and summary(root)["status"] in ("review","pass","blocked")
           and data.get("scope")=="full","完整制作请先刷新对应入口的 preflight --record")
    checks = {c["id"]:c["status"] for c in data["checks"]}
    required = {"host","studio.read","studio.rules","studio.connected","studio.signedIn","studio.fullAccess",
                "studio.folder","storage","python","ffmpeg","ffprobe","codecs","node","npm","remotion.packages",
                "remotion.browser","remotion.render"}
    required |= ({"video.quote","video.balance","video.orders"} if route=="wokey"
                 else {"image.cli","image.binding","image.model"})
    insist(all(checks.get(key)=="pass" for key in required)
           and not any(v=="blocked" and k.startswith(("host","studio.",category+"."))
                       for k,v in checks.items()), "完整制作需先通过目标制作读回、渲染与对应接口检查")
