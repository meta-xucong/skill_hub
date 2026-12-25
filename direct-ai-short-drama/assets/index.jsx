import React from 'react';
import {AbsoluteFill, Composition, Sequence, Track, staticFile, registerRoot, useVideoConfig, useCurrentFrame, interpolate} from 'remotion';
import {Video, Audio} from '@remotion/media';
import edit from './edit.json';
const font='"Noto Sans SC","Microsoft YaHei",sans-serif';
const clamp={extrapolateLeft:'clamp',extrapolateRight:'clamp'};
function Caption({text}) {
  const {width:w,height:h}=useVideoConfig();
  const size=Math.round(Math.min(w,h)*(w<h?.057:.061));
  return <AbsoluteFill style={{justifyContent:'flex-end',alignItems:'center',paddingBottom:Math.round(h*(w<h?.163:.075))}}>
    <div style={{textAlign:'center',maxWidth:'84%',fontFamily:font,fontSize:size,fontWeight:800,lineHeight:1.35,color:'#fff',
      WebkitTextStroke:Math.max(2,size*.105)+'px #211f1e',paintOrder:'stroke fill',textShadow:'0 3px 5px #160f0d99'}}>{text}</div>
  </AbsoluteFill>
}
function Accent({cue}) {
  const t=useCurrentFrame();
  const {width,height}=useVideoConfig();
  const u=t/Math.max(1,cue.frames-1);
  const scale=Math.min(width,height)/720;
  const pop=interpolate(u,[0,.18,.35,1],[.75,1.08,1,1],clamp);
  const alpha=interpolate(u,[0,.09,.80,1],[0,1,1,0],clamp);
  const end=Number(cue.value);
  const number=cue.type==='number';
  const val=number?Math.round(interpolate(t,[0,Math.max(1,cue.peak??Math.round(cue.frames*.34))],[Number(cue.from??0),end],clamp)):cue.value;
  return <div style={{position:'absolute',left:cue.x*width,top:cue.y*height,transform:'translate(-50%,-50%) scale('+(scale*pop)+')',opacity:alpha}}>
    {cue.type==='spark'?<svg width={180} height={180} viewBox="-90 -90 180 180">
      {Array.from({length:9},(_,i)=><path key={i} d={'M0 '+(15+u*62)+' v'+(24*(1-u))} stroke={i%2?'#ffb832':'#fff1c1'} strokeLinecap="round" strokeWidth={6*(1-u)} transform={'rotate('+i*40+')'}/>)}
    </svg>:<div style={{fontFamily:font,whiteSpace:'nowrap',fontSize:number?84:34,fontWeight:900,lineHeight:1.15,padding:'8px 22px 12px',color:'#382510',backgroundColor:cue.color||'#ffdf89',boxShadow:'0 5px 0 #382510',border:'3px solid #382510',borderRadius:20,fontVariantNumeric:'tabular-nums'}}>{val}</div>}
  </div>
}
function Film() {
  const {fps}=useVideoConfig();
  return <AbsoluteFill style={{backgroundColor:'black'}}>
    <Track name="画面">{edit.cuts.map(c=>
      <Sequence key={c.src} name={c.id} from={c.start} durationInFrames={c.stop-c.start} premountFor={4}>
        <Video src={staticFile(c.src)} muted style={{width:'100%',height:'100%'}}/>
      </Sequence>)}</Track>
    <Track name="总混"><Audio src={staticFile('master.wav')}/></Track>
    <Track name="实拍落点">{edit.fx.map((f,i)=><Sequence key={i} name={f.label||f.type} from={f.at} durationInFrames={f.frames}><Accent cue={f}/></Sequence>)}</Track>
    <Track name="对白">{edit.captions.map((c,i)=><Sequence key={i} name={c.text} from={Math.round(c.startMs*fps/1000)} durationInFrames={Math.round(c.endMs*fps/1000)-Math.round(c.startMs*fps/1000)}><Caption text={c.text}/></Sequence>)}</Track>
  </AbsoluteFill>
}
function Root() {
  return <Composition id="Drama" component={Film} durationInFrames={edit.frames} fps={edit.rate} width={edit.width} height={edit.height}/>
}
registerRoot(Root);
