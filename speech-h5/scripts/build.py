"""Build a portable speaking deck from the current talk only. Python 3.10+, stdlib."""
from pathlib import Path
from direction import configure
from urllib.parse import urlsplit
import argparse, base64, copy, hashlib, html, json, os, re, subprocess, sys, tempfile

HOME = Path(__file__).resolve().parent.parent
LIB = HOME/'assets'
EXT = {'webp':'image/webp','png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','avif':'image/avif','gif':'image/gif','mp4':'video/mp4','webm':'video/webm','html':'text/html'}
MOTIFS = ('ribbon','network','shards','pulse','orbit','burst','dust','quiet')
KINDS = ('quote','story','figure','compare','bars','show','close','sequence')
def require(test,msg):
    if not test: raise ValueError(msg)
def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def digest(b): return hashlib.sha256(b).hexdigest()
def encoded(obj): return json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
def plain(s): return re.sub(r'\s+','',str(s)).casefold()
def strings(x):
    if isinstance(x,str):yield x
    if isinstance(x,list):
        for y in x:yield from strings(y)
    if isinstance(x,dict):
        for y in x.values():yield from strings(y)
def allowed(x,keys,ctx):
    require(isinstance(x,dict),ctx+' 须为对象')
    bad=set(x)-set(keys.split())
    require(not bad,ctx+' 未知字段 '+','.join(sorted(bad)))
def valid_url(url):
    u=urlsplit(url);return u.scheme in ('https','http') and u.hostname and not (u.username or u.password)
def ident(s):return isinstance(s,str) and bool(re.fullmatch('[a-zA-Z][a-zA-Z0-9_-]{0,63}',s))
def clean(s):return isinstance(s,str) and bool(s.strip())
def write(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(b,str):b=b.encode('utf8')
    if p.exists() and digest(p.read_bytes())==digest(b):return
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:f.write(b)
    os.replace(f.name,p)

def compile_talk(d,lock):
    allowed(d,'title accent subtitle byline chapters assets sources cover language theme','演讲')
    require(clean(d.get('title')) and d.get('chapters'),'缺标题或章节')
    require(d.get('theme','dark') in ['dark','light'],'theme 只能是 dark 或 light')
    if d.get('accent'):require(d['accent'] in d['title'],'首页强调词不在标题中')
    for k,ref in d.get('sources',{}).items():
        allowed(ref,'name url',k)
        require(ident(k) and clean(ref['name']) and valid_url(ref['url']),'来源格式错误 '+k)
    got={'home'};nodes={};cases={};flow=[];chapters=[];uses={};marks={};warn=[];pages=0
    def register(item):
        k=item['id']
        require(ident(k) and k not in got,'标识重复或无效 '+str(k))
        got.add(k);nodes[k]=item
    def asset(a,owner,role):
        if isinstance(a,dict):
            allowed(a,'dark light',owner)
            require(a.get('dark') and a.get('light'),owner+' 双主题未配齐')
            for v in a.values():asset(v,owner,role)
        elif a:
            require(isinstance(a,str) and a in d.get('assets',{}),owner+' 找不到媒体 '+str(a))
            uses.setdefault(a,set()).add((owner,role))
    asset(d.get('cover'),'home','cover')
    fields='id kind title accent label lead text cue art background effect caption refs values items link target time frame tint position autoplay interactive'
    def page(p,ch,br,op=False):
        nonlocal pages
        register(p);pages+=1
        key=p['id'];allowed(p,fields+' views after',key)
        if not op:require('after' not in p,key+' after 只能用于章首')
        defaults={k:x for k,x in p.items() if k not in ['views','after']}
        first=len(flow);tabs=[];parent=None
        for j,v in enumerate(p.get('views',[{}])):
            if 'views' in p:
                register(v);allowed(v,fields+' mode',key)
            x={**defaults,**v};k=x['id'];mode=x.get('mode','tab')
            require(mode in ('tab','detail','popup','beat'),k+' 无效的展示类型')
            require(mode=='tab' or j>0,k+' 第一屏须为 tab')
            if mode=='tab':
                tabs.append(len(flow));parent=len(flow)
            x.update(kind=x.get('kind','quote' if op else 'story'),page=key,ch=ch['id'],branch=br['id'] if br else None,
                     first=first,owner=parent,mode=mode,idx=len(flow),opener=op)
            require(x['kind'] in KINDS and x.get('effect','dust') in MOTIFS,k+' 页面或特效名称无效')
            require(clean(x.get('title')),k+' 缺标题')
            for fld in ('accent','caption','text','title','label','lead','cue','link','target','tint'):
                if fld in x:require(isinstance(x[fld],str),k+' '+fld+' 须为文字')
            if x.get('accent'):require(x['accent'] in x['title'],k+' 强调词必须是标题原文')
            if 'interactive' in x:require(isinstance(x['interactive'],bool),k+' interactive 应为布尔值')
            if 'autoplay' in x:require(isinstance(x['autoplay'],bool),k+' autoplay 应为布尔值')
            if x.get('time') is not None:require(type(x['time']) in (int,float) and x['time']>0,k+' 时长须为正秒数')
            if x.get('position'):require(re.fullmatch(r'\d{1,3}% \d{1,3}%',x['position']),k+' 图片焦点必须是两个百分数')
            if x.get('tint'):require(x['tint'] in ['warm','cool','jade','rose'],k+' 色调错误')
            if x.get('link') or x.get('target'):require(clean(x.get('link')) and valid_url(x.get('target','')),k+' 外链须附文字和网址')
            if 'refs' in x:require(isinstance(x['refs'],list) and all(a in d.get('sources',{}) for a in x['refs']),k+' 未知来源')
            if 'values' in x:
                require(isinstance(x['values'],list) and 1<=len(x['values'])<=6,k+' 数值组应有 1 至 6 项')
                for a in x['values']:
                    allowed(a,'value unit label note amount',k)
                    require(clean(a['label']) and clean(a['value']),k+' 数值和口径请用文字')
                    if x['kind']=='bars':require(isinstance(a.get('amount'),(int,float)) and a['amount']>=0,k+' 柱图缺非负 amount')
            if x['kind'] in ('figure','compare','bars'): require(x.get('values'),k+' 数值页缺 values')
            if x['kind']=='compare':require(len(x['values'])==2,k+' 对照需要两组')
            if x.get('items') or x['kind']=='sequence':require(1<=len(x['items'])<=6 and all(clean(i) for i in x['items']),k+' 序列页需要 1 至 6 个短语')
            if x['kind']=='show':require(x.get('art') or x.get('background'),k+' 展示页缺实物')
            if x.get('frame'):require(x['frame'] in ['bleed','disc','window','full','open','source'],k+' 无效的画框')
            if x.get('frame')=='source':require(x.get('background') and x.get('art'),k+' 须有背景和可放大的原图')
            asset(x.get('art'),key,'original' if x.get('frame')=='source' else 'art');asset(x.get('background'),key,'background')
            flow.append(x);nodes[k]=x
        require(len(flow)>first,key+' 没有内容')
        for x in flow[first:]:
            x.update(last=len(flow)-1,tabs=tabs)
            if len(tabs)>1 and x['mode']=='tab':require(x.get('label'),x['id']+' 多标签缺 label')
    for c in d['chapters']:
        register(c);allowed(c,'id title opener branches group',c['id'])
        require(c.get('branches') and clean(c.get('title')),c['id']+' 空章节')
        ch=dict(id=c['id'],title=c['title'],group=c.get('group'),to=len(flow),branches=[])
        chapters.append(ch)
        op=c.get('opener');after=op.get('after') if op else None
        if op and not after:page(op,c,None,True)
        for b in c['branches']:
            register(b);allowed(b,'id title pages cases group',b['id'])
            require(clean(b.get('title')) and b.get('pages'),b['id']+' 空分支')
            for case in b.get('cases',[]):
                require(ident(case) and case not in cases,'案例跨支或标识无效 '+case)
                cases[case]=b['id']
            branch=dict(id=b['id'],title=b['title'],to=len(flow),group=b.get('group'),pages=[])
            ch['branches'].append(branch)
            for pg in b['pages']:
                branch['pages'].append(len(flow));page(pg,c,b)
            if after==b['id']:page(op,c,None,True)
        if after:require(any(x['id']==after for x in c['branches']),c['id']+' 章首页锚点不在本章')
    # Compare independently supplied author decisions. Never ship this file.
    allowed(lock,'expect ban path cases reveal gates must', '核对稿')
    for k,values in lock.get('expect',{}).items():
        for field,want in values.items():
            require(nodes.get(k,{}).get(field)==want,'原句或位置不符 '+k+'.'+field)
    if 'path' in lock:require(lock['path']==[x['id'] for x in flow],'演讲顺序与独立路径不符')
    if 'cases' in lock:require(lock['cases']==cases,'案例归属与授权表不符')
    visible=list(strings(d));full=plain(' '.join(visible))
    for s in lock.get('ban',[]):require(plain(s) not in full,'删项回流 '+str(s))
    for s in lock.get('must',[]):require(plain(s) in full,'遗漏指定内容 '+str(s))
    for rule in lock.get('reveal',[]):
        term=plain(rule['term']);at=rule['at']
        require(at in nodes and 'idx' in nodes[at],'未知揭晓步骤 '+at)
        prior=list(strings([d['title'],d.get('subtitle'),[c['title'] for c in chapters],[b['title'] for c in chapters for b in c['branches']]]))
        def words(x):return list(strings({k:x.get(k) for k in ('title','lead','caption','text','values','items','label','link')}))
        for x in flow[:nodes[at]['idx']]:
            prior.extend(words(x));prior.extend(flow[t].get('label','') for t in x['tabs'])
        # A number in a date is not the same answer. Do not join adjacent labels into a new numeral.
        match=(r'(?<![0-9.])' if term[:1].isdigit() else '')+re.escape(term)+(r'(?![0-9]|\.[0-9])' if term[-1:].isdigit() else '')
        hit=lambda seq:any(re.search(match,plain(word)) for word in seq)
        require(term and hit(words(nodes[at])) and not hit(prior),at+' 提前泄题或未揭晓 '+rule['term'])
    for gate in lock.get('gates',[]):
        k=gate['at']
        require(k in nodes and all(clean(gate.get(s)) for s in ('task','takeaway','wrong','evidence')),k+' 核对意见不完整')
        require(plain(gate['takeaway'])!=plain(gate['wrong']),k+' 正反落点重合')
        if gate.get('avoid'):require(plain(gate['avoid']) not in plain(' '.join(strings(nodes[k]))),k+' 出现禁止表述')
    if not lock:warn.append('未提供独立原稿核对表，未验证原句和案例归属')
    meta={k:d[k] for k in ('title','accent','byline','subtitle','theme','cover','sources','language') if k in d}
    meta.update(chapters=chapters,steps=flow)
    return meta,uses,dict(chapters=len(chapters),branches=sum(len(c['branches']) for c in chapters),pages=pages,
      steps=len(flow),cases=cases,steps_by_id=[x['id'] for x in flow],warnings=warn,
      counts={c['id']:sum(x['ch']==c['id'] for x in flow) for c in chapters})

def media(d,uses,base,out,report):
    site={};offline={};hashes={};processed={};seen=set()
    def put(key):
        if key in site:return
        require(key not in seen and ident(key),'素材循环或标识无效 '+key);seen.add(key)
        a=d['assets'][key]
        if isinstance(a,str):a={'file':a}
        allowed(a,'file small poster alt credit source repeat',key)
        if a.get('source'):require(valid_url(a['source']),key+' 来源 URL 无效')
        def read(rel):
            p=(base/rel).resolve()
            require(p.is_relative_to(base) and p.is_file(),key+' 素材须位于项目内且存在 '+rel)
            ext=p.suffix[1:].lower();require(ext in EXT,key+' 暂不支持这种媒体')
            b=p.read_bytes();require(b,key+' 空素材')
            if ext=='html':
                def inline(match):
                    v=match[1];put(v)
                    require(site[v]['type']=='image',key+' 场景仅可嵌入图像')
                    return offline[v]['url']
                src=re.sub(r'\[\[asset:([a-zA-Z0-9_-]+)\]\]',inline,b.decode('utf-8-sig'))
                csp="""<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:"><meta charset="utf-8">"""
                relay="""<script>addEventListener('keydown',e=>{if(e.metaKey||e.altKey||e.ctrlKey||e.repeat||e.isComposing||e.target?.matches?.('input,textarea,select,[contenteditable]'))return;if(['ArrowLeft','ArrowRight','PageUp','PageDown','Escape','Home','End'].includes(e.key)){e.preventDefault();parent.postMessage({pen:'forwarded',key:e.key},'*')}},true)</script>"""
                b=(csp+relay+src).encode('utf8')
            kind='scene' if ext=='html' else EXT[ext].split('/')[0]
            if any(role in ('cover','original') for _,role in uses.get(key,[])):
                require(kind=='image',key+' 封面与特写须使用图片')
            if any(role=='background' for _,role in uses.get(key,[])):
                require(kind in ('image','scene'),key+' 背景只接受图片或本地场景')
            h=digest(b);rel='media/'+h[:24]+'.'+ext;write(out/rel,b)
            return b,h,kind,rel,'data:'+EXT[ext]+';base64,'+base64.b64encode(b).decode()
        b,h,kind,url,embedded=read(a['file'])
        for page,role in uses.get(key,[]):
            if not a.get('repeat') and h in hashes and page!=hashes[h]:
                raise ValueError('跨页重复素材 '+key+' 位于 '+page+' 和 '+hashes[h]+'。确为必要回扣时用 repeat 记下理由。')
            hashes[h]=page
        for ref in ['alt','credit','repeat']:
            if ref in a:require(clean(a[ref]),key+' '+ref+' 须有具体文字')
        data={f:a[f] for f in ['alt','credit','source'] if a.get(f)}
        data.update(type=kind)
        if a.get('poster'):
            put(a['poster']);require(site[a['poster']]['type']=='image',key+' 封面须为图片');data['poster']=a['poster']
        site[key]=dict(data,url=url);offline[key]=dict(data,url=embedded)
        if a.get('small'):
            _,_,st,small,_=read(a['small']);require(st==kind=='image',key+' small 须为图片');site[key]['small']=small
        elif kind=='image' and len(b)>380000:report['warnings'].append(key+' 建议备窄屏图')
        processed[key]=dict(hash=h,bytes=len(b),type=kind)
    for key in uses:put(key)
    report['assets']=processed
    return site,offline

def build(args):
    path=args.talk.resolve();base=path.parent;d=load(path)
    lock=args.lock or path.with_suffix('.lock.json')
    if args.lock:require(lock.is_file(),'找不到核对稿')
    spec=load(lock) if lock.is_file() else {}
    deck,uses,report=compile_talk(d,spec)
    artcss=configure(path,d,deck,uses,report,getattr(args,'designed',False))
    out=(args.out or base/'成品').resolve()
    require(out!=base and not out.is_relative_to(HOME),'请在独立成品目录构建')
    if out.exists() and any(out.iterdir()):require((out/'build.json').is_file(),'请指定空目录或已有的本工具构建目录')
    site=out/'site'
    # Use a fresh web folder for each build so removed assets never enter a new archive.
    with tempfile.TemporaryDirectory(prefix='stage-') as tmp:
        work=Path(tmp)
        web,offline=media(d,uses,base,work,report)
        shell=(LIB/'index.html').read_text('utf8')
        for k,f in [('CSS','stage.css'),('FX','effects.js'),('PLAYER','player.js')]:
            fragment=(LIB/f).read_text('utf8')
            if artcss and k=='CSS':
                fragment='\n'.join(fragment.splitlines()[2:])+'\n'+(LIB/'studio.css').read_text('utf8')+'\n'+artcss
            if artcss and k=='FX' and not any(x.get('effect') in MOTIFS[:6] for x in deck['steps']):
                fragment='const stageFX=null'
            shell=shell.replace('@@'+k+'@@',fragment)
        shell=shell.replace('@@TITLE@@',html.escape(d['title'].replace('\n',' ')))
        def export(data,embedded):
            payload=copy.deepcopy(deck)
            if not embedded:
                for x in payload['steps']:x.pop('cue',None)
            return shell.replace('@@DATA@@',encoded(dict(payload,media=data,local=embedded)))
        code=export(web,False);single=export(offline,True)
        write(work/'index.html',code)
        if (out/'演讲.html').exists():
            previous=load(out/'build.json')
            require(not (out/'演讲.html').is_symlink() and previous.get('offline')==digest((out/'演讲.html').read_bytes()),'离线文件已手改，换空目录构建')
        if site.exists():
            require(site.is_dir() and not site.is_symlink(),'site 目录异常')
            old=load(out/'build.json').get('files',{})
            for item in site.rglob('*'):
                if item.is_file():
                    require(not item.is_symlink() and old.get(item.relative_to(site).as_posix())==digest(item.read_bytes()),'检测到手工修改，换空目录构建 '+item.name)
        files={f.relative_to(work).as_posix():digest(f.read_bytes()) for f in work.rglob('*') if f.is_file()}
        for f in files:write(site/f,(work/f).read_bytes())
        if (out/'build.json').is_file():
            for key,sha in load(out/'build.json').get('files',{}).items():
                if key not in files and re.fullmatch(r'media/[a-f0-9]{24}\.[a-z0-9]+',key):
                    old=site/key
                    if old.is_file() and old.resolve().is_relative_to(site) and digest(old.read_bytes())==sha:old.unlink()
        write(out/'演讲.html',single)
        report.update(title=d['title'],files=files,entry=len(code.encode()),single=len(single.encode()),offline=digest(single.encode()))
        write(out/'build.json',json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:report[k] for k in ['chapters','branches','pages','steps','entry','single','warnings']},ensure_ascii=False))
    if args.verify:
        subprocess.run(['node',str(HOME/'scripts/verify.cjs'),str(out)],check=True)
        if artcss:
            from review import gallery
            gallery(out,getattr(args,'compare',None))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--compare',type=Path,help='获准参考成品目录，做实屏对照，配合 --verify')
    cli.add_argument('--designed',action='store_true',help='新设计须有同名 .design.json 及本场样式')
    cli.add_argument('talk',type=Path);cli.add_argument('--out',type=Path)
    cli.add_argument('--lock',type=Path);cli.add_argument('--verify',action='store_true')
    try:build(cli.parse_args())
    except (ValueError,KeyError,TypeError,IndexError,OSError,subprocess.CalledProcessError) as e:
        print('构建未通过 →',str(e),file=sys.stderr);sys.exit(1)
