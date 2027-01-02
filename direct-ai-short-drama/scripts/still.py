"""Build a single approved reference job. Built-in tool is the default. CLI mode is opt-in."""
import os,sys,subprocess
from pathlib import Path
from project import load, save, safeid, local, media, sha, insist, fingerprint, file, lock, now
def opening_record(root,plan,shot,version,job):
    """Keep the recipe local. A matching recipe is not an aesthetic verdict."""
    import visual
    scene=[]
    for ref in plan.get("references",[]):
        if ref.get("purpose")=="scene":
            path=media(root,ref["image"])
            digest=sha(path)
            insist(ref.get("sha256",digest)==digest,"场景参考已变，请更新环境描述和分镜")
            scene.append(digest)
    return dict(schema=1,shot=shot["id"],version=version,task=fingerprint(job),
                context=fingerprint(visual.context(root,plan,shot)),scene_only=scene)


def _register(root,plan,shot,version,job):
    from visual import fresh
    if not fresh(plan,shot):
        return
    record=opening_record(root,plan,shot,version,job)
    sidecar=local(root,Path(job["destination"]).with_suffix(".opening.json"))
    if sidecar.exists():
        insist(load(sidecar)==record,"已有不同构图的首帧任务，请使用新分镜版本")
    else:
        save(sidecar,record)


def require_fresh(root,plan,shot,data):
    """Apply only at approval and new submission. Old takes remain reviewable."""
    import anchors,board,series,visual
    plan=series.visual_plan(root,plan)
    if not visual.fresh(plan,shot):
        return
    target=data["image"]
    if not shot.get("after"):
        record=local(root,Path(target["file"]).with_suffix(".opening.json"))
        insist(record.is_file(),"独立首帧请先用 board 和 image 从原图安排新构图，再核对生成图")
        proof=load(record)
        version=safeid(proof.get("version",""))
        job=board.opening(root,plan,shot,version)
        insist(target["file"]==job["destination"] and proof==opening_record(root,plan,shot,version,job),
               "角色原图、材质、构图或任务已变化，请更新分镜并重新生成首帧")
    def pixels(item):
        return anchors._pixels(media(root,item["file"]),item["sha256"])
    key=pixels(target)
    for item in data["refs"]:
        insist(key!=pixels(item),"角色和道具原图不能直接充当场景首帧")
    for ref in plan.get("references",[]):
        if ref.get("purpose")=="scene":
            old=visual.picture(root,ref["image"],"旧场景")
            insist(key!=pixels(old),"旧场景只提供环境描述，不能直接复用为新首帧")
    for other in plan.get("shots",[]):
        if other["id"]!=shot["id"] and other.get("approved_sha256") and other.get("image"):
            other_file=local(root,other["image"])
            if other_file.is_file():
                insist(key!=anchors._pixels(other_file,sha(other_file)),
                       "与其他镜头的起始画面相同，请从原图独立构图。连续表演可合拍一镜")


def task(root,version,k):
    info=load(media(root,f"boards/{safeid(version)}/tasks.json"))
    from board import task_digest, opening
    import visual, voice_context
    p=voice_context.resolved(root,load(root/"plan.json"))
    shot=next((x for x in info["work"] if x["id"]==k),None)
    insist(shot and shot.get("image_task"),"无需生成首帧，续拍请用 anchor 从原始依据重建")
    insist(shot["task_sha256"]==task_digest(p,k) and not any(o["shot"]==k and o["state"] in
           ("unknown","retrieved","shortlisted","accepted","pending") for o in p.get("orders",[])),"镜头或参考已改变，或已有在途和可用回片，先复查")
    job=shot["image_task"]
    current=visual.find(p,k)
    if visual.fresh(p,current) or p.get("portraits") or p.get("appearance_notes") or any("purpose" in r for r in p.get("references",[])):
        insist(job==opening(root,p,current,version),"原图、用途或生成说明已变化，先更新分镜")
    files=[]
    instructions=[]
    for i,ref in enumerate(job["refs"],1):
        src=media(root,ref["image"])
        insist(sha(src)==ref["sha256"],"角色参考已改变")
        files.append(str(src))
        instructions.append(visual.reference_note(i,ref) if "purpose" in ref else
                            f"参考图 {i}，{ref['role']}。按角色特征参考，不要复制版面。")
    prompt="\n".join(instructions+[job["prompt"]])
    args={"prompt":prompt,"transparent_background":False}
    if files:args["referenced_image_paths"]=files
    dest=local(root,job["destination"])
    insist(not dest.exists(),"已有输出，检查后复用")
    _register(root,p,current,version,job)
    return dict(input=args,destination=str(dest),ratio=p["ratio"],approval_needed_for_cli=fingerprint([prompt,[x["sha256"] for x in job["refs"]],p["ratio"],"gpt-image-2","high"]))
def api(root,version,k,tool,ack=None):
    item=task(root,version,k)
    args=item["input"]
    paths=args.get("referenced_image_paths",[])
    size={"16:9":"1536x864","9:16":"864x1536","1:1":"1024x1024"}.get(item["ratio"])
    insist(size,"本预设未覆盖该画幅，请按 imagegen 当前规格准备")
    cmd=[sys.executable,"-B",str(file(tool)),"edit" if paths else "generate",
          "--model","gpt-image-2","--quality","high","--size",size,"--output-format","png",
          "--prompt",args["prompt"],"--no-augment","--out",item["destination"]]
    for img in paths:cmd+=["--image",img]
    request=item["approval_needed_for_cli"]
    env={k:v for k,v in os.environ.items() if k not in ("WOKEY_API_KEY","OPENAI_API_KEY")}
    if ack is None:
        result=subprocess.run(cmd+["--dry-run"],capture_output=True,env=env)
        insist(result.returncode==0,"CLI 预检未通过，请检查当前 imagegen 规格")
        return dict(dry_run=True,model="gpt-image-2",references=len(paths),size=size,request=request,api_call=False)
    insist(ack==request and os.environ.get("OPENAI_API_KEY"),"缺已确认的请求指纹或安全配置")
    with lock(root):
        insist(task(root,version,k)==item,"输入变化，重核首帧")
        path=root/"private"/("image-"+request+".json")
        insist(not path.exists(),"相同图像请求已登记，先核对旧任务")
        from preflight import before_charge
        from probe_services import image_access
        before_charge(root,"api")
        image_access()
        entry=dict(shot=k,request=request,at=now(),phase="unknown")
        save(path,entry)
        env.update(OPENAI_API_KEY=os.environ["OPENAI_API_KEY"].strip(),OPENAI_MAX_RETRIES="0")
        result=subprocess.run(cmd,capture_output=True,env=env)
        dest=Path(item["destination"])
        insist(result.returncode==0 and dest.exists(),"生成返回异常或结果未到，先核原单，不自动重发")
        entry.update(phase="retrieved",sha256=sha(dest))
        save(path,entry,True)
        return entry
