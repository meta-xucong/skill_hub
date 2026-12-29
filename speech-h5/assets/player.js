(()=>{
const data=JSON.parse(document.getElementById('talk').textContent)
document.getElementById('talk').remove()
const {steps,chapters,media,sources={}}=data
const design=data.design
if(design){document.documentElement.dataset.layout=design.home;document.documentElement.dataset.lettering=design.lettering}
document.documentElement.lang=data.language||'zh-CN'
const $=(selector,r=document)=>r.querySelector(selector),all=(s,r=document)=>[...r.querySelectorAll(s)]
const root=$('#root'),stage=$('#screen'),tools=$('#tools'),rail=$('#rail'),dialog=$('#layer')
const compact=matchMedia('(max-width: 800px)'),reduced=matchMedia('(prefers-reduced-motion: reduce)')
const pad=n=>String(n).padStart(2,'0')
const en=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const lines=s=>en(s).replaceAll('\n','<br>')
const heading=(s,accent)=>{
 if(design&&design.lettering!=='plain'){
   let pos=0,num=0,hi=accent?s.indexOf(accent):-1
   const seg=typeof Intl.Segmenter==='function'?new Intl.Segmenter(data.language||'zh-CN',{granularity:'grapheme'}):null
   return s.split('\n').map((v,i)=>{
     let body=''
     for(let z of seg?Array.from(seg.segment(v),p=>p.segment):Array.from(v)){
       const hot=hi>=0&&pos>=hi&&pos<hi+accent.length
       const c=design.lettering==='glyph'?'glyph':'fragment'
       const content=en(z===' '?'\u00a0':z)
       body+='<span data-char="'+en(z)+'" class="'+c+(hot?' highlight':'')+(/^[，。！？、；：,.!?《》“”]$/.test(z)?' mark':'')+'" style="--i:'+(num++)+'">'+content+'</span>'
       pos+=z.length
     }
     pos++
     return '<span class="type-line" style="--line:'+i+'">'+body+'</span>'
   }).join('<br>')
 }
 let i=accent?s.indexOf(accent):-1;return i<0?lines(s):lines(s.slice(0,i))+'<em>'+lines(accent)+'</em>'+lines(s.slice(i+accent.length))}
const clamp=(v,a,b)=>Math.max(a,Math.min(v,b))
const paths={
 right:'M4 12H20M13 5L20 12L13 19',left:'M20 12H4M11 5L4 12L11 19',
 map:'M4 5H8V9H4ZM16 3H20V7H16ZM16 17H20V21H16ZM8 7H12V5H16M12 7V19H16',
 list:'M4 6H20M4 12H20M4 18H20',replay:'M3 11a9 9 0 1 1 2 7M3 5v6h6',
 full:'M4 9V4H9M15 4H20V9M4 15V20H9M15 20H20V15',
 coach:'M3 4H21V16H3ZM7 20H17M12 16V20M7 8H16M7 12H13',
 note:'M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20',
 close:'M5 5L19 19M19 5L5 19',pause:'M8 4V20M16 4V20',play:'M6 4L20 12L6 20Z',
 ext:'M10 5H5V19H19V14M19 5L10 14M13 5H19V11',
 zoom:'M3 10A7 7 0 1 1 17 10A7 7 0 1 1 3 10M15 15L21 21M6 10H14M10 6V14',
 logo:'M12 2L22 12L12 22L2 12ZM12 7V17M7 12H17'}
const ic=k=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+paths[k]+'"/></svg>'
const btn=(act,txt,title,cls='',extra='')=>'<button type="button" data-do="'+act+'" class="'+cls+'" aria-label="'+en(title)+'" title="'+en(title)+'" '+extra+'>'+txt+'</button>'
const link=(txt,url)=>'<a href="'+en(url)+'" target="_blank" rel="noopener noreferrer">'+en(txt)+ic('ext')+'</a>'
const branchList=chapters.flatMap(c=>c.branches)
let at=-1,zoom=1,paused=reduced.matches,theme=data.theme||'dark',coach,clean=[],coachTimer=0,t0=0,elapsed=0,last=0
let dismiss,baseFocus=null,help='',savedScroll=0,rate=1,gridObserver
const indexOfHash=()=>steps.findIndex(s=>s.id===location.hash.slice(1))
const pick=k=>k&&media[typeof k==='string'?k:k[theme]]
const src=a=>a&&(compact.matches&&a.small?a.small:a.url)
const goButton=(i,t,title,c='',more='')=>btn('go',t,title,c,'data-to="'+i+'" '+more)
const label=i=>steps[i]?.label||steps[i]?.title||'全图'
const msg=t=>{let n=$('#notice');n.textContent=t;n.classList.add('on');clearTimeout(dismiss);dismiss=setTimeout(()=>n.classList.remove('on'),2600)}
function top(x,ch,br){
 const left=at<0?'<div class="signature">'+ic('logo')+en(data.byline||data.title.split('\n')[0])+'</div>':
 btn('menu',ic('list')+'<b>'+pad(chapters.indexOf(ch)+1)+'</b><span>'+en(ch.title)+'</span>','目录','chapterBtn')+(br?'<strong class="crumb">'+en(br.title)+'</strong>':'')
 tools.innerHTML='<div class="left">'+left+'</div><div class="right">'+btn('theme','<i></i><span>'+(theme==='dark'?'暗色':'亮色')+'</span>','切换明暗主题','switch','role="switch" aria-checked="'+(theme==='dark')+'"')+btn('coach',ic('coach')+'<span>讲者台</span>','打开讲者台','host')+btn('pause',ic(paused?'play':'pause'),paused?'开启动效':'暂停动效')+btn('replay',ic('replay'),'重播当前画面','repeat')+btn('full',ic('full'),'全屏')+'</div>'
}
function controls(x,ch,br){
 if(!x){rail.innerHTML='<div class="dock"><div class="scale">'+btn('out','−','缩小')+'<output>'+Math.round(zoom*100)+'%</output>'+btn('in','+','放大')+'</div>'+btn('menu',ic('list')+'目录','目录')+btn('forward',ic('play')+'开始讲解','开始讲解','next')+'</div><span class="homeCount">'+chapters.length+' 章　·　'+branchList.length+' 支</span>';return}
 const tabs=x.tabs.length>1?x.tabs:br&&br.pages.length>1?br.pages:!br?[]:ch.branches.map(b=>b.to)
 const local=x.tabs.length>1,byPage=!local&&br&&br.pages.length>1
 const items=tabs.length<2?'':tabs.map(i=>{
   let v=steps[i],name=local?label(i):byPage?v.label||v.title:ch.branches.find(b=>b.to===i).title
   let active=local?x.owner===i:byPage?x.page===v.page:x.branch===v.branch
   return goButton(i,en(name),name,active?'tab active':'tab',active?'aria-current="step"':'')
 }).join('')
 const next=at===steps.length-1?'结束讲解':x.last>at?'下一步':x.opener?'进入本章':'下一页'
 const art=pick(x.art)
 let aux=x.mode==='popup'||x.mode==='detail'?goButton(x.owner,ic('close')+'收起','收起','extra'):at<x.last&&['popup','detail'].includes(steps[at+1].mode)?goButton(at+1,ic('zoom')+en(compact.matches&&label(at+1).length>4?(pick(steps[at+1].art)?.type==='video'?'看视频':'展开'):label(at+1)),label(at+1),'extra'):art?.type==='image'?btn('zoom',ic('zoom')+'特写','放大图片','extra'):art?.type==='video'?btn('film',ic('play')+'播放','播放或暂停视频','extra'):''
 let note=(x.refs?.length||x.cue||art?.credit||pick(x.background)?.credit)?btn('note',ic('note')+'<span>'+(x.cue?'正文':'资料')+'</span>','正文与来源','note'):''
 rail.innerHTML=note+'<div class="dock">'+btn('back',ic('left'),'上一步','back')+btn('home',ic('map')+'全图','返回全图','home')+(items?'<div class="tabs">'+items+'</div>':'')+btn('forward',next+ic('right'),next,'next')+'</div>'+aux+
 '<output class="count" aria-label="演讲步数">'+pad(at+1)+' / '+pad(steps.length)+'</output>'
 const active=$('.active',rail)
 if(active)active.parentElement.scrollLeft=active.offsetLeft-(active.parentElement.clientWidth-active.clientWidth)/2
}
function cleanup(){
 clean.splice(0).forEach(done=>done())
 all('video',stage).forEach(v=>{v.pause();v.removeAttribute('src');v.load()})
}
function backdrop(ref,position){
 let a=pick(ref)
 if(a?.type==='scene')return '<iframe class="backFX" aria-hidden="true" title="'+en(a.alt||a.credit||'背景')+'" tabindex="-1" sandbox="allow-scripts" referrerpolicy="no-referrer" src="'+a.url+'"></iframe><canvas class="light" aria-hidden="true"></canvas>'
 return (a?'<img class="chapterScene" aria-hidden="true" alt="" style="object-position:'+en(position||'50% 50%')+'" fetchpriority="high" decoding="async" src="'+src(a)+'">':'')+'<div class="wash"></div><canvas class="light" aria-hidden="true"></canvas>'
}
function wireMap(){
 const graph=$('.graph'),field=$('.mapField'),wires=$('.wires'),emblem=$('.emblem')
 if(!graph)return
 const paint=()=>{
   let r=graph.getBoundingClientRect()
   if(!r.width||!r.height)return
   let html=''
   function rect(n){const b=n.getBoundingClientRect();return {x:b.x-r.x,y:b.y-r.y,w:b.width,h:b.height}}
   const core=rect(emblem)
   if((!design||design.home==='branches')&&!compact.matches)all('.group',graph).forEach((g,i)=>{
    const n=rect($('.gate',g)),left=n.x<core.x
    const x=core.x+core.w*(left?.16:.84),y=core.y+core.h*.49,
          u=n.x+(left?n.w:0),v=n.y+n.h*.5
    const line='M'+x+' '+y+' C'+(.55*x+.45*u)+' '+y+' '+(.35*x+.65*u)+' '+v+' '+u+' '+v
    html+='<path d="'+line+'" stroke="'+getComputedStyle(g).getPropertyValue('--tone')+'"/><path class="streak" d="'+line+'" style="animation-delay:-'+i*.57+'s"/>'
   })
   wires.setAttribute('viewBox','0 0 '+r.width+' '+r.height);wires.innerHTML=html
 }
 const scale=()=>{graph.style.width=Math.round(zoom*100)+'%';graph.style.setProperty('--zoom',zoom)
  $('.scale output',rail).textContent=Math.round(zoom*100)+'%';paint()}
 gridObserver=new ResizeObserver(paint);gridObserver.observe(graph);scale()
 let pan=null
 field.onpointerdown=e=>{if(compact.matches||e.target.closest('button')||e.button!==0)return;pan=[e.clientX,e.clientY,field.scrollLeft,field.scrollTop];field.setPointerCapture(e.pointerId)}
 field.onpointermove=e=>{if(pan){field.scrollLeft=pan[2]+pan[0]-e.clientX;field.scrollTop=pan[3]+pan[1]-e.clientY}}
 field.onpointerup=field.onpointercancel=()=>{pan=null}
 field.onwheel=e=>{if(compact.matches||!e.ctrlKey)return;e.preventDefault();setScale(e.deltaY>0?-.1:.1)}
 function setScale(delta){zoom=clamp(zoom+delta,.8,2.4);scale()}
 field.setScale=setScale
 field.scrollTop=savedScroll
 clean.push(()=>{gridObserver.disconnect();savedScroll=field.scrollTop})
 if(!design)clean.push(stageFX.map($('.light'),emblem,paused))
}
function home(){
 let sides=['',''],weights=[0,0],leftCount=1,smallest=Infinity
 for(let j=1;j<chapters.length;j++){
    const weight=list=>list.reduce((t,c)=>t+c.branches.length+1.5,0)
    let d=Math.abs(weight(chapters.slice(0,j))-weight(chapters.slice(j)))
    if(d<smallest){leftCount=j;smallest=d}
 }
 const tones=['aqua','gold','lilac','mint','coral','blue']
 chapters.forEach((c,i)=>{
   let which=+(i>=leftCount);weights[which]+=c.branches.length+1
   let lastGroup=''
   sides[which]+='<section class="group '+tones[i%tones.length]+'">'+goButton(c.to,'<b>'+pad(i+1)+'</b>'+en(c.title)+ic('right'),c.title,'gate')+
   '<div class="rows">'+c.branches.map(b=>{
    let h=b.group&&b.group!==lastGroup?'<small>'+en(b.group)+'</small>':'';lastGroup=b.group
    return h+goButton(b.to,'<i>'+pad(branchList.indexOf(b)+1)+'</i><span>'+en(b.title)+'</span><strong>＋</strong>',b.title,'leaf')
   }).join('')+'</div></section>'
 })
 const pic=pick(data.cover)
 stage.innerHTML=(design?.backdrop?backdrop(design.backdrop):'')+'<div class="mapField"><div class="graph '+(chapters.length===1?'single':'')+(!pic&&design?' bare':'')+'" style="--rows:'+Math.max(...weights,6)+'">'+
 '<svg class="wires" aria-hidden="true"></svg><div class="wing west">'+sides[0]+'</div><div class="core"><div class="emblem">'+(pic?'<img src="'+src(pic)+'" alt="'+en(pic.alt)+'" fetchpriority="high">':'<div class="gem"></div>')+'</div><h1 aria-label="'+en(data.title)+'">'+heading(data.title,data.accent)+'</h1>'+(data.subtitle?'<p>'+en(data.subtitle)+'</p>':'')+'</div><div class="wing east">'+sides[1]+'</div></div></div>'+(design?'':'<canvas class="light" aria-hidden="true"></canvas>')
 wireMap();bindScenes()
}
function visual(x){
 const a=pick(x.art)
 if(!a)return ''
 let t=''
 if(a.type==='video')t='<div class="film"><video playsinline controls preload="metadata" '+(a.poster?'poster="'+src(media[a.poster])+'"':'')+' src="'+a.url+'"></video>'+btn('rate',rate+'×','切换 1 倍与 1.5 倍速','speed')+'</div>'
 if(a.type==='image')t=btn('zoom','<img alt="'+en(a.alt||x.caption||x.title)+'" src="'+src(a)+'" decoding="async" fetchpriority="high"><i>'+ic('zoom')+'</i>','放大图片','picture')
 if(a.type==='scene')t='<iframe title="'+en(x.caption||x.title)+'" tabindex="'+(x.interactive===false?'-1':'0')+'" sandbox="allow-scripts" referrerpolicy="no-referrer" src="'+a.url+'"></iframe>'
 return '<figure class="media '+(x.frame||'window')+' '+a.type+'">'+t+(x.caption||a.credit?'<figcaption>'+en(x.caption||a.credit)+'</figcaption>':'')+'</figure>'
}
function metrics(x){
 let items=x.values||[]
 if(!items.length)return ''
 let peak=Math.max(1,...items.map(a=>a.amount||0))
 return '<div class="metrics">'+items.map((v,i)=>'<div class="metric" style="--t:'+i+';--v:'+((v.amount||0)*100/peak)+'%"><div class="metricName">'+en(v.label)+'</div><div class="value">'+en(v.value)+'<small>'+en(v.unit)+'</small></div>'+(x.kind==='bars'?'<div class="bar"></div>':'')+(v.note?'<div class="footnote">'+en(v.note)+'</div>':'')+'</div>').join('')+'</div>'
}
function screen(x,ch,br){
 const art=pick(x.art),withPic=!!art&&x.frame!=='source',large=['bars','compare','quote'].includes(x.kind)&&!withPic
 let strip=x.mode==='detail'||x.mode==='popup'?
 '<div class="eyeline">'+btn('parent',ic('left')+en(label(x.owner)),'返回上层')+'<i></i>'+en(x.label)+'</div>':
 '<div class="eyeline"><b>'+pad(chapters.indexOf(ch)+1)+'</b><i></i>'+en(x.opener?ch.title:x.label||br?.title||ch.title)+'</div>'
 const title='<h1 aria-label="'+en(x.title)+'">'+heading(x.title,x.accent)+'</h1>'
 const explain=(x.lead?'<h2>'+lines(x.lead)+'</h2>':'')+(x.text?'<p>'+lines(x.text)+'</p>':'')+
 (x.link?'<div class="jump">'+link(x.link,x.target)+'</div>':'')
 let pic=withPic?visual(x):''
 const legend=x.frame==='source'&&x.caption?'<small class="photo-credit">'+en(x.caption)+'</small>':''
 const pieces=x.items?'<div class="chain">'+x.items.map((t,i)=>'<span style="--t:'+i+'">'+en(t)+'</span>').join('')+'</div>':''
 const contents=large?strip+title+metrics(x)+pieces+explain:'<div class="words">'+strip+title+metrics(x)+pieces+explain+legend+'</div>'+pic
 stage.innerHTML=backdrop(x.background,x.position)+'<div class="sheet"><section aria-label="'+en(x.title)+'" class="slide '+x.kind+' '+(withPic?'split ':'')+(large?'center ':'')+(x.mode==='popup'?'popup ':'')+(x.background?'hasBG ':'')+(x.frame==='source'?'withOriginal ':'')+(x.opener?'opener':'')+'">'+contents+'</section></div>'
 let canvas=$('.light'),id=['ribbon','network','shards','pulse','orbit','burst'].indexOf(x.effect)
 if(id>=0)clean.push(stageFX.chapter(canvas,id,paused))
 bindScenes()
 let film=$('video',stage)
 if(film){film.playbackRate=rate
   const fm=$('[data-do="film"]')
   if(fm){const sync=()=>{fm.innerHTML=film.paused?ic('play')+'播放':ic('pause')+'暂停';fm.title=film.paused?'播放':'暂停'};film.onplay=film.onpause=sync;sync()}
   if(x.autoplay&&!paused){film.muted=true;film.play().catch(()=>{})}
   film.onratechange=()=>{rate=film.playbackRate;const n=$('.speed',stage);if(n)n.textContent=rate+'×'}}
}
function bindScenes(){
 for(const frame of all('iframe',stage)){
   const state=()=>frame.contentWindow?.postMessage({speaker:'stage',theme,step:root.dataset.step,variant:root.dataset.variant,paused:paused||document.hidden},'*')
   frame.onload=state;document.addEventListener('visibilitychange',state)
   const remove=()=>{frame.onload=null;document.removeEventListener('visibilitychange',state)}
   remove.pause=state;remove.describe=state;clean.push(remove);state()
 }

}
function fit(){
 const sec=$('.slide')
 if(!sec)return
 sec.style.removeProperty('--ratio')
 const w=Math.max(1,sec.querySelector('h1').clientWidth)
 const h=sec.querySelector('h1')
 let factor=h.scrollWidth>w+2?Math.max(.62,w/h.scrollWidth-.015):1
 sec.style.setProperty('--ratio',factor)
 if(!compact.matches){
  const sheet=$('.sheet')
  while(sheet.scrollHeight>sheet.clientHeight+4&&factor>.74){factor-=.05;sec.style.setProperty('--ratio',factor)}
 }
}
function go(next,force=false){
 next=next<0||next>=steps.length?-1:next
 if(next===at&&!force){closeLayer();return}
 const prev=steps[at]?.id||'home';closeLayer();cleanup();at=next
 const x=steps[at],ch=x&&chapters.find(c=>c.id===x.ch),br=x&&branchList.find(b=>b.id===x.branch)
 document.documentElement.dataset.theme=theme;root.className=(paused?'still ':'')+(x?'inside':'overview')+' '+(x?.tint||'cool')
 root.scrollTop=0;root.scrollLeft=0;root.dataset.step=x?.id||'home';root.dataset.page=x?.page||'';root.dataset.view=x?.mode||'home'
 root.dataset.fx=x?.effect||(design?'quiet':'dust')
 root.dataset.from=prev;root.dataset.variant=design?.variants?.[x?.id||'home']||''
 root.dataset.chapter=ch?.id||'';root.dataset.branch=br?.id||''
 top(x,ch,br);controls(x,ch,br)
 if(x)screen(x,ch,br);else home()
 $('#meter').style.width=(x?100*(at+1)/steps.length:0)+'%'
 try{history.replaceState(null,'','#'+(x?.id||'home'))}catch{}
 if(t0===0&&x)t0=Date.now()
 fit();sync()
 if(x){const f=steps[at+1];if(f&&!navigator.connection?.saveData){
   let nextPic=pick(f.art)||pick(f.background)
   if(nextPic?.type==='image'&&nextPic!==pick(x.art)){
     let idle=setTimeout(()=>{let preload=new Image();preload.fetchPriority='low';preload.src=src(nextPic)},400)
     clean.push(()=>clearTimeout(idle))
   }
 }}
}
function closeLayer(){if(dialog.open){dialog.close();dialog.innerHTML='';if(baseFocus?.isConnected)baseFocus.focus({preventScroll:true})}help=''}
function show(name){
 if(help===name)return closeLayer()
 baseFocus=document.activeElement;help=name
 let x=steps[at],body='',title=''
 if(name==='menu'){
  title=data.title.replaceAll('\n','')
  body=chapters.map(c=>'<section>'+goButton(c.to,en(c.title),c.title,'menuhead')+
    c.branches.map(b=>goButton(b.to,pad(branchList.indexOf(b)+1)+'　'+en(b.title),b.title,x?.branch===b.id?'selected':'')).join('')+'</section>').join('')
 }else if(name==='zoom'){
   let a=pick(x.art);if(a?.type!=='image')return
   title=x.caption||x.title;body='<img src="'+a.url+'" alt="'+en(a.alt||x.title)+'">'
 }else{
   title=x.title;const a=pick(x.art)||pick(x.background)
   body='<p>'+lines(x.cue||[x.lead,x.text].filter(Boolean).join('\n'))+'</p>'+
    (x.refs||[]).map(k=>link(sources[k].name,sources[k].url)).join('')+
    (a?.credit?'<small>'+en(a.credit)+'</small>':'')+(a?.source?link('素材来源',a.source):'')
 }
 dialog.className=name
 dialog.innerHTML='<div class="panelTop"><h2>'+en(title)+'</h2>'+btn('dismiss',ic('close'),'收起')+'</div><div class="panelBody">'+body+'</div>'
 if(!dialog.open)dialog.showModal()
}
function step(dir){
 if(help==='zoom'){closeLayer()}
 else if(help){closeLayer()}
 if(at<0&&dir<0)return
 go(at+dir)
}
// Retain the browsing context when the same scene changes light or viewport.
function reflow(previousTheme){
 const x=steps[at],ch=x&&chapters.find(c=>c.id===x.ch),br=x&&branchList.find(b=>b.id===x.branch)
 const refs=x?[x.background,x.art]:[data.cover,design?.backdrop]
 const stable=ref=>!ref||typeof ref==='string'||ref[previousTheme]===ref[theme]
 if(!design||!$('iframe',stage)||refs.some((ref,i)=>!(x?.frame==='source'&&i===1)&&!stable(ref))){go(at,true);return}
 closeLayer();document.documentElement.dataset.theme=theme
 top(x,ch,br);controls(x,ch,br)
 for(const item of clean)item.describe?.()
 sync()
 for(const [el,a] of [[$('.picture img'),pick(x?.art)],[$('.emblem img'),pick(data.cover)],[$('.chapterScene'),pick(x?x.background:design.backdrop)]]){
    if(el&&a?.type==='image'&&el.getAttribute('src')!==src(a))el.src=src(a)
 }
 fit()
}
function action(e){
 const b=e.target.closest('button[data-do]');if(!b)return
 const t=b.dataset.do,x=steps[at]
 if(t==='go'){const i=+b.dataset.to;go(i!==at?i:x?.mode==='popup'?x.owner:i);return}
 if(t==='home')go(-1)
 if(t==='forward'||t==='back')step(t==='forward'?1:-1)
 if(['menu','note','zoom'].includes(t))show(t)
 if(t==='dismiss')closeLayer()
 if(t==='parent'&&x)go(x.owner)
 if(t==='full')(document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen?.())?.catch(()=>msg('当前浏览器未提供全屏'))
 if(t==='theme'){const before=theme;theme=theme==='dark'?'light':'dark';reflow(before)}
 if(t==='replay')go(at,true)
 if(t==='pause'){
   paused=!paused
   if(!paused)root.classList.remove('still')
   if(paused)for(const a of stage.getAnimations({subtree:true})){
    if(a.effect&&Number.isFinite(a.effect.getTiming().iterations))a.finish()
   }
   root.classList.toggle('held',paused)
   for(const item of clean)item?.pause?.(paused)
   b.innerHTML=ic(paused?'play':'pause')
   b.title=paused?'开启动效':'暂停动效';b.setAttribute('aria-label',b.title)
 }
 if(t==='in'||t==='out')$('.mapField')?.setScale(t==='in'?.1:-.1)
 if(t==='film'){let v=$('video',stage);if(v)v.paused?v.play().catch(()=>{}):v.pause()}
 if(t==='rate'){let v=$('video',stage);if(v){rate=rate===1.5?1:1.5;v.playbackRate=rate;b.textContent=rate+'×'}}
 if(t==='coach')openCoach()
}
function key(e){
 if(e.defaultPrevented||e.isComposing||e.metaKey||e.ctrlKey||e.altKey||e.target?.matches?.('input,textarea,select,[contenteditable]'))return
 let n={ArrowRight:1,PageDown:1,ArrowLeft:-1,PageUp:-1}[e.key]
 if(n){e.preventDefault();if(!e.repeat)step(n);return}
 if(e.key==='Escape'){e.preventDefault();if(help)closeLayer();else if(steps[at]?.mode==='popup'||steps[at]?.mode==='detail')go(steps[at].owner);else go(-1)}
 if(e.key?.toLowerCase?.()==='k'&&$('video',stage)){let v=$('video',stage);e.preventDefault();if(v.paused){v.play().catch(()=>{})}else v.pause()}
 if(e.key==='Home'){e.preventDefault();go(-1)}
 if(e.key===' '&&!e.target?.closest?.('a,button,video')){e.preventDefault();step(1)}
 if(e.key==='End'){e.preventDefault();go(steps.length-1)}
}
window.addEventListener('message',e=>{
 if(!all('iframe',stage).some(f=>f.contentWindow===e.source)||e.data?.pen!=='forwarded')return
 const k=e.data.key
 if(['ArrowRight','PageDown','ArrowLeft','PageUp','Escape','Home','End'].includes(k))key({key:k,preventDefault(){}})
})
document.addEventListener('click',action)
document.addEventListener('keydown',key,true)
dialog.addEventListener('cancel',e=>{e.preventDefault();closeLayer()})
dialog.addEventListener('click',e=>{if(e.target===dialog)closeLayer()})
window.addEventListener('hashchange',()=>go(indexOfHash()))
window.addEventListener('resize',fit)
compact.addEventListener('change',()=>reflow(theme))
function tick(){
 if(!coach||coach.closed){clearInterval(coachTimer);return}
 const diff=Math.floor((elapsed+(t0?Date.now()-t0:0))/1000),field=coach.document.getElementById('elapsed')
 if(field)field.textContent=pad(Math.floor(diff/60))+':'+pad(diff%60)
}
function sync(){
 if(!coach||coach.closed)return
 if(design){
  const parent=getComputedStyle(document.documentElement),a=coach.document.documentElement
  for(const prop of ['--ink','--paper','--accent','--secondary','--surface','--muted','--display','--title-font'])a.style.setProperty(prop,parent.getPropertyValue(prop))
 }
 const v=steps[at],doc=coach.document
 const put=(id,t)=>{if(doc.getElementById(id))doc.getElementById(id).textContent=t||''}
 put('where',v?pad(at+1)+' / '+pad(steps.length)+'　'+(v.label||chapters.find(c=>c.id===v.ch).title):'全图')
 put('now',v?.title||data.title)
 put('cue',v?(v.cue||[v.lead,v.text].filter(Boolean).join('\n')):data.subtitle)
 put('next',steps[at+1]?label(at+1):'全图')
 put('budget',v?.time?'建议 '+v.time+' 秒':'');tick()
}
function openCoach(){
 if(coach&&!coach.closed){coach.focus();sync();return}
 coach=window.open('','_blank','popup,width=780,height=720')
 if(!coach){msg('允许弹出窗口后可打开讲者台');return}
 const doc=coach.document
 doc.open();doc.write('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>讲者台</title><style>body{background:#091625;color:#eef8ff;margin:5vw;font:18px/1.7 system-ui,"Microsoft YaHei"}#now{font-size:36px;line-height:1.3;margin:24px 0}#next{font-size:23px}#cue{white-space:pre-line;font-size:24px;min-height:28vh}strong,#elapsed{color:#ffdc98}#elapsed{float:right;font-size:26px}footer{background:#091625;position:sticky;bottom:0;padding:16px 0;display:flex;flex-wrap:wrap;gap:10px}button{font:inherit;padding:6px 16px;background:#143449;border:1px solid #48849c;color:white;border-radius:30px}button[data-do=forward]{background:#86eada;color:#051720}small{color:#90cfef}</style><main><b id="elapsed"></b><small id="where"></small>　<small id="budget"></small><h1 id="now"></h1><p id="cue"></p><strong>下一步</strong><div id="next"></div></main><footer>'+btn('back','上一步','上一步')+btn('forward','下一步','下一步')+btn('home','全图','全图')+'<button id="hold">暂停计时</button><button id="reset">计时归零</button></footer></html>');doc.close()
 if(design){
  const style=doc.createElement('style')
  style.textContent='body,footer{background:var(--paper);color:var(--ink);font-family:var(--title-font)}#now{font-family:var(--display,var(--title-font))}button{border-color:currentColor;color:var(--ink);background:var(--surface,transparent);border-radius:4px}strong,#elapsed{color:var(--accent)}button[data-do=forward]{background:var(--ink);color:var(--paper)}small{color:var(--muted,var(--ink))}'
  doc.head.append(style)
 }
 doc.addEventListener('click',action);doc.addEventListener('keydown',key,true)
 doc.getElementById('reset').onclick=()=>{elapsed=0;t0=Date.now();doc.getElementById('hold').textContent='暂停计时';tick()}
 doc.getElementById('hold').onclick=e=>{if(t0){elapsed+=Date.now()-t0;t0=null;e.target.textContent='继续计时'}else{t0=Date.now();e.target.textContent='暂停计时'}tick()}
 clearInterval(coachTimer);coachTimer=setInterval(tick,500);sync()
}
window.addEventListener('pagehide',()=>{if(coach&&!coach.closed)coach.close();clearInterval(coachTimer)})
go(indexOfHash(),true)
})()
