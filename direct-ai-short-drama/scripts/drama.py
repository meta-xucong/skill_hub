"""Local film CLI. Paid paths: submit, image --explicit-api-request, tts --synthesize and edit --tts-version with CNY cap. No automatic generation on restart."""
import argparse, sys, csv, shutil, subprocess, re, time
from pathlib import Path
from project import compiler_dir
from project import state, load, read, save, safeid, rev, text1, lock, local, media, sha, insist, file, HERE,HOME, fingerprint
from local_media import report, cli, main_stream,streams,ratio
import tts, series
import anchors,source,board,takes,cut,slate,still,preflight,dialogue_qa,voice_context,final_listen,visual,performance

def summarize(root):
    meta=state(root)
    plan=load(root/"plan.json")
    result=slate.audit(root/"plan.json") if plan["shots"] else None
    facts={}
    for gate,pattern in {"rehearsals":"reviews/*/rehearsal.json","performances":"reviews/*/performance.json","visual_reviews":"reviews/*/decision.json","final_listening":"reviews/*/mix.json","analysis":"*/evidence.json","boards":"*/tasks.json","reviews":"*/*.audit.json","edits":"*/technical.json","delivery":"*/sha256.json"}.items():
        facts[gate]=[p.relative_to(root).as_posix() for p in sorted((root if pattern.startswith("reviews/") else root/gate).glob(pattern))]
    receipts=takes.receipts(root)
    unsettled=("pending","unknown","retrieved")
    jobs=[j for j in receipts if j["state"] in unsettled]
    openjobs={j["attempt"]:j["state"] for j in jobs}
    resume={j["attempt"]:dialogue_qa.resume(root,j) for j in jobs}
    known={j["attempt"] for j in receipts}
    for row in plan.get("orders",[]):
        if row.get("state") in unsettled and row.get("attempt") and row["attempt"] not in known:
            openjobs[row["attempt"]]=row["state"]
            resume[row["attempt"]]=dict(action="verify-original", note="计划有原单但缺本地订单记录，先核对，不重发")
    reserved={o["attempt"]:o["shot"] for o in plan.get("orders",[]) if o["state"]=="shortlisted"}
    current=[dict(id=s["id"],status=s["result"],hold=s["hold"]+s["warnings"]) for s in result["shots"]] if result else []
    freezes=result["freeze"] if result else []
    if (root/"private/project.lock").exists():nextstep="核对项目锁及原单，不重复启动"
    elif freezes:nextstep="先处理回单或余额问题"
    elif openjobs:nextstep="按 resume 核对原单或续用本地回片。会话附件只用 audio-preview 验证的副本"
    elif any(c["id"] in reserved.values() and c["status"]!="reuse" for c in current):nextstep="有保留的候选。用 screen 对照并选用，或在预算内另试演法"
    elif not current:nextstep="复核参考并写 plan.json"
    elif not facts["boards"]:nextstep="编排分镜，核对 Studio 计划"
    elif any(not x["status"]=="reuse" for x in current):nextstep="核对首帧、试拍或采购记录"
    elif not facts["edits"]:nextstep="按原片入出点编写剪辑表"
    elif not facts["delivery"]:nextstep="核对当前剪辑、最终渲染、看听后打包"
    else:nextstep="已有交付，核对版本与用户最新要求"
    return dict(tts=tts.summary(root),title=meta["title"],voices=voice_context.summary(root,plan),preflight=preflight.summary(root),files=facts,shots=current,open_orders=openjobs,resume=resume,shortlisted=reserved,freeze=freezes,
                reported_usd=result and result["settled_known"],unpriced=result and result["unsettled_or_unreported"],local_hint=nextstep)

def reverse(root,version,src):
    folder=local(root,"analysis/"+safeid(version))
    ev=load(folder/"evidence.json")
    insist(ev["sha256"]==sha(media(root,ev["file"])),"原片不匹配")
    marks=load(folder/"cuts.json")
    pts=load(folder/"pts.json")
    with file(src).open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    insist(len(rows)==len(marks)-1,"导演表数目不符")
    lines=["# 参考片导演拆解","",f"实际文件 {ev['frames']} 帧，{ev['seconds']:.3f} 秒。对白据听校记录，剪辑意图为推断。",""]
    for i,r in enumerate(rows):
        x=int(r["入帧"]); y=int(r.get("出帧不含") or r["出帧 不含"])
        insist([x,y]==marks[i:i+2],"镜头区间或顺序不符")
        legacy="画面事实" not in r
        keys=[("观察","画面"),("声音","声音"),("推断与改编","剪辑判断")] if legacy else [
            (k,k) for k in ("画面事实","机位运镜","动作前后","台词及声源","音乐拟音","剪辑动机","情绪转折","改编功能","证据范围")]
        lines+=[f"## {r.get('镜号') or r.get('镜头')} {r.get('名称','')}　{pts[x]:.3f}–{pts[y]:.3f} 秒",""]
        for label,k in keys:
            lines.append(f"- **{label}**　{text1(r[k])}")
        lines.append("")
    dest=save(folder/"reverse.md","\n".join(lines))
    return dict(checked_intervals=len(rows),file=str(dest),limit="核对区间与字段，内容须按原片看听")
def approve(root,k,path,digest,note,provider,frame,look=None):
    with lock(root):
        p=load(root/"plan.json")
        s=next((z for z in p["shots"] if z["id"]==k),None)
        insist(s and s["mode"]=="first_frame","找不到图生视频镜头")
        f=media(root,path)
        insist(sha(f)==digest,"核看的图片已改变")
        from local_media import probe
        v=main_stream(probe(f,"-count_frames","-show_streams")["streams"],"video")
        insist(v and str(v.get("nb_read_frames"))=="1" and f.suffix.lower()==".png" and v["codec_name"]=="png","需单幅 PNG")
        insist(abs(v["width"]/v["height"]/float(ratio(p["ratio"]))-1)<=.01,"首帧画幅不符")
        if look or visual.needed(series.visual_plan(root,p),s):
            join=None
            if anchors.active(s):
                recipe=anchors.manifest(root,path)
                insist(recipe.is_file(),"续拍先执行 anchor，动作帧不直接送拍")
                join=load(recipe)["pose"]
            data=visual.candidate(root,p,s,path,frame,join)
            anchors.require(s,data)
            still.require_fresh(root,p,s,data)
            if look:
                s["visual_review"]=visual.confirm(root,look,data)
                s.pop("input_record",None)
            else:
                record=dict(binding=fingerprint(data), frame=frame, join=join)
                visual.check_drift(root,record)
                s["input_record"]=record
                s.pop("visual_review",None)
        if s.get("after"):
            insist(frame is not None,"请指定上游视频实际帧号")
            parent=next((z for z in slate.audit(root/"plan.json")["shots"] if z["id"]==s["after"]),{})
            insist(parent.get("result")=="reuse","先验收上游")
            insist(parent["take_sha256"]==data["parent_sha256"],"上游帧与本图不符")
            s.update(handoff=f"f{frame} "+text1(note),from_take_sha256=parent["take_sha256"])
        s.update(image=f.relative_to(root).as_posix(),approved_sha256=digest,checked=text1(note),image_provenance=text1(provider))
        save(root/"plan.json",p,True)
        return {"shot":k,"image_sha256":digest,"evidence":s["image_provenance"]}

def studio(root,version,old_sha,script=False):
    folder=local(root,"boards/"+safeid(version))
    path=folder/("SCRIPT.md" if script else "SCENE_PLAN.md")
    tasks=load(folder/"tasks.json")
    if "author_sha256" in tasks:
        insist(tasks["author_sha256"]==board.authorship(voice_context.resolved(root,load(root/"plan.json"))),"当前导演稿已经修改，重新生成板上剧本和分镜")
    insist(not tasks.get("dialogue_holds"),"请先处理对白预演待审项再准备 Studio 文档")
    insist(sha(path)==tasks.get("script_sha256" if script else "board_sha256"),"计划已修改，核对后生成新修订")
    insist(not old_sha or re.fullmatch(r"[0-9a-f]{64}",old_sha),"修订需原文 SHA256")
    ref="project:scenes/"+path.name
    ops=[dict(action="write-source",reference=ref,text=read(path),expectedSha256=old_sha),
         dict(action="publish",reference=ref,publication={})]
    for op in ops:
        save(folder/(("script-" if script else "")+op["action"]+".json"),dict(requestId="drama-"+fingerprint([state(root)["localId"],sha(path),version,op])[:32],operation=op))
    return dict(staged=True,published=False,next="使用当前 Studio 制作和运行授权，按序传 workspace。每次等待完成，读回镜号。")
def main():
    par=argparse.ArgumentParser(description=__doc__)
    par.add_argument("root",type=Path)
    sub=par.add_subparsers(dest="cmd",required=True)
    def action(name,fields=""):
        c=sub.add_parser(name)
        for k in fields.split():c.add_argument(k)
        return c
    q=action("init","title");q.add_argument("--ratio",default="16:9")
    q.add_argument("--full",action="store_true",help="完整制作，启用付费前的环境与制作绑定检查")
    origin=q.add_mutually_exclusive_group()
    origin.add_argument("--voices-from",type=Path,help="沿用声线。可信档案可含定声音源，旧工程只取文字")
    origin.add_argument("--series-from",type=Path,help="可信本地角色档案，含定声音源、外观和原图视图")
    preflight.options(action("preflight"))
    action("host-target")
    action("status")
    action("import","source key")
    q=action("analyse","video version");q.add_argument("--threshold",type=float,default=.18);q.add_argument("--asr",action="store_true");q.add_argument("--model",type=Path);q.add_argument("--cuts",type=Path)
    q=action("asr","wav output");q.add_argument("--model",type=Path)
    action("reverse","version csv")
    q=action("readthrough");q.add_argument("--confirm");q.add_argument("--note")
    action("board","version")
    q=action("image","version shot");q.add_argument("--cli-dry",action="store_true");q.add_argument("--explicit-api-request")
    q.add_argument("--image-tool",type=Path,default=preflight.services.IMAGE_TOOL)
    q=action("studio","version");q.add_argument("--old-sha");q.add_argument("--script",action="store_true")
    action("compare","snapshot").add_argument("--plan",type=Path)
    action("frame","video index dest").add_argument("--fit",help="例如 720x1280。等比放大或缩小后居中裁切到项目画幅")
    anchors.options(action)
    visual.options(action)
    performance.options(action)
    q=action("approve","shot image sha note provider")
    q.add_argument("--frame",type=int)
    q.add_argument("--visual")
    action("compile","shot version").add_argument("--compiler",type=Path,default=compiler_dir())
    action("quote","shot")
    q=action("submit","shot attempt");q.add_argument("--verified-request",required=True);q.add_argument("--authorized-total-usd",required=True)
    action("poll","attempt").add_argument("--wait",type=int,default=0)
    q=action("compare-takes","version")
    q.add_argument("--part",action="append",nargs="+",required=True,metavar="FILE_OR_SECONDS",
                   help="项目内媒体文件，后跟任意对起止秒数。重复 --part 比较不同演法或剪辑")
    import voice_reel
    voice_reel.options(action("voice-reel","version"))
    action("audition","attempt version")
    q=action("audio-preview","version source")
    q.add_argument("--sha256",help="核对听审命令返回的 preview_input.sha256")
    action("check-voice","attempt sheet")
    q=action("review","attempt verdict sha note")
    q.add_argument("--listening",type=Path)
    q.add_argument("--visual")
    q.add_argument("--screen")
    action("settle","attempt amount note").add_argument("--cleared",action="store_true")
    q=action("edit","version edl")
    q.add_argument("--tts-version",help="原剪辑完成后按本集 tts.json 另出配音版")
    q.add_argument("--max-cny",help="已授权的本次 TTS 新增标价上限，不填只预排")
    tts.options(action("tts","version"))
    q=action("use-master","version video sha label")
    q.add_argument("--listen",required=True,help="用确认过的完整母带另存单声轨版，留出本次终混复听文件")
    q=action("verify","version video")
    q.add_argument("--before",type=Path)
    q.add_argument("--listen",help="在技术检查通过后从实际成片提取本地终混听审版")
    action("listen-final","version video review")
    q=action("deliver","version label video note")
    q.add_argument("--screen")
    q.add_argument("--visual")
    q.add_argument("--listened",help="指定实际听过的终混版本，在说明中写听审结论")
    args=par.parse_args()
    root=args.root.resolve()
    cmd=args.cmd
    if cmd=="preflight":
        r=preflight.run(root,args,sys.stdin if args.host_stdin else None)
        report(r)
        return 2 if r["blocked"] else 0
    if cmd=="init":
        from project import init
        preflight.storage(root,0.001)
        origin=args.series_from or args.voices_from
        prepared=series.prepare(origin,images=bool(args.series_from)) if origin else None
        r=init(root,args.title,args.ratio)
        if prepared:
            r.update(series.attach(root,prepared))
        if args.full:
            save(root/"project.json",dict(state(root),full=True),True)
            r["next"]="完整制作已启用。先按 references/preflight.md 运行宿主检测与 preflight --record"
            r["localId"]=state(root)["localId"]
    elif cmd=="compare":r=board.inspect_board(args.snapshot,args.plan)
    else:
        state(root)
        if cmd=="status":r=summarize(root)
        elif cmd=="host-target":
            from probe_services import binding
            r=dict(localId=state(root)["localId"],projectId=binding(root))
        elif cmd=="import":
            f=source.acquire(root,args.source,args.key)
            r={"path":f.relative_to(root).as_posix(),"sha256":sha(f)}
        elif cmd=="analyse":r=source.analyse(root,media(root,args.video),args.version,args.threshold,args.asr,args.model,args.cuts)
        elif cmd=="asr":r=source.transcript(media(root,args.wav),local(root,args.output),args.model)
        elif cmd=="reverse":r=reverse(root,args.version,args.csv)
        elif cmd=="readthrough":
            import readthrough
            r=readthrough.read(root,args.confirm,args.note)
        elif cmd=="board":r=board.build(root,args.version)
        elif cmd=="image":
            insist(not (args.cli_dry and args.explicit_api_request),"预检和实拍互斥")
            if args.cli_dry or args.explicit_api_request:
                r=still.api(root,args.version,safeid(args.shot),args.image_tool,args.explicit_api_request)
            else:r=still.task(root,args.version,safeid(args.shot))
        elif cmd=="studio":r=studio(root,args.version,args.old_sha,args.script)
        elif cmd=="frame":r=source.take_frame(media(root,args.video),int(args.index),local(root,args.dest),
                                                args.fit,load(root/"plan.json")["ratio"] if args.fit else None)
        elif cmd=="rehearse":r=performance.rehearse(root,args.version,safeid(args.shot),args.play,args.from_screen)
        elif cmd=="use-play":r=performance.use_play(root,args.version,int(args.index))
        elif cmd=="screen":r=performance.screen(root,args.version,args.part,args.take,args.edit,args.video)
        elif cmd=="screen-mark":r=performance.mark(root,args.version,args.verdict,args.note,args.take)
        elif cmd=="anchor":
            r=anchors.prepare(root,args.shot,int(args.frame),args.output,layout=args.layout,
                              guide=args.pose_guide,join=args.join,window=args.window,marks=args.mark)
        elif cmd=="visual":r=visual.make(root,args)
        elif cmd=="visual-rebuild":r=visual.rebuild(root,args.version,args.output)
        elif cmd=="visual-mark":r=visual.mark(root,args.version,args.verdict,args.note,args.use)
        elif cmd=="approve":r=approve(root,safeid(args.shot),args.image,args.sha,args.note,args.provider,args.frame,args.visual)
        elif cmd=="compile":r=board.compiler(root,safeid(args.shot),rev(root,"reviews",args.version),args.compiler)
        elif cmd=="quote":r=takes.quote(root,safeid(args.shot))
        elif cmd=="submit":r=takes.submit(root,safeid(args.shot),safeid(args.attempt),args.verified_request,args.authorized_total_usd)
        elif cmd=="poll":
            until=time.monotonic()+max(0,args.wait)
            while True:
                r=takes.poll(root,args.attempt)
                if r["state"]!="pending" or time.monotonic()>=until:break
                time.sleep(6)
        elif cmd=="compare-takes":
            from compare_takes import make
            r=make(root,args.version,args.part)
        elif cmd=="voice-reel":r=voice_reel.make(root,args)
        elif cmd=="audition":r=dialogue_qa.audition(root,safeid(args.attempt),args.version)
        elif cmd=="audio-preview":
            import review_audio
            r=review_audio.prepare(root,args.version,args.source,args.sha256)
        elif cmd=="check-voice":
            j=load(takes.paths(root,args.attempt)[0])
            r=dialogue_qa.check(root,j,file(args.sheet))
            report(r)
            return 0 if r["ready_for_review"] else 1
        elif cmd=="review":r=takes.review(root,args.attempt,args.verdict,args.note,args.sha,args.listening,args.visual,args.screen)
        elif cmd=="settle":r=takes.settle(root,args.attempt,args.amount,args.note,args.cleared)
        elif cmd=="tts":
            r=tts.make(root,args)
            if r.get("technical","pass")!="pass":
                report(r)
                return 1
        elif cmd=="edit":
            insist(not args.max_cny or args.tts_version,"请指定单独的配音版本")
            r=cut.build(root,args.version,file(args.edl))
            if r["technical"]=="pass" and args.tts_version:
                insist(not load(file(args.edl)).get("fx"), "含动效请先渲染成片，然后对成片运行 tts")
                opts=argparse.Namespace(edit=args.version,version=args.tts_version,config="tts.json",
                       first=False,video=None,synthesize=bool(args.max_cny),cached_only=False,max_cny=args.max_cny)
                r["tts"]=tts.make(root,opts)
                if r["tts"].get("technical","pass")!="pass":
                    report(r)
                    return 1
            elif r["technical"]=="pass" and load(local(root,"edits/"+safeid(args.version)+"/timeline.json")).get("dialogue"):
                r["next_voice"]="授权范围内另出一版独立配音。按 references/tts.md 核对底轨、音色和标价后运行 tts。原声限定时跳过。"
        elif cmd in ("verify","use-master"):
            if cmd=="use-master":
                r=cut.use_master(root,args.version,args.video,args.sha,args.label,args.listen)
            else:
                r=cut.verify(root,args.version,args.video,args.before,args.listen)
            if r["technical"]!="pass":
                report(r)
                return 1
        elif cmd=="listen-final":r=final_listen.make(root,args.version,args.video,args.review)
        elif cmd=="deliver":r=cut.deliver(root,args.version,args.label,args.video,args.note,args.listened,args.visual,args.screen)
    report(r)
if __name__=="__main__": sys.exit(cli(main))
