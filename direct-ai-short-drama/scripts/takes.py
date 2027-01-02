"""One authorized direct Wokey video at a time. Never posts on poll, restart, quote or inspection."""
import http.client, os, json, uuid, re, time, shutil, hashlib
from decimal import Decimal
from project import safeid, now, sha, load, save, insist, state, media, file, text1, fingerprint, lock, local
from slate import audit, money
import visual, performance, transport
from local_media import streams, main_stream
from pathlib import Path
HOST="api.wokey.ai"
MODEL="grok-imagine-video-1.5"
MODE="image_to_video"
BASE="/v1/videos"
KEY_PATTERN=r"[A-Za-z0-9_-]{1,160}"

def call(path, data=None, content=False):
    public=path==BASE+"/models"
    insist(data is None or path==BASE,"错误提交目标")
    insist(path in (BASE,BASE+"/models",BASE+"?limit=20","/v1/dashboard/balance","/v1/key") or
           re.fullmatch(BASE+"/"+KEY_PATTERN+r"(?:/content)?",path),"错误查询目标")
    h={"Accept":"*/*","User-Agent":"short-drama/2"}
    if not public:
        token=os.environ.get("WOKEY_API_KEY","").strip()
        insist(token and token.isascii() and not re.search(r"\s",token),"缺本次授权的 WOKEY_API_KEY 安全绑定")
        h["Authorization"]="Bearer "+token
    body=None
    if data:
        body,h["Content-Type"],h["Idempotency-Key"]=data
    conn=http.client.HTTPSConnection(HOST,timeout=120 if content or data else 25)
    try:
        conn.request("POST" if data else "GET",path,body=body,headers=h)
        response=conn.getresponse()
        status=response.status
        limit=150*1024**2 if content else 4*1024**2
        raw=response.read(limit+1)
        insist(len(raw)<=limit,"返回过大，保留原单")
        if content and status==200:
            insist(response.getheader("Content-Type","").split(";")[0] in ("video/mp4","application/octet-stream")
                   and b"ftyp" in raw[:32],"视频内容异常")
            return raw
        try: obj=json.loads(raw)
        except ValueError:obj=None
        if status not in (200,201,202):
            err=obj.get("error") if isinstance(obj,dict) else None
            code=str(err.get("code") or err.get("type")) if isinstance(err,dict) else str((obj or {}).get("code","") if isinstance(obj,dict) else "")
            if status==402 or code.lower() in ("balance_insufficient","insufficient_balance","insufficient_funds","quota_insufficient"):
                raise ValueError("BALANCE_INSUFFICIENT")
            raise ValueError("HTTP_"+str(status))
        insist(obj is not None and not content,"返回数据格式不符")
        return obj
    except (OSError,http.client.HTTPException,UnicodeError) as e:
        raise ValueError("网络或传输异常 "+type(e).__name__) from None
    finally:conn.close()

def part(fields,data,request):
    ext,content=transport.mime(data)
    b=uuid.uuid4().hex
    arr=[]
    for k,v in fields.items():
        arr.append((f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n').encode())
    arr.extend([(f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="frame.{ext}"\r\nContent-Type: {content}\r\n\r\n').encode(),
        data,("\r\n--"+b+"--\r\n").encode()])
    return b"".join(arr),"multipart/form-data; boundary="+b,"drama2-"+request

def items(x):
    r=x.get("data",x.get("videos")) if isinstance(x,dict) else x
    insist(isinstance(r,list),"列表不可用")
    return r

def price(ratio,seconds,resolution,doc=None):
    if doc is None:doc=call(BASE+"/models")
    m=next((x for x in items(doc) if x["id"]==MODEL),{})
    insist(MODE in m.get("generation_modes",[]) and ratio in m.get("supported_aspect_ratios",[]) and
        resolution in m["supported_resolutions"] and BASE in m["endpoints"],"当前接口或规格不支持")
    matches=[x for x in m["pricing_skus"] if x["mode"]==MODE and x["resolution"]==resolution and
             x["min_duration_seconds"]<=seconds<=x["max_duration_seconds"]]
    insist(len(matches)==1,"时长或价格项需核查")
    m=matches[0]
    rate=money(m["price_usd_per_second"])
    insist(rate>0,"异常单价")
    return dict(model=MODEL,mode=MODE,ratio=ratio,resolution=resolution,seconds=seconds,unit=str(rate),
        usd=str(rate*seconds),max_seconds=m["max_duration_seconds"],min_seconds=m["min_duration_seconds"])

def prepare(root,k):
    p=load(root/"plan.json")
    check=audit(root/"plan.json",p)
    row=next((r for r in check["shots"] if r["id"]==k),{})
    insist(row.get("result")=="candidate" and not check["freeze"],"该镜未通过检查或已有订单。"+"，".join(row.get("hold",[])+row.get("warnings",[])))
    s=next(z for z in p["shots"] if z["id"]==k)
    insist(s["mode"]=="first_frame" and p["model"]==MODEL and p["route"]=="wokey-direct" and not s.get("options"),
           "此模块只处理直接授权的 Wokey Grok 1.5 单图视频，不代替 Studio 付款或忽略额外选项")
    if s.get("after"):
        insist(visual.input_id(root,p,s,new_order=True)==row.get("visual_input"),"续拍首帧依据已改变")
    if (root/"project.json").is_file():
        fixed=state(root).get("fixed_roles",{})
        cast={line["who"]:{} for line in s.get("lines",[]) if line["who"] in fixed}
        if cast:
            import series
            series.casting(root,cast)
    image=media(root,s["image"]).read_bytes()
    insist(image.startswith(transport.PNG) and len(image)<=25*1024**2,"首帧须为核过的 PNG")
    image,row["transport"]=transport.wire(root,media(root,s["image"]),image,row["image_sha256"],p["ratio"],p["resolution"])
    prompt=row["send_prompt"]
    text1(prompt)
    insist(all(line["say"] in prompt for line in s.get("lines",[])),"台词遗漏")
    seconds=money(row["seconds"])
    insist(seconds==int(seconds),"时长需整秒")
    f=dict(model=MODEL,mode=MODE,ratio=p["ratio"],video_resolution=p["resolution"],duration_seconds=str(int(seconds)),prompt=prompt)
    stamp=fingerprint([f,row["transport"]["sha256"]])
    return p,row,f,image,stamp

def quote(root,k):
    p,r,f,_,fp=prepare(root,k)
    return dict(request=fp,public_only=True,shot=k,fields=f,image_sha256=r["image_sha256"],transport=r["transport"],
        prompt_sha256=r["prompt_sha256"],dialogue_timing=(r.get("dialogue") or {}).get("timing"),
        quote=price(p["ratio"],int(f["duration_seconds"]),p["resolution"]))

def paths(root,attempt):
    name=safeid(attempt)
    return root/"private"/(name+".job.json"),root/"receipts"/(name+".json"),root/"takes"/(name+".mp4")

def receipts(root):
    return [load(f) for f in sorted((root/"private").glob("*.job.json"))]

def sync(root,j,select=False):
    private,receipt,_=paths(root,j["attempt"])
    j["updated"]=now()
    save(private,j,replace=True)
    pub={k:v for k,v in j.items() if k not in ("job","last_error","voice_plan")}
    if j.get("voice_plan"):pub["voice_plan_sha256"]=fingerprint(j["voice_plan"])
    save(receipt,pub,replace=True)
    p=load(root/"plan.json")
    orders=p.setdefault("orders",[])
    matches=[i for i,o in enumerate(orders) if o["attempt"]==j["attempt"]]
    if matches:
        insist(len(matches)==1 and orders[matches[0]].get("request")==j["request"],"原单冲突")
        orders[matches[0]]=pub
    else: orders.append(pub)
    if j["state"]=="shortlisted" and j.get("previous_screening"):
        shot=visual.find(p,j["shot"])
        if shot.get("use_attempt")==j["attempt"]:
            shot.pop("use_attempt")
    if select and j.get("performance"):
        performance_shot=visual.find(p,j["shot"])
        direction=j["performance"]["direction"]
        performance_shot.update(performance_note=direction,change=direction,use_attempt=j["attempt"])
    save(root/"plan.json",p,replace=True)
    return pub

def funds(cost):
    """Read-only. A key limit alone does not establish the wallet balance."""
    for endpoint,key in [("/v1/dashboard/balance","availableUsd"),("/v1/key","limit_remaining")]:
        try:
            data=call(endpoint)
        except ValueError as exc:
            if str(exc) in ("HTTP_404","HTTP_405") and key=="limit_remaining":
                return "limit_unreported"
            raise
        insist(isinstance(data,dict) and "error" not in data,"BALANCE_UNVERIFIED")
        if data.get(key) is None:
            insist(key=="limit_remaining","BALANCE_UNVERIFIED")
            return "limit_unreported"
        insist(money(data[key])>=cost,"BALANCE_INSUFFICIENT")
    return "verified"

def submit(root,k,attempt,ack,budget):
    with lock(root):
        from preflight import before_charge
        before_charge(root,"wokey")
        private,receipt,out=paths(root,attempt)
        p,r,f,image,fp=prepare(root,k)
        insist(not any(z.exists() for z in (private,receipt,out)) and fp==ack,"原单已存在或与核过的最终请求不符")
        hist=receipts(root)
        existing={a["attempt"]:a for a in p.get("orders",[])}
        insist(attempt not in existing,"回单号冲突")
        for a in hist:
            insist(a["attempt"] in existing and existing[a["attempt"]].get("request")==a["request"]
                   and existing[a["attempt"]]["state"]==a["state"],"恢复原单后再拍")
        insist(all(a.get("request")!=fp and a["state"] not in ("pending","unknown","retrieved")
               and a.get("usd") is not None for a in existing.values()),"重复订单、未审、未取回或未结算，先处理")
        billed=sum((money(a["usd"]) for a in existing.values()),Decimal(0))
        q=price(p["ratio"],int(f["duration_seconds"]),p["resolution"])
        cost=money(q["usd"])
        insist(cost+billed<=money(budget),"超过此次项目总上限")
        funds(cost)
        recent=items(call(BASE+"?limit=20"))
        insist(not any(a.get("idempotency_key")=="drama2-"+fp or a.get("prompt")==f["prompt"] for a in recent),
               "近期同输入或提示，先复核原单")
        insist(load(root/"plan.json")==p and prepare(root,k)[-1]==ack,"待发内容改变，请重查")
        j=dict(shot=k,attempt=attempt,state="unknown",request=fp,fingerprint=r["fingerprint"],quote=q,
               started=now(),image_sha256=r["image_sha256"],prompt_sha256=r["prompt_sha256"],
               voice_plan=r.get("dialogue"),transport=r["transport"])
        if r.get("visual_input"):j["visual_input"]=r["visual_input"]
        intent=performance.contract(root,p,visual.find(p,k))
        if intent:j["performance"]=intent
        save(private,j)
        sync(root,j)
        try:
            reply=call(BASE,part(f,image,fp))
            check_response(j,reply)
        except Exception as e:
            j["last_error"]=type(e).__name__
            sync(root,j)
            raise
        return sync(root,j)

def check_response(j,x):
    key=x.get("id") or ""
    insist(re.fullmatch(KEY_PATTERN,key) and (not j.get("job") or key==j["job"]),"订单号缺失或不匹配")
    j["job"]=key
    for k,expect in [("model",MODEL),("mode",MODE),("duration_seconds",j["quote"]["seconds"]),("ratio",j["quote"]["ratio"])]:
        insist(str(x.get(k,expect))==str(expect),"返回规格不符，核对原单")
    st=x.get("status","pending")
    insist(st in ("completed","failed","cancelled","canceled","pending","queued","in_progress","processing"),"无法辨识状态")
    if st in ("completed","failed","cancelled","canceled") and x.get("price_usd") is not None:
        j["usd"]=str(money(x["price_usd"]))
    j["state"]="failed" if st in ("failed","cancelled","canceled") else "pending"
    if j["state"]=="failed" and isinstance(x.get("error"),dict) and x["error"].get("charged") is False:
        j.update(usd="0",charged=False,reconciliation="服务明确未扣费，报价另存")
    return st

def poll(root,attempt):
    with lock(root):
        private,receipt,out=paths(root,attempt)
        j=load(private)
        if j["state"] not in ("pending","unknown"):return sync(root,j)
        if not j.get("job"):
            hits=[r for r in items(call(BASE+"?limit=20")) if r.get("idempotency_key")=="drama2-"+j["request"] and r.get("model")==MODEL]
            insist(len(hits)==1,"是否受理不明，查询历史订单。不得重发")
            check_response(j,hits[0])
            sync(root,j)
        path=BASE+"/"+j["job"]
        phase=check_response(j,call(path))
        result=sync(root,j)
        if phase!="completed":return result
        raw=call(path+"/content",content=True)
        h=hashlib.sha256(raw).hexdigest()
        if out.exists():insist(sha(out)==h,"原件与复取不符，隔离核查")
        else:
            with out.open("xb") as outp:outp.write(raw)
        tracks=streams(out)
        insist(main_stream(tracks,"video"),"缺视频，保留原单")
        j.update(file=out.relative_to(root).as_posix(),sha256=h,state="retrieved",has_audio=bool(main_stream(tracks,"audio")),
                 duplicate_of=[z["attempt"] for z in receipts(root) if z.get("sha256")==h and z["attempt"]!=attempt])
        return sync(root,j)

def review(root,attempt,verdict,reason,expected,listening=None,look=None,screen=None):
    with lock(root):
        private,_,out=paths(root,attempt)
        j=load(private)
        if j["state"]=="accepted" and verdict=="shortlisted" and j.get("performance"):
            p=load(root/"plan.json")
            insist(j["sha256"]==expected==sha(out),"请对照实际验收文件")
            key=performance.take_key(root,p,j)
            _,recheck=performance.read_decision(root,screen)
            marker=load(local(root,"reviews/.acting/"+fingerprint(key)+".json"))
            insist(recheck["target"]==key and recheck["verdict"]=="revise" and
                   marker==dict(version=screen,verdict="revise"),"请核对要求改演的本次试映")
            insist(not any(s.get("after")==j["shot"] and any(o["shot"]==s["id"] and
                       o["state"] in ("pending","unknown","retrieved","accepted","shortlisted")
                       for o in p["orders"]) for s in p["shots"]),"已有后续接戏，另建版本保留旧链路")
            j.update(state=verdict,candidate_note=text1(reason),previous_screening=j.pop("screening"),
                     recheck=screen)
            return sync(root,j)
        reserved=j["state"]=="shortlisted"
        insist((reserved or j["state"]=="retrieved") and
               (verdict in ("accepted","rejected","unrelated") or
                (verdict=="shortlisted" and not reserved and j.get("performance"))),
               "先取回且仅验一次。带表演提示的回片可先保留候选，再决定取舍")
        insist(not screen or verdict=="accepted","仅在正式选用时传 --screen")
        insist(j["sha256"]==expected==sha(out),"请对照实际验收文件")
        if verdict in ("accepted","shortlisted"):
            p=load(root/"plan.json")
            shot=visual.find(p,j["shot"])
            if j.get("performance") or screen or shot.get("performance_note"):
                insist(j.get("performance") or not shot.get("performance_note"),"不能把事后补写的演法当作送拍记录")
                key=performance.take_key(root,p,j)
                if verdict=="accepted":
                    insist(not any(o["shot"]==j["shot"] and o["attempt"]!=attempt and
                                   o["state"] in ("accepted","pending","unknown","retrieved")
                                   for o in p["orders"]),"本镜已选用或还有待处理回片")
                    j["screening"]=performance.confirm(root,screen,key)
            insist(j.get("has_audio") and not j.get("duplicate_of"),"无声或重复回片，不能当新原声素材")
            import dialogue_qa
            voice=dialogue_qa.contract(root,j)
            if voice:
                if reserved and not listening:
                    qa=j.get("listening") or {}
                    insist(qa.get("attempt")==attempt and qa.get("ready_for_review") is True
                           and qa.get("plan_sha256")==fingerprint(voice) and qa.get("beats"),
                           "候选的听审依据已变，重新听审")
                else:
                    qa=dialogue_qa.check(root,j,listening)
                insist(qa["take_sha256"]==expected and not qa["holds"],"听审未通过。"+"，".join(qa["holds"]))
                j["listening"]=qa
            if reserved and not look and (j.get("visual_review") or j.get("take_binding")):
                visual.valid_take(root,p,j)
            elif look:
                j["visual_review"]=visual.confirm(root,look,visual.take_data(root,p,j))
            elif j.get("visual_input") or visual.needed(p,shot):
                j["take_binding"]=fingerprint(visual.take_data(root,p,j))
                visual.check_drift(root,{"binding":j["take_binding"]})
        j.update(state=verdict,review=text1(reason))
        if verdict=="shortlisted":j["candidate_note"]=j["review"]
        return sync(root,j,select=verdict=="accepted")

def settle(root,attempt,amount,reason,cleared=False):
    with lock(root):
        j=load(paths(root,attempt)[0])
        insist(j["state"] not in ("pending","unknown"),"原单未结束")
        if j.get("usd") is None: j["usd"]=str(money(amount))
        else: insist(money(j["usd"])==money(amount),"不得更改实扣")
        if cleared:
            insist(j["state"]=="unrelated","仅限已查清的错片")
            j["reconciled"]=True
        j["reconciliation"]=text1(reason)
        return sync(root,j)
