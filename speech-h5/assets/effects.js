// Standalone edition of the approved stage optics. Curves sampled at 60 fps with Remotion.
const stageFX=(()=>{
// Original canvas lighting. Coordinates refer to the uncropped illustration, not the slide.
// All motion is drawn below the live controls, on the page's existing disposable canvas.
const curves={"aperture":[0,0.06469,0.12959,0.194019,0.257179,0.318226,0.376369,0.430974,0.481625,0.528143,0.570552,0.609028,0.64384,0.675303,0.70374,0.729467,0.752774,0.773925,0.793155,0.81067,0.826653,0.841263,0.854639,0.866903,0.878161,0.888508,0.898027,0.906789,0.914861,0.922298,0.929154,0.935473,0.941296,0.94666,0.951599,0.956142,0.960317,0.964149,0.967659,0.970868,0.973796,0.976459,0.978873,0.981053,0.983012,0.984762,0.986315,0.987681,0.988871,0.989893,0.990755,0.991467,0.992035,0.992466,0.992766,0.992942,0.993,0.996038,0.997961,0.99893,0.999449,0.99974,0.9999,0.999978,1],"pulse":[0,0.000686,0.005487,0.018519,0.043896,0.085734,0.148148,0.235254,0.351166,0.5,0.648834,0.764746,0.851852,0.914266,0.956104,0.981481,0.994513,0.999314,1,0.999992,0.999933,0.999772,0.999461,0.998946,0.998179,0.997109,0.995684,0.993855,0.991571,0.988781,0.985435,0.981481,0.976871,0.971552,0.965475,0.958588,0.950842,0.942185,0.932568,0.921939,0.910248,0.897444,0.883477,0.868297,0.851852,0.834092,0.814967,0.794425,0.772417,0.748892,0.723798,0.697087,0.668706,0.638607,0.606736,0.573046,0.537484,0.5,0.462516,0.426954,0.393264,0.361393,0.331294,0.302913,0.276202,0.251108,0.227583,0.205575,0.185033,0.165908,0.148148,0.131703,0.116523,0.102556,0.089752,0.078061,0.067432,0.057815,0.049158,0.041412,0.034525,0.028448,0.023129,0.018519,0.014565,0.011219,0.008429,0.006145,0.004316,0.002891,0.001821,0.001054,0.000539,0.000228,0.000067,0.000008,0],"resolve":[0,0.011329,0.041257,0.084554,0.136986,0.195167,0.256421,0.318666,0.38031,0.440168,0.497384,0.551373,0.60176,0.648345,0.691055,0.729922,0.765053,0.796608,0.824785,0.849808,0.871913,0.891341,0.908331,0.923116,0.935921,0.946956,0.956418,0.964491,0.971343,0.977125,0.981978,0.986024,0.989375,0.99213,0.994376,0.99619,0.99764,0.998783,0.999671,1.000347,1.000849,1.001209,1.001454,1.001607,1.001687,1.001712,1.001693,1.001642,1.001568,1.001479,1.001379,1.001275,1.001168,1.001062,1.00096,1.000862,1.000769,1.000683,1.000603,1.00053,1.000463,1.000403,1.000349,1.000301,1.000258,1.00022,1.000187,1.000157,1.000132,1.00011,1.000091,1.000075,1.000061,1.000049,1.000039,1.000031,1.000024,1.000018,1.000014,1.00001,1.000007,1.000004,1.000002,1.000001,0.999999,0.999999,0.999998,0.999998,0.999997,0.999997,0.999997,0.999997,0.999997,0.999997,0.999997,0.999998,0.999998,0.999998,0.999998,0.999998,0.999999],"scatter":[0,0.045154,0.089457,0.132725,0.174791,0.215508,0.254759,0.292454,0.328535,0.362971,0.395757,0.426912,0.456471,0.484482,0.511005,0.536105,0.559852,0.582317,0.603571,0.623684,0.642723,0.660752,0.677834,0.694026,0.709382,0.723953,0.737788,0.75093,0.763421,0.775298,0.786599,0.797355,0.807599,0.817357,0.826658,0.835526,0.843983,0.852052,0.859752,0.867103,0.874121,0.880822,0.887223,0.893337,0.899178,0.904758,0.91009,0.915183,0.920049,0.924697,0.929136,0.933376,0.937424,0.941289,0.944976,0.948494,0.95185,0.955048,0.958095,0.960997,0.963759,0.966386,0.968883,0.971254,0.973503,0.975636,0.977655,0.979565,0.981369,0.98307,0.984673,0.986179,0.987592,0.988916,0.990151,0.991302,0.992371,0.99336,0.994271,0.995107,0.99587,0.996562,0.997185,0.997741,0.998231,0.998658,0.999023,0.999327,0.999573,0.999762,0.999895,0.999974,1],"glide":[0,0.001262,0.002767,0.004524,0.006544,0.008837,0.011414,0.014287,0.017469,0.020973,0.024812,0.029001,0.033553,0.038486,0.043813,0.049553,0.055721,0.062335,0.069412,0.076971,0.085028,0.093601,0.102706,0.112359,0.122574,0.133363,0.144737,0.156701,0.169259,0.18241,0.196146,0.210455,0.225318,0.240709,0.256594,0.272934,0.28968,0.306779,0.324172,0.341797,0.359588,0.377478,0.395403,0.413297,0.4311,0.448758,0.466218,0.483438,0.500377,0.517005,0.533293,0.54922,0.564771,0.579934,0.594701,0.609067,0.623032,0.636597,0.649764,0.66254,0.674929,0.686939,0.698578,0.709855,0.720779,0.731359,0.741605,0.751525,0.76113,0.770429,0.779431,0.788144,0.796579,0.804743,0.812644,0.820291,0.827692,0.834855,0.841785,0.848491,0.85498,0.861257,0.867329,0.873202,0.878883,0.884376,0.889686,0.89482,0.899782,0.904577,0.909209,0.913684,0.918004,0.922174,0.926199,0.930082,0.933826,0.937436,0.940914,0.944264,0.947489,0.950592,0.953576,0.956444,0.959198,0.961842,0.964377,0.966806,0.969132,0.971357,0.973483,0.975512,0.977447,0.979288,0.981039,0.982701,0.984276,0.985766,0.987173,0.988497,0.989741,0.990907,0.991995,0.993008,0.993946,0.994812,0.995606,0.99633,0.996985,0.997572,0.998093,0.998548,0.998939,0.999268,0.999534,0.999739,0.999885,0.999971,1]}
const tau=2*Math.PI,{cos,sin}=Math,ice='#64deff',gold='#ffc169',mint='#63ffde'
const clamp=x=>Math.max(0,Math.min(1,x))
const fx=(name,t)=>{
 const samples=curves[name],n=Math.max(0,Math.min(samples.length-1,t*60)),a=Math.floor(n)
 return samples[a]+(samples[Math.ceil(n)]-samples[a])*(n-a)
}
const blend=(a,b,f)=>a+(b-a)*f
function lensBox(img){
 if(!img||!img.naturalWidth)return null
 const r=img.getBoundingClientRect(),s=getComputedStyle(img),aspect=img.naturalWidth/img.naturalHeight
 if(!r.width||!r.height)return null
 const w=s.objectFit==='fill'?r.width:(s.objectFit==='contain'?Math.min:Math.max)(r.width,r.height*aspect)
 const h=s.objectFit==='fill'?r.height:w/aspect
 const [x,y]=s.objectPosition.split(' ').map(t=>parseFloat(t)/100)
 const x0=r.x+(r.width-w)*x,y0=r.y+(r.height-h)*y
 return {w,h,xy:(a,b)=>[x0+w*a,y0+h*b]}
}
function brush(c,u){
 function light(x,y,size,col,k,stretch=1,rot=0){
  if(k<.005||size<=0)return
  c.save();c.translate(x,y);c.rotate(rot);c.scale(size*stretch,size)
  const f=c.createRadialGradient(0,0,0,0,0,1)
  f.addColorStop(0,col);f.addColorStop(.29,col+'65');f.addColorStop(1,col+'00')
  c.globalAlpha=clamp(k);c.fillStyle=f;c.fillRect(-1,-1,2,2);c.restore()
 }
 function glint(x,y,r,col,k){
  if(k<.005)return
  light(x,y,5*r,col,k*.44)
  light(x,y,1.55*r,col,k*.66,2.7)
  light(x,y,.33*r,col,k,15)
  light(x,y,.17*r,'#fffbe0',k,5,Math.PI/2)
  light(x,y,.62*r,'#ffffff',k)
 }
 function trace(p,start,end,col,k,width=1,count=32){
  if(k<.005||start===end)return
  c.beginPath();c.moveTo(...p(start))
  for(let i=1;i<=count;i++)c.lineTo(...p(blend(start,end,i/count)))
  c.strokeStyle=col;c.globalAlpha=clamp(k);c.lineWidth=Math.max(.5,u*width);c.stroke()
 }
 function beam(p,f,col,k=1,d=.19){
  f=clamp(f)
  const strength=k*clamp((1-f)*14)
  trace(p,Math.max(0,f-d),f,col,strength*.14,6,15)
  trace(p,Math.max(0,f-d*.8),f,col,strength*.59,1.7,15)
  trace(p,Math.max(0,f-d*.31),f,'#ffffff',strength*.9,1,9)
  glint(...p(f),u*5,col,strength)
 }
 function fan(x,y,angle,open,len,col,power){
  c.save();c.translate(x,y);c.rotate(angle)
  const grad=c.createLinearGradient(0,0,len,0)
  grad.addColorStop(0,col);grad.addColorStop(.26,col+'64');grad.addColorStop(1,col+'00')
  c.beginPath();c.moveTo(0,0);c.lineTo(len,len*open);c.lineTo(len,-len*open);c.closePath()
  c.fillStyle=grad;c.globalAlpha=clamp(power);c.fill();c.restore()
 }
 function clockwork(x,y,rx,ry,t,tilt,col,k=1,count=60){
  const ca=cos(tilt),sa=sin(tilt)
  const pos=(a,d=1)=>[x+d*(cos(a)*rx*ca-sin(a)*ry*sa),y+d*(cos(a)*rx*sa+sin(a)*ry*ca)]
  for(let j=0;j<count;j++){
   const a=tau*j/count+t,major=!(j%5)
   c.beginPath();c.moveTo(...pos(a));c.lineTo(...pos(a,major?1.063:1.022))
   c.lineWidth=(major?1.6:.88)*u;c.globalAlpha=k*(major?.64:.4);c.strokeStyle=col;c.stroke()
  }
 }
 return {light,glint,trace,beam,fan,clockwork}
}
function prismMap(c,r,t,scale,back){
 if(!r||r.bottom<0||r.y>innerHeight||r.width<1)return
 const {glint,light,trace,beam,fan,clockwork}=brush(c,scale)
 const x=r.left+r.width*.5,y=r.top+r.height*.574
 const s=back?1:fx('resolve',t),power=back?0:fx('pulse',t-.19)
 const R=r.width*(.456+.115*(1-s))
 c.save();c.globalCompositeOperation='lighter'
 // A tilted brass orrery grows around the focal point.
 light(x,y,R*.77,ice,.13+.2*power,1.6)
 for(let j=0;j<3;j++){
  const col=j===1?ice:gold,rot=-.215+j*.141
  const ring=a=>[x+R*(1+j*.077)*cos(a*tau),y+R*(.247+j*.045)*sin(a*tau)+rot*R*cos(tau*a)]
  const turn=(j*.371+t*(.044+j*.009))%1
  trace(ring,0,1,col,.23+.1*power,1.2,90)
  beam(ring,turn,col,.96,.155)
 }
 clockwork(x,y,R*1.13,R*.302,t*.089,-.067,gold,.83,90)
 if(power>0)for(let j=0;j<21;j++)fan(x,y,-Math.PI*.9+j*.12,.012,R*(.55+(j%6)*.13),j%3?gold:ice,power*.33)
 glint(x,y+R*.25,7*scale,gold,.7+.23*sin(t*1.3))
 c.restore()
}
function prismChapter(c,j,w,h,t,u,img){
 const {glint,light,trace,beam,fan,clockwork}=brush(c,u)
 const pulse=fx('pulse',t-.16),f=fx('aperture',t),s=fx('resolve',t-.02)
 const R=Math.min(w,h)
 c.save();c.globalCompositeOperation='lighter';c.lineCap='round'
 const xy=img?.xy||((x,y)=>[x*w,y*h])
 if(j===0){
  const [x,y]=xy(.849,.696)
  // A sheaf of thin film ribbons opens toward the focal point.
  for(let k=0;k<19;k++){
   const p=q=>[x-(x+.1*w)*q,y-h*(.86*q*(1-q)*(.35+.046*k)+.087*q*sin(8*q+k*.076+t*.42)-q*.185)]
   const col=k%5===0?ice:gold
   trace(p,0,f,col,k%5===0?.34:.13,1,58)
   if(!(k%4))beam(p,(.13*t+.14*k)%1,col,.91,.107)
  }
  const v=Math.sin(.65*t)
  fan(x,y,-2.14+v*.072,.265,R*.77,gold,.23+.34*pulse)
  for(let i=0;i<55;i++){
   const p=(i*.382+t*.154)%1
   light(x-R*p*(.18+.57*(.5+.5*sin(i*313.3))),y-R*p*.56,1.1+3*(i%5)/5,gold,.82*sin(p*Math.PI))
  }
  glint(x,y,15*u,gold,.68+.32*pulse)
 }
 if(j===1){
  const [x,y]=xy(.892,.088),[cx,cy]=xy(.82,.883)
  const globe=q=>[cx+imgW*(.482+.003*sin(t*.71))*cos(Math.PI*(.946+.694*q)),cy+imgH*.801*sin(Math.PI*(.946+.694*q))]
  const imgW=img?.w||w,imgH=img?.h||h
  trace(globe,0,f,ice,.15,10,100);trace(globe,0,f,ice,.45,1.3,100)
  beam(globe,(.083*t+.15)%1,ice,.96)
  glint(x,y,18*u,gold,.93);light(x,y,36*u,gold,.23+.22*pulse,3)
  const bases=[[.558,.539],[.708,.342],[.602,.427],[.486,.674],[.761,.246],[.569,.351]]
  for(let k=0;k<9;k++){
   const start=bases[k%bases.length],end=k<6?[1.04,.05+.103*k]:bases[k-5]
   const p=v=>xy(blend(start[0],end[0],v),blend(start[1],end[1],v)-4*v*(1-v)*(k<6?.15+k*.031:.072))
   const col=k%2?gold:ice
   trace(p,0,fx('glide',t-k*.062),col,.31,1.12)
   beam(p,(t*(.127+.022*k)+.318*k)%1,col,.98,.17)
   glint(...p(0),4.25*u,col,.62+.29*cos(t*2+k))
  }
 }
 if(j===2){
  const x=.5*w,y=.515*h,d=fx('scatter',t-.07)
  for(let k=0;k<3;k++){
   const v=fx('scatter',t-k*.12),rx=w*(.17+v*.56)
   const trail=a=>[x+cos(a*tau)*rx,y+sin(a*tau)*h*(.055+.57*v)]
   trace(trail,0,1,k===1?gold:ice,(1-v)*.58,3.1,138)
  }
  for(let k=0;k<37;k++){
   const a=k*2.39996+t*.014
   const p=b=>[x+w*b*.66*cos(a),y+h*b*.69*sin(a)]
   trace(p,.38+.13*d,.4+d*(.46+(k%8)*.033),k%3?'#b393ff':gold,.054+.46*pulse,k%4===0?2:.65,2)
  }
  glint(x,y,25*u,gold,.55*pulse)
 }
 if(j===3){
  const [x,y]=xy(.64,.182),portrait=w<h
  const cx=w*(portrait?.51:.778),cy=h*(portrait?.658:.409),r=portrait?Math.min(w*.42,h*.198):Math.min(w*.197,h*.37)
  light(x,y,6*u,gold,.32+pulse*.14,5,-.41)
  light(cx,cy+r*.78,r*.15,gold,.22+.18*pulse,4.5)
  clockwork(cx,cy,r*1.12,r*1.02,t*.037,0,gold,.84,80)
  for(let k=0;k<8;k++){
   const a=tau*(k/8+.0625)+.08*sin(t*.72)
   const q=fx('aperture',t-1.05-k*.178)
   if(q===1)continue
   const line=p=>[cx+r*cos(a)*(1-.77*p),cy+r*.91*sin(a)*(1-.77*p)]
   trace(line,.12,.9,ice,(1-q)*.24,1.4)
   if(q>0)beam(line,q,gold,1,.27)
  }
 }
 if(j===4){
  // Decorative divisions around the dial.
  const rx=w*.426,ry=h*.37,x=w/2,y=h*.495
  clockwork(x,y,rx*(1.018+(1-s)*.18),ry*(1.018+(1-s)*.18),-.21*t,0,mint,.79,120)
  for(let k=0;k<12;k++){
   const a=tau*(k+.5)/12,v=(t*.21-k/12+1)%1
   const p=q=>[x+rx*q*cos(a),y+ry*q*sin(a)]
   trace(p,.82,1.06,k%2?ice:mint,.12+.48*(1-v)**8,1.25)
   glint(...p(.84),6*u,k%2?ice:mint,.26+(1-v)**8)
  }
 }
 if(j===5){
  const [x,y]=xy(.632,.664)
  for(let k=0;k<29;k++){
   const a=-Math.PI*(.98-.96*k/28)+sin(t*.27)*.06
   fan(x,y,a,.006+(k%4)*.004,R*(.29+(k%7)*.1),k%4?gold:ice,.16+.51*pulse)
  }
  for(let k=0;k<8;k++){
   const p=q=>[x+w*(q*.51*cos(.38*k+1.07)+q*q*.18),y+h*q*q*(.51+.04*k)]
   trace(p,0,f,k%2?ice:gold,.31,1)
   beam(p,(k*.29+t*.18)%1,k%2?ice:gold,.76)
  }
  glint(x,y,18*u,gold,.66+.22*sin(t*1.66))
 }
 c.restore()
}


const chapter=(()=>{
// Each shot uses one disposable canvas. The labels and all controls are live HTML.
const pi=Math.PI,turn=pi*2,cos=Math.cos,sin=Math.sin
const clamp=x=>Math.min(1,Math.max(0,x)),ease=v=>1-(1-clamp(v))**3
const daylightTones=[['#1c8bda','#ffbe3a'],['#0b85c8','#f19728'],['#fb9222','#477ccc'],['#ffab4e','#e44b18'],['#049b90','#4e8ee4'],['#18a6e4','#ffbb38']]
const cinemaTones=[['#34dfff','#ffbc4c'],['#51dafa','#ffb65b'],['#ff9731','#bb79ff'],['#ffd986','#fe7139'],['#4affdf','#4aaaff'],['#74ccff','#ffb446']]
function paintChapter(node,scene,still){
 const cinematic=document.documentElement.dataset.theme==='dark',art=node.parentElement.querySelector('.chapterScene')
 const tones=cinematic?cinemaTones:daylightTones
 const ctx=node.getContext('2d'),[a,b]=tones[scene],night=document.documentElement.dataset.theme==='dark'||[1,2,4].includes(scene)
 let w,h,u,raf=0,clock=performance.now(),last=-120,closed=false,seed=297+scene*31
 const rnd=()=>((seed=Math.imul(1664525,seed)+1013904223>>>0)/4294967296)
 const cloud=Array.from({length:160},()=>Array.from({length:7},rnd))
 function size(){
  w=node.clientWidth;h=node.clientHeight;u=Math.max(.46,Math.min(w/1390,h/780))
  const scale=Math.min(window.devicePixelRatio||1,1.7,2350/Math.max(w,h))
  node.width=w*scale;node.height=h*scale;ctx.setTransform(scale,0,0,scale,0,0)
  draw(still?(hold??3300)/1000:Math.max(0,(performance.now()-clock)/1000))
 }
 function dot(x,y,r,color,alpha){
  if(r<=0||alpha<=0)return
  ctx.globalAlpha=clamp(alpha);ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,r,0,turn);ctx.fill()
 }
 function light(x,y,r,color,alpha){
  const g=ctx.createRadialGradient(x,y,0,x,y,r)
  g.addColorStop(0,color);g.addColorStop(.25,color+'66');g.addColorStop(1,color+'00')
  ctx.globalAlpha=clamp(alpha);ctx.fillStyle=g;ctx.fillRect(x-r,y-r,2*r,2*r)
 }
 function star(x,y,r,color,alpha){
  light(x,y,r*2.1,color,alpha*.7);dot(x,y,r*.18,'#ffffff',alpha)
  ctx.fillStyle=color;ctx.beginPath()
  for(let i=0;i<8;i++){const ang=i*pi/4,s=i%2?.13:1;ctx.lineTo(x+cos(ang)*s*r,y+sin(ang)*s*r)}
  ctx.closePath();ctx.fill()
 }
 function stroke(x,y,x2,y2,col,alpha,width=1){
  ctx.globalAlpha=clamp(alpha);ctx.strokeStyle=col;ctx.lineWidth=width;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x2,y2);ctx.stroke()
 }
 function ellipse(x,y,rx,ry,tilt,col,opacity,wide=1){
  ctx.globalAlpha=opacity;ctx.lineWidth=wide;ctx.strokeStyle=col;ctx.beginPath();ctx.ellipse(x,y,rx,ry,tilt,0,turn);ctx.stroke()
 }
 function line(route,begin,end,col,opacity,width=1){
  ctx.beginPath()
  for(let k=0;k<=65;k++){let [x,y]=route(begin+(end-begin)*k/65);ctx.lineTo(x,y)}
  ctx.strokeStyle=col;ctx.lineWidth=width;ctx.globalAlpha=opacity;ctx.stroke()
 }
 function wing(t,side){
  const v=(t*.104+.12)%1,fly=x=>[w*(1.35*x-.12),h*(side?.89-.68*x+.12*sin(x*turn*1.25+.1):.55-.32*x+.105*sin(x*turn*1.12+.2))]
  const [x,y]=fly(v),[X,Y]=fly(v+.01)
  ctx.setLineDash([7*u,10*u]);line(fly,Math.max(0,v-.29),v,a,.7,2*u);ctx.setLineDash([])
  for(let i=0;i<19;i++){const p=fly(v-i*.004);dot(...p,2.6*u,b,1-i/19)}
  light(x,y,40*u,'#fff1a3',.58)
  star(x,y,12*u,b,1)
 }
 function networks(t){
  const x=w*.756,y=h*.39
  light(x,y,w*.23,a,.16)
  for(let k=0;k<14;k++){
   const [l,m,v]=cloud[k],clr=k%2?b:a,sx=x+w*(l-.4)*.56,sy=y+h*m*.52
   const route=p=>[sx+((k%2?1.075:-.095)*w-sx)*p,sy+(v*.8*h-sy)*p-(.2+.34*l)*h*4*p*(1-p)]
   const now=(t*(.105+.065*v)+v)%1
   line(route,0,ease(t*.68+k*.018),clr,.29,1.4*u)
   const d=k%2?now:1-now
   line(route,clamp(d+(k%2?-.046:.046)),d,clr,.8,2*u);star(...route(d),7*u,clr,.9)
   dot(sx,sy,3*u,clr,.98);light(sx,sy,21*u,clr,.74)
  }
 }
 function fracture(t){
  const cx=w*.5,cy=h*.51
  const flash=1-ease((t-.28)/1.22)
  light(cx,cy,w*.48,'#83c9f6',.27);light(cx,cy,w*.26,a,.28*flash)
  for(let k=0;k<96;k++){
   const [z,q,r,l,dir,x,phase]=cloud[k],side=q>.45?1:-1
   const ang=z*turn+.04*sin(t*.27+phase*13)
   const dist=(.31+.39*q)*ease((t+.09-r*.28)*1.03)
   const X=cx+w*dist*cos(ang),Y=cy+h*dist*sin(ang)
   const col=side>0?a:b
   stroke(cx+(X-cx)*.55,cy+(Y-cy)*.55,X,Y,col,.08+r*.37*flash,u*(.3+x*2))
   ctx.save();ctx.translate(X,Y);ctx.rotate(ang+(t*.12+ease(t))*side+r*3)
   const length=u*(24+x*x*166)
   ctx.beginPath();ctx.moveTo(-length*.6,0);ctx.lineTo(length*.54,-length*.17);ctx.lineTo(length*.12,length*(.08+phase*.37));ctx.closePath()
   const g=ctx.createLinearGradient(-length*.5,0,length*.37,0);g.addColorStop(0,col);g.addColorStop(1,'#bbdffb')
   ctx.globalAlpha=.23+l*.44;ctx.fillStyle=g;ctx.fill();ctx.strokeStyle=col;ctx.lineWidth=u;ctx.stroke()
   if(k%6===1)star(-length*.6,0,9*u,col,1)
   ctx.restore()
  }
 }
 function focusRays(t){
  const portrait=w<h,cinematic=document.documentElement.dataset.theme==='dark',cx=w*(portrait?.51:.778),cy=h*(portrait?.658:cinematic?.409:.49)
  const R=portrait?Math.min(w*.42,h*.198):Math.min(w*.197,h*.37)
  function spot(p,m=1){
   const z=p*turn+.08*sin(t*.72)
   return [cx+cos(z)*R*m,cy+sin(z)*R*m*.91]
  }
  const glow=(.5+.5*cos(t*1.5))
  for(let j=0;j<3;j++){
   const clr=j===1?'#fffbe9':'#ffb432',m=1+j*.042
   const p=t*(j===1?-.035:.04)+j*.32
   line(k=>spot(k,m),0,1,clr,.32,1.4*u)
   line(k=>spot(k,m),p-.21,p,clr,.87,u*(2.65-j*.65))
   star(...spot(p,m),u*(10+4*glow),clr,1)
  }
  for(let j=0;j<8;j++){
   const [x,y]=spot(j/8+.0625)
   const r=R*.139,v=clamp((t-1.1-j*.178)/.66),fade=1-ease(v)
   if(fade>0){
    ctx.save();ctx.translate(x,y);ctx.scale(.3+.7*fade,.3+.7*fade)
    light(0,0,r*1.86,'#ff951e',fade*.82)
    ellipse(0,0,r*.46,r*.46,0,a,fade*.45,1.45*u)
    dot(0,0,r*.12,b,fade)
    star(0,0,r*.35,'#fff4d4',fade)
    ctx.restore()
   }
   if(v>0&&v<1){
    for(let z=0;z<14;z++){
     const [a1,a2,a3,a4]=cloud[j*14+z],s=a1*turn,d=(1.3+2.4*a2)*ease(v)
     star(x+r*d*cos(s),y+r*d*sin(s)-1.8*r*v,(2+a3*6)*u,a4>.35?'#fffdf4':b,1-v)
    }
   }
   if(v>0)star(x,y,u*(11+sin(t*2+j)*4),j%2?'#ff9529':'#fffdf2',v*.85)
  }
 }
 function orbit(t){
  const rx=w*.426,ry=h*.37
  for(let k=0;k<4;k++){
   const c=k%2?a:b
   const pos=p=>[w*.5+rx*(1+k*.036)*cos(turn*p),h*.495+ry*(1+k*.036)*sin(turn*p)+sin(p*turn*3+t*.37+k*3)*k*6*u]
   line(pos,0,1,c,.18,1.3*u)
   const f=t*.08*(k%2?-1:1)+k*.312
   line(pos,f-.05,f,c,.85,2*u)
   star(...pos(f),11*u,c,1)
  }
 }
 function fireworks(t){
  for(let k=0;k<4;k++){
   const p=(t*.16+k*.26)%1
   const x=w*(.58+k*.116),y=h*(.18+(k%2)*.21)
   const len=(75+k*23)*u*ease(p*1.35)
   for(let j=0;j<36;j++){
    const d=j*turn/36,s=len*(j%2?1:.72),col=j%4<2?'#fffed7':(k%2?b:'#2dc4ee')
    const dx=cos(d)*s,dy=sin(d)*s+77*u*p*p
    stroke(x+dx*.7,y+dy*.7,x+dx,y+dy,col,(1-p)*.93,2.8*u)
    star(x+dx,y+dy,4*u,col,(1-p)**.65)
   }
  }
 }
 function draw(t,geometry){
  ctx.clearRect(0,0,w,h);ctx.save()
  if(night)ctx.globalCompositeOperation='source-over'
  if(cinematic)prismChapter(ctx,scene,w,h,t,u,geometry||lensBox(art))
  else if(scene===0||scene===5)wing(t,scene===5)
  if(scene===1&&!cinematic)networks(t)
  if(scene===2)fracture(t)
  if(scene===3)focusRays(t)
  if(scene===4)orbit(t)
  if(scene===5&&!cinematic)fireworks(t)
  for(const [x,y,k,q,m,v,r] of cloud){
   const X=x*w+u*24*cos(t*.6+k*17),Y=((y-t*.019*(.54+q))%1+1)%1*h
   const sparkle=(.5+.5*cos(v*22+t*(r+1.3)))**3
   const c=m<.48?a:m<.77?b:'#ffffff'
   if(v<.23)star(X,Y,u*(2+8*sparkle),c,.05+.92*sparkle)
   else dot(X,Y,(1+q*2)*u,c,.13+sparkle*.78)
  }
  ctx.restore()
 }
 let hold=still?3300:null
 function frame(now){
  if(closed||still)return
  if(!document.hidden&&now-last>(now-clock<2000?14:33)){draw((now-clock)/1000);last=now}
  raf=requestAnimationFrame(frame)
 }
 const ready=()=>{if(!closed&&still)draw(hold/1000)}
 if(cinematic&&art&&!art.complete)art.addEventListener('load',ready,{once:true})
 size();window.addEventListener('resize',size)
 if(!still)raf=requestAnimationFrame(frame)
 const off=()=>{closed=true;cancelAnimationFrame(raf);window.removeEventListener('resize',size);art?.removeEventListener('load',ready)}
 off.pause=flag=>{
  if(still===flag||closed)return
  still=flag
  if(flag){hold=Math.max(0,(last<0?performance.now():last)-clock);cancelAnimationFrame(raf)}
  else{clock=performance.now()-hold;last=-120;raf=requestAnimationFrame(frame)}
 }
 return off
}

return paintChapter
})()
function map(canvas,hub,still){
 const c=canvas.getContext('2d')
 let start=performance.now(),hold=still?3300:0
 let width,height,scale,raf,last=-100
 function size(){
   width=canvas.clientWidth;height=canvas.clientHeight
   scale=Math.min(devicePixelRatio||1,1.7,2350/Math.max(1,width,height))
   canvas.width=width*scale;canvas.height=height*scale;c.setTransform(scale,0,0,scale,0,0)
   draw(performance.now())
 }
 function draw(now){
   c.clearRect(0,0,width,height)
   prismMap(c,hub.getBoundingClientRect(),still?hold/1000:(now-start)/1000,Math.max(.55,Math.min(width/1390,height/780)),false)
 }
 function tick(t){
   if(!document.hidden&&t-last>=32){draw(t);last=t}
   raf=requestAnimationFrame(tick)
 }
 const sync=()=>draw(performance.now())
 size();window.addEventListener('resize',size)
 if(!still)raf=requestAnimationFrame(tick)
 else document.addEventListener('scroll',sync,true)
 const off=()=>{window.removeEventListener('resize',size);document.removeEventListener('scroll',sync,true);cancelAnimationFrame(raf)}
 off.pause=flag=>{
   if(still===flag)return
   still=flag
   if(still){hold=Math.max(0,(last<0?performance.now():last)-start);cancelAnimationFrame(raf);document.addEventListener('scroll',sync,true)}
   else{document.removeEventListener('scroll',sync,true);start=performance.now()-hold;last=-120;raf=requestAnimationFrame(tick)}
 }
 return off
}
return {map,chapter}
})()
