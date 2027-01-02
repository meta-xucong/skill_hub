"""Make short direction drafts and check the LOCAL shot/receipt ledger. No provider calls."""
import argparse
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
import dialogue, voice_context
from local_media import cli, file, main_stream, probe, ratio, report, sha, streams


def insist(ok, message):
    if not ok:
        raise ValueError(message)


def record(obj, key):
    value = obj.get(key)
    insist(isinstance(value, str) and value.strip(), f"缺字段 {key}")
    return value.strip()


def money(x):
    n = Decimal(str(x))
    insist(n.is_finite() and n >= 0, "金额或秒数须为非负有限数")
    return n


def safeid(text):
    insist(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}",text),
           "使用短英文数字镜号，如 S06c")
    return text


def fingerprint(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def draft(plan, shot, warn, voice=None, block=None):
    cast = plan.get("cast",{})
    people = shot.get("people",[])
    insist(isinstance(people,list) and len(set(people)) == len(people), "people 需为不重复的角色列表")
    from visual import setting, actors
    people = actors(shot)
    text = [str(setting(plan,shot) or "").strip(),record(shot,"camera")]
    if people:
        text.append("出镜安排。" + "　".join(f"{p}，{record(cast,p)}" for p in people))
    text.extend([record(shot,"start"),record(shot,"action")])
    for i,line in enumerate(shot.get("lines",[])):
        who = record(line,"who")
        off = line.get("off",False)
        insist(isinstance(off,bool), "off 应为布尔值")
        insist(who in people or off, f"{who} 未列为出镜者，画外音请标 off")
        cue = dialogue.directions(voice,i) if voice else line.get("cue","")
        kind = "画外，"+record(cast,who) if off else "开口"
        reaction=line.get("reaction") or (line.get("beats") or [{}])[-1].get("reaction","")
        instruction=f"{who}{kind}。{cue}「{record(line,'say')}」"+reaction
        text.append(instruction)
        if block is not None:block.append(instruction)
    text.extend([record(shot,"end"),shot.get("sound",plan.get("sound",""))])
    return "\n".join(t.strip() for t in text if t.strip())


def inspect_take(root, obj):
    source = file(root/record(obj,"file"))
    digest = sha(source)
    insist(digest == record(obj,"sha256").lower(), f"{source.name} 与已验收版本不符")
    v = main_stream(streams(source),"video")
    insist(v, f"{source.name} 没有画面")
    frames = v.get("nb_frames")
    if not str(frames).isdigit():
        check = probe(source, "-select_streams", str(v["index"]), "-count_frames",
                      "-show_entries", "stream=nb_read_frames")
        frames = check["streams"][0].get("nb_read_frames")
    insist(str(frames).isdigit() and int(frames) > 1, f"{source.name} 不能当作动态回片")
    return digest


def audit(path, plan=None):
    import visual
    path = file(path)
    root = path.parent
    if plan is None:plan = json.loads(path.read_text(encoding="utf-8-sig"))
    if path.name=="plan.json":
        plan=voice_context.resolved(root,plan)
    shots = plan["shots"]
    insist(isinstance(shots,list) and shots,"没有镜头，请先写分镜")
    ar = ratio(plan["ratio"])
    price = plan.get("usd_per_second")
    if price is not None:
        price = money(price)
    active = {}
    attempts = defaultdict(list)
    known = Decimal(0)
    unknown = []
    import readthrough
    read_holds=readthrough.pending(root,plan)
    frozen = []
    balance = plan.get("balance","unknown")
    insist(balance in ("unknown","sufficient","insufficient"),"balance 取 unknown、sufficient 或 insufficient")
    if balance == "insufficient":
        frozen.append("余额或额度不足。停新单、报告、取回已受理素材")
    for item in plan.get("orders",[]):
        ticket = safeid(record(item,"attempt"))
        key = safeid(record(item,"shot"))
        insist(ticket not in active,"本地回单编号重复，同一单据不能重复计费")
        status = record(item,"state")
        insist(status in {"pending","unknown","retrieved","shortlisted","accepted","failed","rejected","unrelated"},
               f"{ticket} 的状态未识别")
        if item.get("usd") is None:
            unknown.append(ticket)
        else:
            known += money(item["usd"])
        if status == "unrelated" and item.get("reconciled") is not True:
            frozen.append(f"{ticket} 回片无关，先隔离并复核原订单和通道")
        if status == "unknown":
            frozen.append(f"{ticket} 是否受理不明，先查询原单")
        if item.get("fingerprint"):
            insist(re.fullmatch(r"[0-9a-f]{64}",item["fingerprint"]), f"{ticket} 指纹格式不符")
        attempts[key].append(item)
        active[ticket] = item
    states, seen, rows = {}, {}, []
    for s in shots:
        tag = safeid(record(s,"id"))
        insist(tag not in states, f"重复镜号 {tag}")
        mode = record(s,"mode")
        insist(mode in ("first_frame","text","reuse"),f"{tag} 模式不支持。复杂路由请按实际契约另审")
        row = {"id":tag,"warnings":[],"hold":[],"post":s.get("post","")}
        rows.append(row)
        warn, hold = row["warnings"], row["hold"]
        history = attempts[tag]
        if any(a["state"] in ("pending","unknown") for a in history):
            hold.append("原单尚未核清，只查原单")
        if any(a["state"]=="retrieved" for a in history):
            hold.append("回片已取回，先看听验收")
        accepted = [a for a in history if a["state"]=="accepted"]
        if accepted or mode=="reuse":
            source=s
            if accepted:
                selected=s.get("use_attempt")
                matches=[a for a in accepted if not selected or a["attempt"]==selected]
                insist(len(matches)==1,f"{tag} 有多条已通过回片或选择有误，用 use_attempt 选择一条")
                source=matches[0]
                row["selected"]=source["attempt"]
                if source.get("voice_plan_sha256"):
                    proof=source.get("listening") or {}
                    if (proof.get("plan_sha256")!=source["voice_plan_sha256"] or
                        proof.get("take_sha256")!=source.get("sha256") or proof.get("attempt")!=row["selected"]
                        or proof.get("ready_for_review") is not True or not proof.get("beats") or proof.get("holds")):
                        hold.append("缺本次原声听审通过记录，恢复对应回单")
            try:
                row["take_sha256"]=inspect_take(root,source)
                if source.get("performance") or source.get("screening") or (accepted and s.get("performance_note")):
                    import performance
                    performance.accepted(root,plan,source)
                if source.get("visual_input") or source.get("visual_review"):
                    visual.valid_take(root,plan,source)
                    row["usable_frames"]=(source.get("visual_review") or {}).get("use")
            except (OSError,ValueError,KeyError) as err:
                hold.append(str(err))
            row["result"]="resolve" if hold else "reuse"
        else:
            hold.extend(frozen)
            hold.extend(read_holds)
            seconds = money(s["seconds"])
            insist(seconds>0,f"{tag} 申请时长须大于零")
            row["seconds"]=str(seconds.normalize()) if seconds%1 else str(int(seconds))
            voice=dialogue.plan(s,plan.get("voice_notes"))
            if voice:
                row["dialogue"]=voice
                hold.extend(voice["timing"]["holds"])
            block=[]
            row["draft"]=draft(plan,s,warn,voice,block)
            actual,stamp,issues=dialogue.final_text(s,row["draft"],"\n".join(block),voice)
            if mode=="text" and visual.fresh(plan,s):
                hold.append("指定了角色材质或原生近景，改用 first_frame 从原图构图")
            note=visual.direction(plan,s)
            additions=[v for v in dict.fromkeys((visual.appearance(plan,s),visual.local_direction(plan,s))) if v and v not in actual]
            if additions:
                actual="画面要求，不念出。"+" ".join(additions)+"\n"+actual
                stamp=hashlib.sha256(actual.encode("utf8")).hexdigest()
            if mode=="first_frame" and (s.get("after") or note):
                import anchors
                actual=anchors.in_motion(actual)
                stamp=hashlib.sha256(actual.encode("utf8")).hexdigest()
            hold.extend(issues)
            row["prompt_issues"]=issues
            parent=s.get("after")
            if parent:
                insist(parent in states,f"{tag} 依赖 {parent}，请先列出上游镜头")
                if states[parent]["result"]!="reuse":
                    hold.append(f"先验收 {parent}，不可按预想末帧续拍")
                elif not s.get("handoff") or s.get("from_take_sha256")!=states[parent]["take_sha256"]:
                    hold.append("记录上游源哈希和已验收的实际交接帧、位置、眼神与道具")
            if mode=="first_frame":
                if not s.get("image"):
                    hold.append("待制作单幅场景首帧")
                else:
                    img=file(root/s["image"])
                    track=main_stream(probe(img, "-count_frames","-show_streams")["streams"],"video")
                    insist(img.suffix.lower() in {".png",".jpg",".jpeg",".webp",".bmp",".avif"} and
                           track and track["codec_name"] in {"mjpeg","png","webp","bmp","av1"} and
                           str(track.get("nb_read_frames"))=="1",f"{tag} 不是支持的单幅图片")
                    row["image_sha256"]=sha(img)
                    w,h=track["width"],track["height"]
                    row["image_size"]=f"{w}x{h}"
                    if abs((w/h)/float(ar)-1)>.01:
                        hold.append("首帧与目标比例差超过 1%，复核取景并按实际画幅处理")
                    if not (isinstance(s.get("checked"),str) and s["checked"].strip()) or s.get("approved_sha256")!=row["image_sha256"]:
                        hold.append("核看本图，填写 checked 并绑定本次 approved_sha256")
            else:
                insist(not s.get("image"),f"{tag} 文生视频模式仍带图，请核实用户意图")
            linked = parent and mode=="first_frame"
            if (linked or ((root/"project.json").is_file() and visual.needed(plan,s))) and (mode!="first_frame" or s.get("image")):
                try:
                    data=visual.checked_input(root,plan,s,new_order=True)
                    row["visual_input"]=fingerprint(data)
                    if data.get("opening"):
                        row["opening"]=data["opening"]
                except (OSError,ValueError,KeyError) as err:
                    hold.append("先核对画面依据。"+str(err))
            # Bind the opening to the actual request, including a custom final_prompt.
            notes=[]
            if "look" in s:
                local_look=visual.setting(plan,s)
                if visual.superseded(plan,s,actual):
                    hold.append("送拍稿仍含被本镜替换的整段场景说明，先统一取景")
                notes.append(local_look)
            if "look" in s or row.get("opening") or visual.fresh(plan,s):
                notes.append(record(s,"camera"))
            if row.get("opening"):
                notes.append(row["opening"])
            extra=[v for v in dict.fromkeys(notes) if v not in actual]
            if extra:
                actual="开场位置与机位，不念出。"+" ".join(extra)+"\n"+actual
                stamp=hashlib.sha256(actual.encode("utf8")).hexdigest()
            row.update(send_prompt=actual,prompt_sha256=stamp)
            if plan.get("provider",{}).get("max_prompt_bytes") is not None and len(actual.encode("utf8"))>int(plan["provider"]["max_prompt_bytes"]):
                hold.append("实际送拍正文超过已声明的接口字节上限")
            key = fingerprint([mode,plan.get("route"),plan.get("model"),plan.get("resolution"),
                               str(ar),row["seconds"],row["send_prompt"],row.get("image_sha256"),s.get("options",{})])
            row["fingerprint"]=key
            if not all(plan.get(k) for k in ("route","model","resolution")):
                hold.append("待核对当前入口、模型和分辨率")
            if key in seen:
                hold.append(f"与 {seen[key]} 的输入相同，先核实是否应复用")
            seen[key]=tag
            related=[v for v in active.values() if v.get("fingerprint")==key]
            if related:
                hold.append("相同指纹已有订单，复核原单，避免重复发送")
            if history and not (isinstance(s.get("change"),str) and s["change"].strip()):
                hold.append("已有候选，先核对并记录实质变化" if any(v["state"]=="shortlisted" for v in history)
                            else "有失败或淘汰记录，先查原因并记录实质变化")
            if any(not v.get("fingerprint") for v in history):
                hold.append("旧单缺指纹，先据原始参数恢复并核实，不得虚填")
            if price is not None:
                row["quote_usd"]=str(seconds*price)
            row["result"]="resolve" if hold or warn else "candidate"
        states[tag]=row
    candidates=[s for s in rows if s["result"]=="candidate"]
    extra=[a["attempt"] for a in active.values() if a["shot"] not in states]
    return {"title":record(plan,"title"),"local_only":True,"currency":"USD",
            "balance_in_file":balance,"freeze":frozen,"settled_known":str(known),
            "unsettled_or_unreported":unknown,"other_order_ids":extra,
            "candidate_estimate":None if price is None else str(sum((Decimal(c["quote_usd"]) for c in candidates),Decimal(0))),
            "shots":rows,"scope":"仅本地计划核对。未查询余额、未授权、未验画、未上传或下单。候选不等于可以计费。"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan")
    p.add_argument("--out",help="新目录，保存汇总和分镜草稿")
    args=p.parse_args()
    data=audit(args.plan)
    if args.out:
        dest=Path(args.out)
        dest.mkdir(exist_ok=False)
        for i,row in enumerate(data["shots"],1):
            if row.get("draft"):
                (dest/f"{i:03}-{row['id']}.txt").write_bytes(row["send_prompt"].encode("utf8"))
        report(data,dest/"review.json")
    else:
        report(data)
    return int(bool(data["freeze"] or any(s["hold"] or s["warnings"] for s in data["shots"])))


if __name__=="__main__":
    sys.exit(cli(main))
