/* Run against actual finished output. Set NODE_PATH to an existing Playwright installation if needed. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{createHash}=require('node:crypto')
const {pathToFileURL}=require('node:url'),http=require('node:http')
let playwright
try{playwright=require(require.resolve('playwright',{paths:[process.cwd(),__dirname,path.join(require("node:os").homedir(),".codex","skill-deps","speech-h5"),...(process.env.NODE_PATH||'').split(path.delimiter)]}))}
catch(e){throw Error('需要本地的 playwright 和 Chromium。先在制作目录安装，或设置 NODE_PATH 后复测。')}
const out=path.resolve(process.argv[2]||'成品'), info=JSON.parse(fs.readFileSync(path.join(out,'build.json'),'utf8'))
const site=path.join(out,'site'),evidence=path.join(out,'qa')
fs.mkdirSync(evidence,{recursive:true})
const hash=b=>createHash('sha256').update(b).digest('hex')
const report={version:info.files['index.html'],modes:[],errors:[],warnings:[],started:new Date().toISOString()}
const save=()=>fs.writeFileSync(path.join(evidence,'checks.json'),JSON.stringify(report,null,2))
function siteServer(){
 const types={html:'text/html; charset=utf-8',webp:'image/webp',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',png:'image/png',mp4:'video/mp4',webm:'video/webm',avif:'image/avif'}
 return http.createServer((req,res)=>{
   const key=(req.url||'/').split('?')[0].slice(1)||'index.html'
   if(!Object.hasOwn(info.files,key)||!/^(?:index\.html|media\/[a-f0-9]+\.[a-z0-9]+)$/.test(key)){res.writeHead(404);res.end();return}
   const file=path.join(site,key),n=fs.statSync(file).size,type=types[key.split('.').pop()]
   let range=req.headers.range?.match(/^bytes=(\d+)-(\d*)$/),a=range?Number(range[1]):0,z=range&&range[2]?Math.min(n-1,Number(range[2])):n-1
   if(a>z){res.writeHead(416);res.end();return}
   const headers={'content-type':type,'content-length':z-a+1,'accept-ranges':'bytes'}
   if(range)headers['content-range']='bytes '+a+'-'+z+'/'+n
   res.writeHead(range?206:200,headers);fs.createReadStream(file,{start:a,end:z}).pipe(res)
 })
}
async function run(){
 const port=siteServer()
 await new Promise(r=>port.listen(0,'127.0.0.1',r))
 let browser
 try{
  const server='http://127.0.0.1:'+port.address().port+'/'
  const local=pathToFileURL(path.join(out,'演讲.html')).href
  assert.equal(hash(fs.readFileSync(path.join(out,'演讲.html'))),info.offline)
  for(let [k,v] of Object.entries(info.files))assert.equal(hash(fs.readFileSync(path.join(site,k))),v)
  browser=await playwright.chromium.launch({args:['--mute-audio','--no-proxy-server']})
  const ids=info.steps_by_id
  const dataFor=file=>JSON.parse(fs.readFileSync(file,'utf8').split('<script id="talk" type="application/json">')[1].split('</script>')[0])
  const script=dataFor(path.join(out,'演讲.html')).steps
  const publicSteps=dataFor(path.join(site,'index.html')).steps
  assert(publicSteps.every(x=>!Object.hasOwn(x,'cue')),'公开版含私有提词')
  assert.deepEqual(publicSteps.map(x=>x.id),ids)
  report.publicCuesRemoved=true
  for(const [width,height,url,light] of [[1440,900,local,false],[390,844,server,true],[1280,720,server,true],[360,740,local,false]]){
    const touch=width<800,tag=width+(light?'-light':'-dark')
    const p=await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:'no-preference'})
    p.setDefaultTimeout(6800)
    const row={tag,via:touch?'touch':'pen',rows:[],back:0,returns:0}
    report.modes.push(row)
    p.on('pageerror',e=>report.errors.push([tag,'runtime',String(e).slice(0,200)]))
    p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('favicon.ico'))report.errors.push([tag,'http',r.status(),r.url().slice(0,140)])})
    const check=async id=>assert.equal(await p.locator('#root').getAttribute('data-step'),id,tag+' 应到 '+id)
    const click=async s=>{const n=p.locator(s).first();if(touch)await n.tap();else await n.click()}
    const shot=async id=>p.screenshot({path:path.join(evidence,tag+'--'+id+'.jpg'),quality:87,timeout:9000})
    const theming=async light=>{if((await p.locator('html').getAttribute('data-theme')==='light')!==light)await click('[data-do=theme]')}
    await p.goto(url,{waitUntil:'load'})
    await check('home');await theming(light)
    await p.waitForTimeout(info.design?1240:510);await shot('home')
    if(info.design)assert.equal(await p.locator('.core h1').getAttribute('aria-label'),info.title,'首页标题朗读错误')
    row.visual=await p.evaluate(()=>{
       const st=n=>getComputedStyle(document.querySelector(n)),a=st('html'),k=st('#root')
       return {home:document.documentElement.dataset.layout||'legacy',font:st('.core h1').fontFamily,
               paper:a.getPropertyValue('--paper').trim()||k.getPropertyValue('--night').trim(),ink:k.getPropertyValue('--ink').trim(),
               accent:k.getPropertyValue('--accent').trim()||k.getPropertyValue('--sky').trim(),grid:st('.graph').gridTemplateColumns,
               controls:st('.next').borderRadius}
    })
    row.entry=await p.evaluate(()=>({bytes:performance.getEntriesByType('resource').reduce((n,x)=>n+x.transferSize,0)+performance.getEntriesByType('navigation')[0].transferSize,loaded:performance.getEntriesByType('navigation')[0].loadEventEnd}))
    const leaves=await p.locator('.leaf').evaluateAll(nodes=>nodes.map(a=>+a.dataset.to))
    assert.equal(leaves.length,info.branches)
    // Coordinate hits immediately after return, before any entrance transition can finish.
    for(let i=0;i<Math.max(5,Math.min(10,leaves.length));i++){
       const j=i%leaves.length,v=p.locator('.leaf').nth(j)
       await v.scrollIntoViewIfNeeded()
       const point=await v.evaluate(el=>{const r=el.getBoundingClientRect(),x=r.x+r.width*.45,y=r.y+r.height*.54;return [x,y,el.contains(document.elementFromPoint(x,y))]})
       assert(point[2],tag+' 全图节点被覆盖')
       if(touch)await p.touchscreen.tap(...point.slice(0,2));else await p.mouse.click(...point.slice(0,2))
       await check(ids[leaves[j]])
       await click('[data-do=home]');await check('home');row.returns++
    }
    if(!touch&&await p.evaluate(()=>document.fullscreenEnabled)){
      await click('[data-do=full]');await p.waitForFunction(()=>!!document.fullscreenElement)
      await click('[data-do=full]');await p.waitForFunction(()=>!document.fullscreenElement)
      row.fullscreen=true
    }
    let coach
    if(!touch){
      const [other]=await Promise.all([p.waitForEvent('popup'),click('[data-do=coach]')])
      coach=other;row.prompts=0
      await coach.locator('#cue').waitFor({state:'attached'})
      await coach.keyboard.press('PageDown');await check(ids[0])
      assert((await coach.locator('#where').innerText()).includes(String(ids.length)))
      await coach.keyboard.press('PageUp');await check('home')
      row.coach=true;await p.bringToFront()
    }
    for(let j=0;j<ids.length;j++){
      if(touch)await click('[data-do=forward]');else await p.keyboard.press(j%2?'ArrowRight':'PageDown')
      const id=ids[j];await check(id)
      if(coach){
        const x=(url===local?script:publicSteps)[j]
        const exp=x.cue||[x.lead,x.text].filter(Boolean).join('\n')
        assert.equal(await coach.locator('#cue').textContent(),exp,'提词不同步 '+id)
        assert.equal(await coach.locator('#now').textContent(),x.title,'标题不同步 '+id);row.prompts++
      }
      let scene=p.locator('iframe').first()
      if(await scene.count()){
        const frame=await scene.elementHandle().then(n=>n.contentFrame())
        if(frame)await frame.waitForLoadState('load')
        if(!row.pauseScene){
          await p.waitForTimeout(220)
          await click('[data-do=pause]')
          assert(await p.locator('#root.held').count())
          assert(await scene.elementHandle().then(async n=>frame===await n.contentFrame()),'暂停重载了图窗')
          // The backdrop is behind the controls. Wait for the pause button to settle, then compare both frames.
          await p.waitForTimeout(530)
          const s1=await scene.screenshot({timeout:7000})
          await p.waitForTimeout(220)
          const s2=await scene.screenshot({timeout:7000})
          if(hash(s1)!==hash(s2))report.errors.push([tag,id,'暂停后图窗仍在变化'])
          await click('[data-do=pause]');await check(id);row.pauseScene=true
        }
      }
      const state=await p.evaluate(async()=>{
        const $=s=>document.querySelector(s),r=$('#root'),sheet=$('.sheet'),next=$('[data-do=forward]'),b=next.getBoundingClientRect()
        await Promise.all([...document.images].map(img=>img.decode()))
        const visible=n=>{if(!n)return true;let v=n.getBoundingClientRect();return v.x>=-1&&v.right<=innerWidth+1&&v.y>=-1&&v.bottom<=innerHeight+1}
        return {variant:r.dataset.variant||'',id:r.dataset.step,title:$('h1').getAttribute('aria-label')||$('h1').innerText,mode:r.dataset.view,fx:r.dataset.fx,scroll:sheet.scrollHeight-sheet.clientHeight,
          overflow:sheet.scrollWidth-sheet.clientWidth,rail:visible(next)&&visible($('.back'))&&visible($('.note'))&&visible($('.extra'))&&next.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)),
          source:[...document.links].every(a=>a.target==='_blank'&&a.rel.includes('noopener')),image:!!$('.picture'),scene:!!$('iframe'),video:!!$('video')}
      })
      if(info.design)assert.equal(state.title,script[j].title,'标题朗读顺序错误 '+id)
      row.rows.push(state)
      if(script[j].tabs.length>1 && script[j].tabs[0]===j){
        const list=script[j].tabs
        for(const idx of [...list.slice(1),j]){
          await click('#rail .tab[data-to="'+idx+'"]');await check(ids[idx]);row.tabs=(row.tabs||0)+1
        }
      }
      if(!row.directDetail&&['detail','popup'].includes(script[j+1]?.mode)&&script[j+1]?.owner===j){
        const direct=p.locator('#rail .extra[data-to="'+(j+1)+'"]')
        if(await direct.count()){
           await click('#rail .extra');await check(ids[j+1])
           await click('#rail .extra');await check(id);row.directDetail=true
        }
      }
      if(state.overflow>2||!state.rail||!state.source||!state.title)report.errors.push([tag,id,state])
      if(state.scroll>8)report.warnings.push([tag,id,'纵向滚动',state.scroll])
      if(state.video){
        const ok=await p.evaluate(async()=>{
          let v=document.querySelector('video')
          if(!v.readyState)await new Promise(resolve=>{v.addEventListener('loadedmetadata',resolve,{once:true});setTimeout(resolve,2500)})
          return v.readyState&&v.duration>0})
        if(!ok)report.errors.push([tag,id,'video metadata'])
        if(!await p.locator('video').evaluate(v=>!v.paused))await p.keyboard.press('k')
        await p.waitForFunction(()=>document.querySelector('video')?.currentTime>0)
        const rate=await p.locator('video').evaluate(v=>v.playbackRate)
        await click('.speed')
        assert.notEqual(await p.locator('video').evaluate(v=>v.playbackRate),rate)
        assert(await p.locator('#root').evaluate(n=>Math.abs(n.scrollLeft)+Math.abs(n.scrollTop)<2),'切换倍速造成画面位移')
        row.video=true
      }
      if(info.design&&await p.locator('iframe').count()&&!row.sceneKept){
        const art=script[j].art,bg=script[j].background
        if((!art||typeof art==='string'||script[j].frame==='source')&&(!bg||typeof bg==='string')){
          const before=await p.locator('iframe').first().elementHandle().then(h=>h.contentFrame())
          await click('[data-do=theme]');await check(id)
          await click('[data-do=theme]');await check(id)
          const after=await p.locator('iframe').first().elementHandle().then(h=>h.contentFrame())
          assert(before===after&&!!after,'同一场景在切换配色时被销毁')
          row.sceneKept=true
        }
      }
      if(state.image&&!row.zoom){
        await click('.picture')
        await p.locator('dialog img').evaluate(img=>img.decode())
        await click('[data-do=dismiss]');await check(id);row.zoom=true
      }
      if(script[j].frame==='source'&&await p.locator('[data-do=zoom]').count()){
        await click('[data-do=zoom]');await p.locator('dialog img').evaluate(img=>img.decode())
        await click('[data-do=dismiss]');await check(id);row.original=true
      }
      if(!row.dialog&&await p.locator('.note').count()){
        await click('.note');assert(await p.locator('dialog').isVisible());await click('[data-do=dismiss]');await check(id);row.dialog=true
      }
      if(!row.motion&&state.fx!=='quiet'&&state.fx!=='dust'){
        await p.waitForTimeout(150)
        const get=()=>p.locator('canvas.light').evaluate(c=>{const a=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let val=0;for(let n=3;n<a.length;n+=92)val=(val*33+a[n])|0;return val})
        const one=await get();await p.waitForTimeout(430);const two=await get()
        await click('[data-do=pause]')
        const held=await get();await p.waitForTimeout(180);assert.equal(held,await get(),'舞台光效暂停失效')
        await click('[data-do=pause]');row.pause=true
        row.motion=[one,two];if(one===two)report.errors.push([tag,id,'canvas unchanged'])
      }
      if(process.argv.includes('--all-shots')||width===1440||width===390||j===0||j===ids.length-1){
       await p.waitForTimeout(info.design?1390:state.scene?1100:state.fx!=='dust'?740:655)
       await shot(String(j+1).padStart(3,'0')+'-'+id)
      }
    }
    if(coach)await coach.close()
    await click('[data-do=theme]');await check(ids.at(-1))
    await click('[data-do=theme]');await check(ids.at(-1))
    for(let j=ids.length-2;j>=-1;j--){
      if(touch)await click('.back');else await p.keyboard.press(j%2?'PageUp':'ArrowLeft')
      await check(ids[j]||'home');row.back++
    }
    await click('[data-do=menu]');await click('dialog .menuhead');await check(ids[0])
    await p.keyboard.press('Home');await check('home')
    const target=await p.locator('.leaf').last().getAttribute('data-to')
    await click('.leaf[data-to="'+target+'"]');await check(ids[+target])
    if(width===390||width===1440){
      const [wide,short]=width===390?[844,390]:[1024,768]
      await p.setViewportSize({width:wide,height:short});await p.waitForTimeout(230)
      await check(ids[+target])
      await p.keyboard.press('Home');await check('home')
      row.orientation={width:wide,height:short,steps:0,backAt:null}
      for(let j=0;j<ids.length;j++){
        await p.keyboard.press('ArrowRight');await check(ids[j])
        const m=await p.evaluate(async()=>{
          await Promise.all([...document.images].map(img=>img.decode()))
          const r=document.querySelector('.sheet'),s=document.querySelector('.tabs'),a=document.querySelector('.tab.active')
          // Evaluate the static layout after the entrance, not the temporary transform.
          for(const effect of r.getAnimations({subtree:true}))if(Number.isFinite(effect.effect.getTiming().iterations))effect.finish()
          const b=s?.getBoundingClientRect(),q=a?.getBoundingClientRect()
          return [r.scrollWidth-r.clientWidth,r.scrollHeight-r.clientHeight,!!(b&&q&&(q.x<b.x-2||q.right>b.right+2))]
        })
        if(m[0]>2)report.errors.push([wide,ids[j],'横向溢出',m[0]])
        if(m[1]>8||m[2])report.warnings.push([wide,ids[j],'额外视口纵向滚动或选项遮挡',m])
        row.orientation.steps++
      }
      await p.setViewportSize({width,height});await p.waitForTimeout(210);await check(ids.at(-1))
      row.orientation.backAt=ids.at(-1)
    }
    await p.close();save()
  }
 }finally{if(browser)await browser.close();port.close()}
}
run().catch(e=>{report.errors.push(String(e.stack||e).slice(0,650))}).finally(()=>{
 report.ok=report.modes.length===4&&!report.errors.length
 save();console.log(JSON.stringify({ok:report.ok,modes:report.modes.map(r=>[r.tag,r.rows.length,r.back]),errors:report.errors.slice(0,4),warnings:report.warnings.slice(0,8)}))
 if(!report.ok)process.exitCode=1
})
