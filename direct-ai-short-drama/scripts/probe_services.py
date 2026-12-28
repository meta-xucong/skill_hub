"""Read-only connection checks. No project creation, prompts, uploads or purchases."""
import http.client
import sys
import tempfile
import json
import os
from pathlib import Path
import time
from decimal import Decimal

from project import codex_skills, insist, load, local, state
from slate import money
import takes

TTL = 600
IMAGE_MODEL = "gpt-image-2"
IMAGE_TOOL = codex_skills()/".system/imagegen/scripts/image_gen.py"


def binding(root):
    f = local(root, "private/studio.json")
    if not f.exists():
        return None
    pid = load(f)["projectId"]
    insist(isinstance(pid, str) and pid.strip(), "缺项目关联")
    return pid


def fresh(t):
    return type(t) in (int, float) and 0 <= time.time()-t < TTL


def host(root, stream, studio):
    raw = stream.read(8193) if stream else ""
    insist(len(raw) <= 8192, "快照过大")
    data = json.loads(raw.lstrip("\ufeff"))
    insist(data["schema"] == 1 and data["localId"] == state(root)["localId"]
           and fresh(data["observed"]), "检查结果不是当前项目或已过期")
    if studio:
        insist(data["projectId"] == binding(root), "Studio 制作已变")
    return data


def check_studio(log, snapshot, new):
    s = snapshot.get("studio", {})
    if not isinstance(s,dict):
        s = {}
    for field, good, repair in [
        ("rules","两份指导已读取","恢复 OpenMontage 连接并读取 Studio 两份指导"),
        ("signedIn","已登录","在 OpenMontage 完成登录"),
        ("connected","连接可用","恢复 Studio 账户连接"),
        ("fullAccess","完整访问已开启","在 Studio 核对本次制作所需访问权限"),
        ("folder","已配置制作目录","在 Studio 设置制作目录")]:
        log.check("studio."+field, s.get(field) is True, good, repair)
    linked = snapshot.get("projectId") is not None
    if linked:
        log.check("studio.read", not new and s.get("read") is True and not s.get("failed"),
                  "已读回绑定的制作", "检查绑定和读取权限，续做时去掉 --new-studio")
    else:
        log.check("studio.list", new and s.get("listed") is True and not s.get("failed"),
                  "可列制作，新片尚未创建", "续作绑定原制作。新片显式加 --new-studio 并核对列表")
    if not s.get("provider"):
        log.warn("studio.provider","未证实 Studio 内生成连接。外部直连单独检查")
    log.warn("studio.write","只读检查，实际写入需要本次运行授权并回读")


def key_configured(name):
    value = os.environ.get(name, "").strip()
    return bool(value and value.isascii() and value.isprintable() and not any(c.isspace() for c in value))


def image_origin():
    return (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/") == "https://api.openai.com/v1"


def image_access():
    insist(image_origin() and key_configured("OPENAI_API_KEY"), "需要 OpenAI 官方入口及有效的本机绑定")
    conn = http.client.HTTPSConnection("api.openai.com",timeout=15)
    try:
        headers = {"Authorization":"Bearer "+os.environ["OPENAI_API_KEY"].strip()}
        for env, header in [("OPENAI_ORG_ID","OpenAI-Organization"),("OPENAI_PROJECT_ID","OpenAI-Project")]:
            if os.environ.get(env):
                headers[header] = os.environ[env]
        conn.request("GET", "/v1/models/"+IMAGE_MODEL, headers=headers)
        resp = conn.getresponse()
        if resp.status == 402:
            raise ValueError("BALANCE_INSUFFICIENT")
        insist(resp.status == 200, "HTTP_"+str(resp.status))
        doc = json.loads(resp.read(262144))
        insist(doc.get("id") == IMAGE_MODEL and doc.get("object") == "model", "模型不符")
    except (http.client.HTTPException, OSError, UnicodeError):
        raise ValueError("模型读取失败，检查网络和本机配置") from None
    finally:
        conn.close()
    return "可读取 gpt-image-2 模型信息"


def image_dry(tool):
    from probe_media import execute
    tool = tool.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="drama-image-") as d:
        execute(sys.executable,"-B","-c","from openai import OpenAI",cwd=d)
        raw = execute(sys.executable,"-B",tool,"generate","--model",IMAGE_MODEL,
                      "--quality","high","--size","1536x864","--output-format","png",
                      "--prompt","local preflight","--no-augment","--dry-run",cwd=d)
        data = json.loads(raw)
        insist(data.get("model")==IMAGE_MODEL and data.get("endpoint")=="/v1/images/generations",
               "预演规格不符")
    return "SDK 已导入，GPT Image 2 参数离线预演通过"


def check_image(log, args, snapshot):
    if args.image_route == "builtin":
        log.check("image.builtin", snapshot.get("image") is True,
                  "内置生图工具可见", "连接支持参考图的生图工具并刷新宿主检查")
        if args.exact_image:
            log.block("image.version","内置工具未提供可核实的精确模型，请核对用户允许的指定模型入口")
        else:
            log.warn("image.version","内置工具未报告精确版本")
    else:
        log.test("image.cli",lambda:image_dry(args.image_tool),"配置 imagegen CLI、OpenAI SDK 并核对 --image-tool")
        ok = key_configured("OPENAI_API_KEY") and image_origin()
        log.check("image.binding", ok, "官方入口已有本机绑定", "核对本机官方入口及 OPENAI_API_KEY，不传密钥到对话")
        if ok and args.live:
            log.test("image.model",image_access,"检查模型权限、组织、项目和网络")
        else:
            log.block("image.model","未验证模型可见性。授权后带 --live 只读核对")
    log.warn("image.credit","未验证实际生成权限和额度。不得据此认定有余额或切换入口")


def estimate(root):
    plan_file = local(root,"plan.json")
    plan = load(plan_file) if plan_file.is_file() else {}
    shots = plan.get("shots",[])
    accepted = {o["shot"] for o in plan.get("orders",[]) if o["state"]=="accepted"}
    pending = [s for s in shots if s["mode"]!="reuse" and s["id"] not in accepted]
    if shots and not pending:
        return None
    if pending:
        insist(plan.get("route")=="wokey-direct" and plan.get("model")==takes.MODEL
               and plan.get("resolution") and all(s["mode"]=="first_frame" and not s.get("options")
               for s in pending),"核实待拍规格")
    lengths = [money(s["seconds"]) for s in pending] or [Decimal(6)]
    insist(all(x > 0 and int(x)==x for x in lengths), "需正整数秒")
    doc = takes.call(takes.BASE+"/models")
    total = sum(money(takes.price(plan.get("ratio","16:9"),int(n),
                plan.get("resolution","720p"),doc)["usd"]) for n in lengths)
    return ("计划未验收镜头估价" if shots else "试算 720p 单镜 6 秒") + f" USD {total}", total


def check_video(log, args, root):
    if not args.live:
        log.check("video.binding",key_configured("WOKEY_API_KEY"),"已有本机绑定","配置本机 WOKEY_API_KEY")
        log.block("video.live","离线未核对报价和余额。授权后加 --live")
        return
    try:
        quote = estimate(root)
    except Exception as e:
        log.fail("video.quote",e,"核对计划、模式、规格、当前模型目录和网络")
        return
    if quote is None:
        log.skip("video.reuse","计划没有待拍镜头，未访问服务")
        return
    summary, cost = quote
    log.ok("video.quote",summary+"，不含返工与在途结算")
    if not key_configured("WOKEY_API_KEY"):
        log.block("video.binding","缺本机 WOKEY_API_KEY，鉴权和余额未验证")
        return
    try:
        limit = takes.funds(cost)
        log.ok("video.balance","钱包足够本次估算，未预留款项")
        if limit == "limit_unreported":
            log.warn("video.limit","服务未报告密钥额度")
        else:
            log.ok("video.limit","密钥额度足够本次估算")
        takes.items(takes.call(takes.BASE+"?limit=20"))
        log.ok("video.orders","可读取近期订单列表，未提交")
    except Exception as e:
        log.fail("video.account",e,"检查鉴权、余额、密钥额度和原单读取权限，暂缓新单")
