"""Local proof board. Use only explicitly supplied references and verified captures."""
from pathlib import Path
from html import escape
import json,os,argparse,re,hashlib

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def evidence(root):
    root=root.resolve()
    q=root/'qa'
    m=read(root/'build.json')
    r=read(q/'checks.json')
    if not r.get('ok') or m['files']['index.html']!=r['version'] or hashlib.sha256((root/'site'/'index.html').read_bytes()).hexdigest()!=r['version']:
        raise ValueError('需与成品版本一致的完整走查 '+root.name)
    if hashlib.sha256((root/'演讲.html').read_bytes()).hexdigest()!=m['offline']:
        raise ValueError('主讲文件与生成记录不一致 '+root.name)
    samples=[]
    for tag in ('1440-dark','390-light'):
        audit=next(x for x in r['modes'] if x['tag']==tag)
        if [x.get('id') for x in audit['rows']]!=m['steps_by_id']:raise ValueError('步骤与截图记录不匹配')
        stages=[('home','全图')]+[(f"{i:03d}-"+item['id'],str(i)+'  '+item['title'].replace('\n','')) for i,item in enumerate(audit['rows'],1)]
        group=[]
        for name,title in stages:
            if not re.fullmatch('[a-zA-Z0-9_-]+',name):raise ValueError('异常样本名称')
            f=q/(tag+'--'+name+'.jpg')
            if not f.is_file():raise ValueError('缺少实屏 '+f.name)
            group.append((f,title))
        samples.append((tag,audit.get('visual',{}),group))
    return m,samples

def gallery(out,compare=None):
    dest=out.resolve()/'qa'
    cur=evidence(out)
    rows=[cur]+([evidence(compare)] if compare else [])
    signal=[]
    if compare:
        a=cur[0].get('design',{})
        b=rows[1][0].get('design',{})
        if a and b:
            if a.get('styleHash')==b.get('styleHash'):signal.append('本次与参考的项目样式文件一致。请核对是否要求沿用。')
            if all(a[k]['paper'].lower()==b[k]['paper'].lower() for k in ['dark','light']):signal.append('两套底色都与参考一致，检查是否有内容或品牌依据。')
            va=cur[1][0][1]
            vb=rows[1][1][0][1]
            if va and vb and va.get('font')==vb.get('font') and va.get('grid')==vb.get('grid') and va.get('controls')==vb.get('controls'):
                signal.append('实屏主标题字体、首页网格和主按钮轮廓相同，请检查构图与字形。')
    def thumb(f,label):
        try:p=Path(os.path.relpath(f,dest)).as_posix()
        except ValueError:p=f.as_uri()
        return '<figure><a target="_blank" rel="noopener" href="'+escape(p)+'"><img loading="lazy" src="'+escape(p)+'" alt=""></a><figcaption>'+escape(label)+'</figcaption></figure>'
    text=['''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>美术审看</title>
<style>body{margin:4vw;background:#f4f2ed;color:#21211e;font:16px/1.7 system-ui}h1{font-size:2rem}h2{border-top:1px solid;padding-top:1em}p{max-width:65em}.sets{display:grid;gap:2vw;grid-template-columns:repeat(auto-fit,minmax(min(100%,32rem),1fr))}.pages{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr))}.mobile{grid-template-columns:repeat(auto-fit,minmax(min(46%,120px),1fr))}img{width:100%;display:block}figure{margin:0}figcaption{font-size:13px;padding:6px 0 12px}small{color:#5a5449}strong{color:#9c341b}i{display:inline-block;height:16px;width:25px;border:1px solid #aaa;vertical-align:middle}</style>
<h1>美术审看</h1><p>逐行比较首页、普通页、关键变化和收尾。暂时遮住标题与大图，字体、材质、导航和动作还能体现本题吗？点击放大实屏，再回到成品看连续动作。相似信号只提示查验，评分由审查者决定。</p>''']
    text.extend('<p><strong>'+escape(x)+'</strong></p>' for x in signal)
    for k,title in enumerate(('桌面暗色','手机亮色')):
        text.append('<h2>'+title+'</h2><div class="sets">')
        for i,(m,views) in enumerate(rows):
            tag,v,imgs=views[k]
            palette=[v.get(x,'') for x in ['paper','ink','accent']]
            chips=' '.join('<i style="background:'+a+'"></i> '+a for a in palette if re.fullmatch('#[a-fA-F0-9]{6}',a))
            text.append('<section><h3>'+('参考' if i else '本场')+'　'+escape(m['title'].replace('\n',''))+'</h3><p>'+chips+' <small>'+escape(v.get('font',''))+'</small></p><div class="pages'+(' mobile' if k else '')+'">')
            text.extend(thumb(f,s) for f,s in imgs)
            text.append('</div></section>')
        text.append('</div>')
    (dest/'art.html').write_text(''.join(text),encoding='utf8')
    print('已生成 qa/art.html',*signal)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path);parser.add_argument('--compare',type=Path)
    args=parser.parse_args();gallery(args.out,args.compare)
