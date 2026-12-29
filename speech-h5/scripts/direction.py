"""Edition-specific art direction. Only render inputs reach the public player."""
from pathlib import Path
import hashlib,json,re

def check(cond,reason):
    if not cond: raise ValueError(reason)

def inside(base,rel):
    check(isinstance(rel,str) and rel.strip() and not Path(rel).is_absolute(),'美术文件使用项目内相对路径')
    p=(base/rel).resolve()
    check(p.is_relative_to(base) and p.is_file(),'找不到项目内美术文件 '+rel)
    return p

def object_keys(x,req,opt=''):
    check(isinstance(x,dict),'美术配置应为对象')
    a=set(req.split())-set(x);b=set(x)-set((req+' '+opt).split())
    check(not a and not b,'美术配置字段错误，缺少 '+','.join(sorted(a))+'，未知 '+','.join(sorted(b)))

def signature(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()

def configure(talk,d,deck,uses,report,required=False):
    plan=talk.with_suffix('.design.json')
    if not plan.is_file():
        check(not required,'本次为独立设计，请先准备 '+plan.name)
        return ''
    base=talk.parent
    art=json.loads(inside(base,plan.name).read_text('utf-8-sig'))
    object_keys(art,'name dark light home style','backdrop variants lettering')
    check(isinstance(art['name'],str) and art['name'].strip(),'填写本场美术方向')
    check(art['home'] in ('index','poster','branches','custom'),'未知首页构图')
    check(art.get('lettering','plain') in ('plain','line','glyph'),'标题拆分方式错误')
    style=inside(base,art['style'])
    check(style.suffix.lower()=='.css','本场样式请用 .css')
    raw=style.read_text('utf-8-sig')
    check(raw.strip() and '{' in raw and '}' in raw,'缺本场样式')
    check(not re.search(r'</?style|</?script|@import\b|@charset|@@(?:PLAYER|DATA|FX|CSS|TITLE)@@',raw,re.I),'美术样式不能加载其他脚本或样式表')
    # Keep the two exports portable. Allow only embedded, project-authored fonts and textures.
    for url in re.finditer(r'url\s*\(\s*([^\s]*)',raw,re.I):
        check(re.match(r"""['"]?(?:data:(?:image/|font/)|#)""",url.group(1),re.I),'图片和字体嵌入本地或通过 assets，禁止远程和相对 CSS 请求')
    tokens=''
    for mode in ('dark','light'):
        p=art[mode]
        object_keys(p,'paper ink accent secondary','muted surface')
        check(all(isinstance(x,str) and re.fullmatch('#[0-9a-fA-F]{6}',x) for x in p.values()),'请用六位十六进制色值')
        check(p['paper'].lower()!=p['ink'].lower(),'底色与正文重合')
        tokens+='html[data-theme='+mode+']{'+''.join('--'+k+':'+v+';' for k,v in p.items())+'}\n'
    check(art['dark']['paper'].lower()!=art['light']['paper'].lower(),'请独立设计两种光照下的底色')
    ids={'home'}|{s['id'] for s in deck['steps']}
    variants=art.get('variants',{})
    check(isinstance(variants,dict) and all(k in ids and isinstance(v,str) and re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]{0,63}',v) for k,v in variants.items()),'检查美术版式名及对应步骤')
    back=art.get('backdrop')
    if back:
        if isinstance(back,dict):object_keys(back,'dark light')
        for key in back.values() if isinstance(back,dict) else [back]:
            check(isinstance(key,str) and key in d.get('assets',{}),'找不到本场首页场景')
            uses.setdefault(key,set()).add(('home','background'))
    # The brief, discarded explorations and source paths stay out of the site.
    deck['design']=dict(home=art['home'],variants=variants,lettering=art.get('lettering','plain'),backdrop=back)
    for s in deck['steps']:s.setdefault('effect','quiet')
    report['design']=dict(name=art['name'],home=art['home'],dark=art['dark'],light=art['light'],
                          styleHash=signature(raw),variants=variants,lettering=deck['design']['lettering'])
    return tokens+raw
