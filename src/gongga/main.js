import { setReadingContext } from '../reading.js';
import './style.css';
import { mountNavigation } from '../navigation.js';
mountNavigation();
setReadingContext('gongga');
import { decodeTerrain, VIEWS, sampleTerrain, terrainColor, stationName, distanceText, marginText, centreReading, profileFrame } from './model.js';

const $ = s => document.querySelector(s);
const base = '/gongga/';
let meta, current, terrain, sequence = 0, showHidden = false;
const cache = new Map();
const errors = [];

async function checkedFetch(name, hash) {
  const response = await fetch(base + name);
  if (!response.ok) throw Error(`${name} 读取失败 (${response.status})`);
  const bytes = await response.arrayBuffer();
  if (hash) {
    const digest = [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(n=>n.toString(16).padStart(2,'0')).join('');
    if (digest !== hash) throw Error(`${name} 校验和不符，请重新构建本地资源`);
  }
  return bytes;
}

async function load(station) {
  if (!cache.has(station.offset_m)) {
    const pending = Promise.all([
      checkedFetch(station.detail_file, station.detail_sha256).then(b=>JSON.parse(new TextDecoder().decode(b))),
      checkedFetch(station.terrain_file, station.terrain_sha256).then(async b=>{
        const stream = new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'));
        return decodeTerrain(await new Response(stream).arrayBuffer());
      }),
    ]);
    cache.set(station.offset_m,pending);
    pending.catch(()=>cache.delete(station.offset_m));
  }
  return cache.get(station.offset_m);
}

async function select(offset) {
  if (!meta) return;
  const station = meta.stations.find(s=>s.offset_m === Number(offset));
  if (!station) return;
  const ticket = ++sequence;
  $('#station').value = station.offset_m;
  $('#status').textContent = `正在读取 ${stationName(station.offset_m)}…`;
  try {
    const [s,t] = await load(station);
    if (ticket !== sequence) return;
    current = s; terrain = t;
    $('#position').textContent = stationName(s.offset_m);
    $('#station').setAttribute('aria-valuetext',stationName(s.offset_m));
    document.querySelectorAll('[data-offset]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.offset)===s.offset_m)));
    $('#west').disabled = s.offset_m === -300; $('#east').disabled = s.offset_m === 450;
    $('#status').textContent = `地表 ${s.ground_m.toFixed(1)} m · 方位 ${s.azimuth_deg.toFixed(3)}°`;
    $('#margin').textContent = marginText(s.foreground_margin_deg);
    $('#control-distance').textContent = distanceText(s.control_distance_m);
    $('#relief').textContent = `${(s.distance_m/1000).toFixed(2)} km / ${s.height_difference_m.toFixed(0)} m`;
    const {exposedMinutes}=centreReading(s);
    $('#surface-margin').textContent = exposedMinutes>0 ? `${exposedMinutes.toFixed(2)}′` : '0′ · 被挡';
    const near=s.control_distance_m<1000;
    $('#occlusion-notice').hidden = !(near && s.control_elevation_deg > 9);
    $('#explanation').textContent = near
      ? `眼前近坡挡住中心山体。坡面升至 ${s.control_elevation_deg.toFixed(2)}°，超出共同视场上沿 9°（中心放大上沿 8°）；满屏坡色就是眼前地形。`
      : exposedMinutes>0
        ? `远脊上方，中心山体轮廓露出 ${exposedMinutes.toFixed(2)}′。这是地形表面，峰高点的角差另算。`
        : '中心山体轮廓被前山挡住。空心菱形和透视虚线只标方向，不是露出的山。';
    $('#angle-caption').textContent = `绿前景 ${s.control_elevation_deg.toFixed(2)}° / 橙峰高点 ${s.summit_elevation_deg.toFixed(2)}°；灰带为共同视场 5–9°，中心放大为 6–8°。`;
    $('#picked').textContent = '点山景量取该方向第一表面（采样）；挡山读数取目标方向的最大仰角前景坡，距离可不同。';
    drawAll();
  } catch (error) {
    if (ticket !== sequence) return;
    errors.push(error.message);
    $('#status').textContent = `读取失败：${error.message}。可重试站位按钮。`;
    if (current) $('#station').value = current.offset_m;
  }
}

function prepare(canvas) {
  const rect = canvas.getBoundingClientRect();
  const ratio = Math.min(devicePixelRatio || 1,2);
  canvas.width = Math.round(rect.width * ratio); canvas.height = Math.round(rect.height * ratio);
  const ctx = canvas.getContext('2d');
  ctx.setTransform(ratio,0,0,ratio,0,0);
  return { ctx, w:canvas.width/ratio, h:canvas.height/ratio, ratio };
}

function drawView(canvas, view) {
  const {ctx,w,h,ratio} = prepare(canvas);
  const W=canvas.width,H=canvas.height, pixels=new Uint8ClampedArray(W*H*4);
  for (let i=0;i<pixels.length;i+=4) { pixels[i]=215;pixels[i+1]=225;pixels[i+2]=229;pixels[i+3]=255; }
  for (let x=0;x<W;x++) {
    const az = view.left + (x+.5)/W*(view.right-view.left);
    const c=Math.round((az+4)/8*(terrain.columns-1));
    let previous=terrain.low;
    for (let j=terrain.indices[c];j<terrain.indices[c+1];j++) {
      const top=terrain.low+terrain.tops[j]*terrain.quantum;
      const y0=Math.max(0,Math.ceil((view.top-top)/(view.top-view.bottom)*H));
      const y1=Math.min(H,Math.ceil((view.top-previous)/(view.top-view.bottom)*H));
      if(y1>y0) {
        const rgb=terrainColor(terrain.distances[j],terrain.lights[j],terrain.mass[j]);
        for(let y=y0;y<y1;y++) { const i=(y*W+x)*4;pixels[i]=rgb[0];pixels[i+1]=rgb[1];pixels[i+2]=rgb[2]; }
      }
      previous=top;
    }
  }
  ctx.putImageData(new ImageData(pixels,W,H),0,0);
  const X=az=>(az-view.left)/(view.right-view.left)*w;
  const Y=el=>(view.top-el)/(view.top-view.bottom)*h;
  ctx.font='13px system-ui';ctx.lineWidth=1.5;
  if (showHidden) {
    ctx.strokeStyle='#315d71';ctx.setLineDash([5,5]);ctx.beginPath();
    current.contours.forEach((c,i)=>{const x=X(c[0]),y=Y(c[2]);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.stroke();ctx.setLineDash([]);
  }
  // The adopted point is independent of all DSM surface fills.
  const px=X(0),py=Y(current.summit_elevation_deg), visible=current.strict_margin_deg>0;
  ctx.save();ctx.translate(px,py);ctx.strokeStyle=visible?'#a34d1d':'#f2d2af';ctx.fillStyle='#f9f3e9';ctx.lineWidth=2;
  if(!visible)ctx.setLineDash([4,3]);const radius=visible?7:9;
  ctx.beginPath();ctx.moveTo(0,-radius);ctx.lineTo(radius,0);ctx.lineTo(0,radius);ctx.lineTo(-radius,0);ctx.closePath();ctx.stroke();ctx.restore();
  const cy=Y(current.control_elevation_deg);
  ctx.strokeStyle='#275e49';ctx.fillStyle='#275e49';ctx.lineWidth=2;
  if(cy>=12 && cy<h-30) {ctx.beginPath();ctx.arc(px,cy,4,0,Math.PI*2);ctx.fill();}
  else if(cy<12) {
    ctx.beginPath();ctx.moveTo(px-6,16);ctx.lineTo(px,7);ctx.lineTo(px+6,16);ctx.strokeStyle='#ecf3eb';ctx.lineWidth=5;ctx.stroke();ctx.strokeStyle='#275e49';ctx.lineWidth=2;ctx.stroke();
    if(canvas.id==='view') {
      const label=`${current.control_distance_m<1000?'眼前近坡':'控制前景'}延伸至 ${current.control_elevation_deg.toFixed(1)}° ↑`;
      const width=ctx.measureText(label).width;ctx.fillStyle='rgba(239,244,242,.94)';ctx.fillRect(9,9,width+18,27);ctx.fillStyle='#263c3b';ctx.fillText(label,18,28);
    }
  }
  if(canvas.id==='view') {
    ctx.strokeStyle='rgba(255,255,255,.9)';ctx.lineWidth=1.5;ctx.setLineDash([5,4]);
    ctx.strokeRect(X(-1),Y(8),X(1)-X(-1),Y(6)-Y(8));ctx.setLineDash([]);
  }
  // Angular scale bars; never imply metres or a perspective camera.
  const scale=canvas.id==='view'?1:.25, bar=scale/(view.right-view.left)*w;
  ctx.fillStyle='rgba(239,244,242,.94)';ctx.fillRect(9,h-43,bar+26,34);
  ctx.strokeStyle='#263c3b';ctx.fillStyle='#263c3b';ctx.lineWidth=2;
  ctx.beginPath();ctx.moveTo(18,h-18);ctx.lineTo(18+bar,h-18);ctx.moveTo(18,h-22);ctx.lineTo(18,h-14);ctx.moveTo(18+bar,h-22);ctx.lineTo(18+bar,h-14);ctx.stroke();ctx.fillText(`${scale}°`,18,h-27);
  canvas.setAttribute('aria-label',`${stationName(current.offset_m)} ${canvas.id==='view'?'8度乘4度山景':'2度乘2度放大山景'}，${centreReading(current).exposedMinutes>0?'中心表面轮廓露出':'中心表面轮廓被挡'}，控制地形距离 ${distanceText(current.control_distance_m)}`);
}

function drawCurve() {
  const {ctx,w,h}=prepare($('#curve'));
  ctx.fillStyle='#e5ebe7';ctx.fillRect(0,0,w,h);ctx.font='12px system-ui';
  const left=47,right=w-16,top=24,bottom=h-24,split=top+(bottom-top)*.6;
  const X=n=>left+(n+300)/750*(right-left);
  const bands=[{y0:top,y1:split-16,min:-40,max:30,title:'角分 · 零附近放大，越界值留在边缘'}, {y0:split+16,y1:bottom,min:-2700,max:30,title:'角分 · 全范围'}];
  for(const b of bands) {
    const Y=n=>b.y1-(Math.min(b.max,Math.max(b.min,n))-b.min)/(b.max-b.min)*(b.y1-b.y0);
    ctx.fillStyle='#334e46';ctx.fillText(b.title,left,b.y0-9);
    ctx.strokeStyle='#aabcb2';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,Y(0));ctx.lineTo(right,Y(0));ctx.stroke();ctx.fillText('0',18,Y(0)+4);ctx.fillText(String(b.min),5,b.y1+3);
    ctx.strokeStyle='#386f59';ctx.lineWidth=2;ctx.beginPath();meta.stations.forEach((s,i)=>{const x=X(s.offset_m),y=Y(s.foreground_margin_deg*60);i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();
    for(const s of meta.stations) { const v=s.foreground_margin_deg*60,x=X(s.offset_m),y=Y(v);ctx.fillStyle=v>=0?'#386f59':'#9a582d';ctx.beginPath();ctx.arc(x,y,2.2,0,Math.PI*2);ctx.fill();if(v<b.min||v>b.max){ctx.beginPath();ctx.moveTo(x-3,y-3);ctx.lineTo(x,y+3);ctx.lineTo(x+3,y-3);ctx.strokeStyle=ctx.fillStyle;ctx.stroke();} }
    const x=X(current.offset_m),y=Y(current.foreground_margin_deg*60);ctx.fillStyle='#a34d1d';ctx.beginPath();ctx.arc(x,y,5,0,Math.PI*2);ctx.fill();
  }
  ctx.fillStyle='#334e46';ctx.fillText('−300 m',left,bottom+19);ctx.fillText('A',X(0)-3,bottom+19);ctx.fillText('B',X(300)-3,bottom+19);ctx.fillText('+450',right-32,bottom+19);
}

function drawProfile() {
  const {ctx,w,h}=prepare($('#profile'));
  ctx.fillStyle='#e5ebe7';ctx.fillRect(0,0,w,h);ctx.font='11px system-ui';
  const left=49,right=w-12,top=26,bottom=h-26;
  const {near,maxD,data,minZ,maxZ,sight}=profileFrame(current);
  const X=d=>left+d/maxD*(right-left),Y=z=>bottom-(z-minZ)/(maxZ-minZ)*(bottom-top);
  // Each pixel covers different metric distances on the two axes. Report that ratio.
  const exaggeration=(maxD/(right-left))/((maxZ-minZ)/(bottom-top));
  const scaleText=exaggeration>=1 ? `纵向夸张 ×${exaggeration.toFixed(3)}` : `纵向压缩 ×${(1/exaggeration).toFixed(3)}`;
  ctx.fillStyle='#334e46';ctx.fillText(near?'近坡 · 前 200 m':'全程 · 0–55 km',left,15);
  ctx.textAlign='right';ctx.fillText(`${maxZ} m`,left-6,top+4);ctx.fillText(`${minZ}`,left-6,bottom+3);ctx.textAlign='left';
  // Clip the entire terrain polygon as well as rays and markers, before painting any data.
  ctx.save();ctx.beginPath();ctx.rect(left,top,right-left,bottom-top);ctx.clip();
  ctx.fillStyle='#9eaea0';ctx.beginPath();ctx.moveTo(X(0),bottom);
  for(const [d,z] of data)ctx.lineTo(X(d),Y(z));
  ctx.lineTo(X(data.at(-1)[0]),bottom);ctx.closePath();ctx.fill();
  ctx.strokeStyle='#647e69';ctx.lineWidth=1.2;ctx.beginPath();
  data.forEach(([d,z],i)=>i?ctx.lineTo(X(d),Y(z)):ctx.moveTo(X(d),Y(z)));ctx.stroke();
  ctx.strokeStyle='#a34d1d';ctx.lineWidth=1.5;ctx.setLineDash([5,4]);ctx.beginPath();
  for(let i=0;i<=100;i++){const d=maxD*i/100;i?ctx.lineTo(X(d),Y(sight(d))):ctx.moveTo(X(d),Y(sight(d)));}
  ctx.stroke();ctx.setLineDash([]);
  ctx.fillStyle='#275e49';ctx.beginPath();ctx.arc(X(current.control_distance_m),Y(current.control_ground_m),4,0,Math.PI*2);ctx.fill();
  ctx.fillStyle='#a34d1d';ctx.beginPath();ctx.arc(X(0),Y(current.ground_m+2),3,0,Math.PI*2);ctx.fill();ctx.restore();
  ctx.strokeStyle='#aabcb2';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,top);ctx.lineTo(left,bottom);ctx.lineTo(right,bottom);ctx.stroke();
  ctx.fillStyle='#334e46';ctx.fillText('你 · 0',left,bottom+18);ctx.textAlign='right';ctx.fillText(near?'200 m':'55 km',right,bottom+18);ctx.textAlign='left';
  $('#profile-caption').textContent=`绿点：${distanceText(current.control_distance_m)} 的最大仰角前景坡；橙虚线：峰高点射线。${scaleText}，距离与高程不同标度。`;
  $('#profile').setAttribute('aria-label',`${stationName(current.offset_m)}，${near?'前200米':'0至55公里'}剖面，高程${minZ}至${maxZ}米，${scaleText}`);
  return {near,maxD,minZ,maxZ,exaggeration,plot:{left,right,top,bottom},sampleMin:Math.min(...data.map(p=>p[1])),sampleMax:Math.max(...data.map(p=>p[1]))};
}

function drawAngle() {
  const {ctx,w,h}=prepare($('#angle'));
  ctx.fillStyle='#e5ebe7';ctx.fillRect(0,0,w,h);ctx.font='11px system-ui';
  const ox=25,oy=h-24,r=Math.min(w-70,h-32);
  if(r<=0) return;
  const point=(a,length=r)=>[ox+length*Math.cos(a*Math.PI/180),oy-length*Math.sin(a*Math.PI/180)];
  const ray=(a,color,dashed=false)=>{const [x,y]=point(a);ctx.strokeStyle=color;ctx.lineWidth=2;ctx.setLineDash(dashed?[4,3]:[]);ctx.beginPath();ctx.moveTo(ox,oy);ctx.lineTo(x,y);ctx.stroke();ctx.setLineDash([]);};
  ctx.fillStyle='#b6c8cf';ctx.beginPath();ctx.moveTo(ox,oy);ctx.arc(ox,oy,r,-9*Math.PI/180,-5*Math.PI/180);ctx.closePath();ctx.fill();
  ctx.strokeStyle='#99aaa3';ctx.lineWidth=1;ctx.beginPath();ctx.arc(ox,oy,r,-Math.PI/3,0);ctx.stroke();
  for(const a of [0,30,60]){const [x,y]=point(a);ctx.fillStyle='#526264';ctx.fillText(`${a}°`,x+4,y+4);}
  ray(current.summit_elevation_deg,'#a34d1d',true);ray(current.control_elevation_deg,'#275e49');
  const [x,y]=point(current.control_elevation_deg);ctx.fillStyle='#275e49';ctx.beginPath();ctx.arc(x,y,3,0,Math.PI*2);ctx.fill();
  ctx.fillStyle='#334e46';ctx.fillText('你',9,h-7);ctx.fillText('仰角尺 · 0–60°',w-116,16);
}

let profileDiagnostics;
function drawAll(){if(!current)return;for(const [id,view] of [['view',VIEWS.overview],['detail',VIEWS.detail]]){if($('#'+id).clientWidth)drawView($('#'+id),view);}drawCurve();profileDiagnostics=drawProfile();drawAngle();}

for(const [id,detail] of [['overview-tab',false],['detail-tab',true]]) $('#'+id).addEventListener('click',()=>{
  $('.scenes').classList.toggle('detail-active',detail);
  $('#overview-tab').setAttribute('aria-pressed',String(!detail));$('#detail-tab').setAttribute('aria-pressed',String(detail));drawAll();
});

for(const [id,view] of [['view',VIEWS.overview],['detail',VIEWS.detail]]) $('#'+id).addEventListener('pointerdown',event=>{
  if(!current)return;const rect=event.currentTarget.getBoundingClientRect();
  const az=view.left+(event.clientX-rect.left)/rect.width*(view.right-view.left),el=view.top-(event.clientY-rect.top)/rect.height*(view.top-view.bottom);
  const sample=sampleTerrain(terrain,az,el);
  $('#picked').textContent=`相对方位 ${az.toFixed(2)}°，仰角 ${el.toFixed(2)}°：${sample?`第一表面（采样） · ${sample.mass?'目标圆内 DSM':'前景 / 其他 DSM'}，距你 ${distanceText(sample.distance)}`:'这里没有地形表面（天空）'}。挡山读数取目标方向的最大仰角前景坡，距离可不同。`;
});
$('#return-window').addEventListener('click', () => { select(175); $('#station').focus({preventScroll:true}); });
$('#station').addEventListener('input',e=>select(Number(e.target.value)));
$('#west').addEventListener('click',()=>select(Math.max(-300,Number($('#station').value)-25)));
$('#east').addEventListener('click',()=>select(Math.min(450,Number($('#station').value)+25)));
document.querySelectorAll('[data-offset]').forEach(button=>button.addEventListener('click',()=>select(Number(button.dataset.offset))));
$('#hidden').addEventListener('change',e=>{showHidden=e.target.checked;drawAll();});
new ResizeObserver(()=>drawAll()).observe($('.scenes'));
$('#curve').addEventListener('pointerdown',e=>{const r=e.currentTarget.getBoundingClientRect();const x=e.clientX-r.left;const d=-300+(x-47)/(r.width-63)*750;select(Math.max(-300,Math.min(450,Math.round(d/25)*25)));});

try {
  meta=JSON.parse(new TextDecoder().decode(await checkedFetch('scene.json')));
  const definition=document.createElement('p');definition.textContent=`源数据固定为 ${meta.sources.length} 张 COG；校验清单 SHA-256：${meta.source_manifest_sha256}。所有生成入口均与已提交的 URL / SHA-256 清单比对，不匹配会拒绝运行。`;
  $('#source-details').append(definition);
  for(const source of meta.sources) {const p=document.createElement('p'),a=document.createElement('a');a.href=source.url;a.textContent=source.url;a.target='_blank';a.rel='noreferrer';p.append(a,document.createElement('br'),`SHA-256 ${source.sha256}`);$('#source-details').append(p);}
  await select(0);
  window.gongga = {
    snapshot:()=> current ? { offset:current.offset_m,position:[current.lon,current.lat],ground:current.ground_m,margin:current.foreground_margin_deg,controlDistance:current.control_distance_m,controlElevation:current.control_elevation_deg,point:current.summit_elevation_deg,centre:current.contours[512],views:VIEWS,hidden:showHidden,profile:profileDiagnostics,reading:centreReading(current),errors:[...errors] } : null,
    sample:(az,el)=>sampleTerrain(terrain,az,el),
  };
} catch(error){errors.push(error.message);$('#status').textContent=`无法载入场景：${error.message}`;}
