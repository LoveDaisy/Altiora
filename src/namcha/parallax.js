import { decode, pick, angleY } from './model.js';
import { imageFor } from './render.js';
import { loadSurface } from '../../public/namcha-track/load.mjs';
import { loadParallaxMetadata } from './parallax-metadata.js';

const nf=(n,d=2)=>Number(n).toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d});
const distance=n=>n==null?'未找到命中':n<1000?`${nf(n,1)} m`:`${nf(n/1000,2)} km`;
const near='near_front_A10',far='far_front_B10';
const stationName=s=>s.kind==='hypothetical_raised_eye'?'假想 · A 原地抬眼':s.id==='s00'?'A · S00':s.id==='s12'?'B · S12':s.id.toUpperCase();

export function mountParallax(){
 const root=document.querySelector('#track-experiment'),$=s=>root.querySelector(s);
 root.innerHTML=`<div class="track-scene-line"><h2>同一近坡，正从远坡前滑过</h2><span id="track-frame">等待核验眼位清单…</span></div>
 <div class="track-load" role="status"><span id="track-load-status">正在加载计算帧…</span><button id="track-retry" hidden>重试眼位清单</button></div>
 <div id="track-stage"><canvas id="track-mountain" tabindex="0" aria-label="有限眼位山景，点击取近似代表样点"></canvas><svg id="track-overlay" aria-hidden="true"></svg></div>
 <div class="track-tools"><span>等角柱面 · 横纵同尺度 · 水平60°</span><div class="track-tool-buttons"><button id="track-ray-button" aria-pressed="false">右10°射线</button><button id="track-marks" aria-pressed="true">净看山景</button></div></div>
 <div id="track-legend" aria-live="polite"></div>
 <div class="track-control-line"><label for="track-distance">距 A <output id="track-distance-label">—</output></label><span id="track-path-kind">等待已核验的眼位清单</span></div>
 <div class="track-range-row"><button id="track-prev" aria-label="前一站" disabled>← 前站</button><div class="track-range"><input id="track-distance" type="range" min="0" max="1" step="any" value="0" aria-label="距A实际米数，吸附已计算站点" disabled><div id="track-ticks" aria-hidden="true"></div></div><button id="track-next" aria-label="后一站" disabled>后站 →</button></div>
 <div class="track-actions"><div id="track-stations" role="group" aria-label="关键眼位"></div><button id="track-hold" aria-pressed="false" disabled>按住看 A</button></div>
 <p id="track-compare-prompt" class="track-comparison">选 B，再按住看 A；松开回到所选站。各站瞄准同一目标，眼高和朝向随站位改变。</p>
 <div data-reading-context></div>
 <p id="track-pick-note">点击坡面，查看绘图区间上沿的代表样点；不是精确点击交点。</p>
 <details id="track-depth"><summary>为什么天际线已到远山，低一度仍撞近坡？</summary><div id="track-depth-readings"></div><p>细线取各站自身朝向右10°：天际线找该方位最高方向的控制地形；9° / 10°射线找各自首次命中，不能把天际线距离套给整列。固定远坡点则有自己的地理坐标，并非每站重选右10°点。</p><label class="track-ray-toggle"><input id="track-rays" type="checkbox"> 在山景中标出右10°列及9° / 10°方向</label><p id="track-ray-status" role="status"></p><div id="track-geometry"></div></details>
 <details id="track-control"><summary>另一个问题：A不移动，只把眼睛抬高呢？</summary><p>保持 A 的经纬度与朝向，把眼睛抬到 B 的绝对高程 1378.56 m；相对 A 地面为 17.24 m。这是独立假想，不是路径第14站，不能分摊视差、眼高和转向的贡献百分比。</p><button id="track-raised">查看 A 原地抬眼</button><button id="track-resume">回到所选路径站</button><p id="track-control-note"></p></details>
 <p class="track-boundary">13幅离散地形计算帧，无插值、连续临界或可走路线。通 / 挡取有限通视检查；示意雪色与光照，非现场。</p>`;
 document.querySelector('#track-method').innerHTML=`<h2>数据与方法 · 这87米改变了什么？</h2>
 <div class="method-grid"><article><h3>近坡让开，端点几乎未动</h3><p>A→B 球面距离87.34米，瞄准同一个7354.9米表面代理。端点仰角只从10.198°变成10.156°；同一近坡点却从右10° / 仰角14.17°移到右26.13° / 仰角5.89°。近坡仍在，并没有整片消失。</p><p>橙菱形与红实点 / 红叉分别是两个固定地理点的方向投影。红实点表示远坡点通过有限通视，红叉表示被挡；标记本身不证明表面看得见。空心浅色圆是代理端点，尚未确认真实主峰。</p></article>
 <article><h3>每一站都带着自己的条件</h3><p>路径13站各取当地DSM地面+2米，绝对眼高1363.32→1378.56米；不是等高平移。为瞄准同一代理，真北方位274.16734°→274.29257°，共转0.12523°。右10°列随这个朝向变，固定点坐标不变。</p><p>S05 / S06只把已计算的挡 / 通两站夹住，不证明连续临界。S05眼高从2米改为3米会提前通视；S06在1 / 2 / 3米下均通过有限检查。这些设定敏感性不是现场误差范围。六眼位模式中的九点+1米检验不适用于本路径。</p></article>
 <article><h3>画面、精算与真实地形</h3><p>复用GLO-30约30米DSM及既有NMC1派生缓冲。画面0.05°角列、0.012°量化，近段2米 / 远段40米等径向取样；点击返回区间上沿圆整代表点，不是点击交点，不能覆盖固定点的通视结论。</p><p>精算采用球体R=6371008.8米，无折射、像元中心双线性；通视纳入全线格线与密集末米，目标端微米级净空不构成现场余量。独立球体笛卡尔 / WGS84 ECEF链逐站核对28组分类，仍共用DSM。</p></article></div>
 <details><summary>地表来源、许可与复核入口</summary><p>眼位 / 近坡涉及FLM5 SRTM30，远坡FLM7 SRTM30plus，代理端点FLM3 ASTER，均有EDM2外部填补。原生GLO格网不等于当地实测。约30米DSM可能含植被与建筑；未验证现场地形、站立条件、可达性、天气或折射，未用第二DEM闭合误差。</p><p>独立WGS84把正高近似作椭球高，未作geoid转换。近段取样扰动的一致性不证明远脊或连续极值；没有连续全域相交证明。13站+单独抬眼对照均按需载入、校验压缩字节SHA256，不变形或混合相邻帧。</p><p>Produced using Copernicus WorldDEM-30 © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved. <a href="/namcha/NOTICE.txt">许可与署名</a>。本地离线，无第三方运行请求。</p><p>数据：<a href="/namcha-track/track.json">有限眼位清单</a>；仓库方法 <code>research/namcha-track/FORMAT.md</code>、<code>research/namcha-track/README.md</code>。轻量复核 <code>python3 research/namcha-track/verify.py</code>、<code>node research/namcha-track/verify_buffers.mjs</code>；交互复测 <code>node scripts/namcha/verify_parallax.mjs --out /外部证据目录</code>。</p></details>`;
 let data,metadataPromise,enabled=false,pathIndex=0,raised=false,holding=false,displayed=null,pending=null,error=null,serial=0,controller,marks=true,selected=null;
 const cache=new Map();
 const desired=()=>data?(holding?data.stations[0]:raised?data.controls[0]:data.stations[pathIndex]):null;
 const state=()=>({ready:!!displayed,enabled,pathIndex,raised,holding,pending,error,marks,selected,displayed:displayed?.station??null,requested:desired()?.id??null,rays:$('#track-rays').checked,cache:[...cache.keys()]});
 window.namchaParallax={snapshot:state,choose:id=>{if(!data)return;const i=data.stations.findIndex(s=>s.id===id);if(i>=0)select(i);else if(id===data.controls[0].id){raised=true;holding=false;requestFrame();}}};
 async function metadata(){
  if(data)return data;
  if(!metadataPromise)metadataPromise=loadParallaxMetadata().catch(e=>{metadataPromise=null;throw e;});
  return metadataPromise;
 }
 function publishMetadata(value){
  data=value;
  $('#track-distance').max=data.stations.at(-1).distance_from_A_m;
  $('#track-ticks').innerHTML=data.stations.map(s=>`<i style="left:${100*s.distance_from_A_m/data.stations.at(-1).distance_from_A_m}%"></i>`).join('');
  $('#track-stations').innerHTML=['s00','s05','s06','s12'].map(id=>{const s=data.stations.find(s=>s.id===id);return `<button data-station="${s.id}">${stationName(s)}${s.id==='s12'?' · 与A比较':''}</button>`;}).join('');
 }
 function updateControls(){
  root.querySelectorAll('#track-distance,#track-prev,#track-next,#track-hold,#track-raised,#track-resume').forEach(el=>el.disabled=!data);
  $('#track-retry').textContent=data?'重试所选帧':'重试眼位清单';
  if(!data){$('#track-frame').textContent=error?'眼位清单未能打开，尚未显示站位':'正在核验眼位清单…';$('#track-load-status').textContent=error?`数据未能打开：${error}`:'正在加载眼位清单…';$('#track-retry').hidden=!error;return;}const s=data.stations[pathIndex],wanted=desired();
  $('#track-distance').value=s.distance_from_A_m;
  $('#track-distance').setAttribute('aria-valuetext',`${stationName(s)}，距A ${nf(s.distance_from_A_m)}米${raised?'；当前为独立抬眼对照':''}`);
  $('#track-distance-label').textContent=`${nf(s.distance_from_A_m)} m`;
  $('#track-prev').disabled=pathIndex===0;$('#track-next').disabled=pathIndex===12;
  root.querySelectorAll('[data-station]').forEach(b=>b.setAttribute('aria-pressed',String(!raised&&!holding&&b.dataset.station===s.id)));
  $('#track-path-kind').textContent=holding?'临时看A · 滑杆保留路径选择':raised?'独立假想 · 滑杆保留路径选择':'13个有限眼位 · 各自地面 +2 m';
  $('#track-hold').setAttribute('aria-pressed',String(holding));
  $('#track-raised').setAttribute('aria-pressed',String(raised));
  $('#track-load-status').textContent=error?`未能打开${wanted?stationName(wanted):'数据'}：${error}。${displayed?'仍显示上方标明的旧帧。':''}`:pending?`正在打开 ${stationName(wanted)}…${displayed?' 画面与读数仍为上方已显示帧。':''}`:'';
  $('#track-retry').hidden=!error;
  $('#track-stage').setAttribute('aria-busy',String(!!pending));
 }
 async function requestFrame(){
  const token=++serial;controller?.abort();error=null;updateControls();
  try{
   const value=await metadata();if(token!==serial||!enabled)return;
   if(!data)publishMetadata(value);
   const station=desired();pending=station.id;updateControls();
   let entry=cache.get(station.id);
   if(!entry){controller=new AbortController();const surface=await loadSurface(station,decode,{signal:controller.signal});if(token!==serial||!enabled)return;entry={station,surface,image:imageFor(surface)};cache.set(station.id,entry);}
   if(token!==serial||!enabled||station.id!==desired().id)return;
   // Commit a whole frame: geometry, identity and all readouts advance together.
   displayed=entry;pending=null;selected=null;render();updateControls();
  }catch(e){if(token!==serial||!enabled)return;pending=null;error=e.message;updateControls();}
 }
 function select(i){if(!data)return;pathIndex=Math.max(0,Math.min(12,i));raised=false;holding=false;requestFrame();}
 function render(){
  if(!displayed)return;const s=displayed.station,n=s.points[near],f=s.points[far];
  $('#track-compare-prompt').textContent = (holding
    ? '正在按住看A；松开回到所选站。' : s.id === 's12'
    ? '现在是B：按住看A，松开回到B；留意右侧同一近坡点的位置。'
    : '选B，再按住看A；松开回到所选站。') + '各站瞄准同一目标，眼高和朝向随站位改变。';
  $('#track-frame').textContent=`${stationName(s)} · ${s.kind==='hypothetical_raised_eye'?'非路径站':`距A ${nf(s.distance_from_A_m)} m`}`;
  $('#track-legend').innerHTML=`<span class="track-near">◆ 同一近坡点</span><span class="track-far">${f.los.visible?'●':'×'} 同一远坡点 · ${f.los.visible?'有限检查通':'被挡方向'}</span><span>○ 表面代理端点</span>`;
  $('#track-legend').hidden=!marks;
  $('#track-depth-readings').innerHTML=`<h3>${stationName(s)} · 自身朝向右10°</h3><dl><div><dt>天际线控制地形</dt><dd>${distance(s.relative10.distance_m)} <small>/ 仰角 ${nf(s.relative10.angle_deg,4)}°</small></dd></div><div><dt>仰角9°首次命中</dt><dd>${distance(s.first_hits['9']?.distance_m)}</dd></div><div><dt>仰角10°首次命中</dt><dd>${distance(s.first_hits['10']?.distance_m)}</dd></div></dl><p>${s.id==='s06'?'远脊已控制天际线，但9°方向仍先撞约161米近坡；10°方向才到约25.22公里远坡。':'距离来自指定方向精算，不是点击代表点或整列统一深度。'}</p>`;
  $('#track-geometry').innerHTML=`<p>当前眼位 ${nf(s.lon,8)}°E / ${nf(s.lat,8)}°N；眼睛绝对高程 ${nf(s.eye_absolute_m)} m；地面 ${nf(s.ground_m,3)} m，眼高 +${nf(s.eye_m,3)} m。朝向 ${nf(s.azimuth_deg,5)}°；相对A转向 +${nf(s.heading_change_from_A_deg,5)}°。</p><p>固定近点 ${nf(data.targets[near].lon,8)}°E / ${nf(data.targets[near].lat,8)}°N，${nf(data.targets[near].height_m,3)} m；当前相对方位 +${nf(n.relative_deg)}° / 仰角 ${nf(n.elevation_deg)}°，距眼 ${distance(n.distance_m)}，${n.los.visible?'有限检查通':'挡'}。</p><p>固定远点 ${nf(data.targets[far].lon,8)}°E / ${nf(data.targets[far].lat,8)}°N，${nf(data.targets[far].height_m,3)} m；当前相对方位 +${nf(f.relative_deg,6)}° / 仰角 ${nf(f.elevation_deg)}°，距眼 ${distance(f.distance_m)}；${f.los.visible?'有限检查通':'被挡'}。全线最小径向净空 ${nf(f.los.min_clearance_m,6)} m；内缩30米诊断 ${nf(f.los.interior30_clearance_m,6)} m，不能代替全线判定或当作现场余量。代理端点仰角 ${nf(s.target_angle_deg,3)}°。</p>`;
  $('#track-pick-note').textContent='点击坡面，查看绘图区间上沿的代表样点；不是精确点击交点。';
  $('#track-control-note').textContent=s.kind==='hypothetical_raised_eye'?'当前显示独立假想：固定远坡点通过有限检查；不表示整幅山景与B相同。':'';
  updateRayControls();draw();
 }
 function updateRayControls(){
  const active=marks&&$('#track-rays').checked;
  $('#track-ray-button').setAttribute('aria-pressed',String(active));
  $('#track-ray-button').textContent=active?'隐藏射线':'右10°射线';
  $('#track-ray-status').textContent=active&&displayed?`${stationName(displayed.station)} · 已标出右10°的两条方向与首次命中距离。引线末端是方向，附近地理点按原位叠置；净看山景可隐藏。`:$('#track-rays').checked?'方向标记随净看山景隐藏。':'射线已隐藏。';
 }
 function setRays(value,returnToScene=false){
  $('#track-rays').checked=value;
  if(value&&!marks)$('#track-marks').click();
  updateRayControls();draw();
  if(returnToScene&&value){$('#track-stage').scrollIntoView({block:'center',behavior:'instant'});$('#track-ray-button').focus({preventScroll:true});}
 }
 function draw(){
  if(!displayed||!enabled)return;const box=$('#track-stage').getBoundingClientRect(),w=box.width,h=box.height;if(!w||!h)return;
  const canvas=$('#track-mountain'),ratio=Math.min(devicePixelRatio||1,2);canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
  const ctx=canvas.getContext('2d');ctx.setTransform(canvas.width/w,0,0,canvas.height/h,0,0);ctx.fillStyle='#dce6e7';ctx.fillRect(0,0,w,h);
  const image=displayed.image,span=h*60/w,top=15+span/2;
  // First and last angle samples lie at pixel centers; project markers by angle after cropping.
  ctx.drawImage(image,.5,(36-top)/48*image.height,image.width-1,span/48*image.height,0,0,w,h);
  const s=displayed.station,xy=p=>[(p.relative_deg+30)*w/60,angleY(p.elevation_deg,w,h)];let svg='';
  if(marks){
   const [nx,ny]=xy(s.points[near]),[fx,fy]=xy(s.points[far]),r=6;
   let points=`<path class="track-near-mark" data-point="near" d="M${nx},${ny-r}l${r},${r}l-${r},${r}l-${r},-${r}Z"/>`;
   points+=s.points[far].los.visible?`<circle class="track-far-mark" data-point="far" cx="${fx}" cy="${fy}" r="6"/>`:`<path class="track-blocked-mark" data-point="far" d="M${fx-6},${fy-6}l12,12m-12,0l12,-12"/>`;
   points+=`<circle class="track-proxy-mark" data-point="proxy" cx="${w/2}" cy="${angleY(s.target_angle_deg,w,h)}" r="5"/>`;
   if($('#track-rays').checked){
    const x=w*2/3,y10=angleY(10,w,h),labelX=Math.max(12,x-168),baseline=Math.max(56,y10-42);
    // Direction anchors retain their true angles. Only the readouts move; leaders
    // and column leave a clear moat around geographic marks, painted last.
    svg+=`<defs><mask id="track-ray-clear"><rect width="${w}" height="${h}" fill="white"/>${[[nx,ny,10],[fx,fy,10],[w/2,angleY(s.target_angle_deg,w,h),9]].map(([cx,cy,r])=>`<circle cx="${cx}" cy="${cy}" r="${r}" fill="black"/>`).join('')}</mask></defs>`;
    svg+=`<g class="track-rays" mask="url(#track-ray-clear)"><path class="track-column-mark track-ray-underlay" d="M${x},24V${h}"/><path class="track-column-mark" d="M${x},24V${h}"/>`;
    for(const [i,a] of [10,9].entries()){
     const y=angleY(a,w,h),ly=baseline+i*26;
     const d=`M${labelX},${ly-4}H${x-24-i*12}L${x-20},${y}H${x}`;
     svg+=`<g data-ray="${a}" data-anchor-x="${x}" data-anchor-y="${y}"><path class="track-ray-mark track-ray-underlay" d="${d}"/><path class="track-ray-mark" d="${d}"/></g>`;
    }
    svg+='</g>';
    svg+=`<text class="track-column-label" x="${x}" y="16" text-anchor="middle">右10°</text>`;
    for(const [i,a] of [10,9].entries())svg+=`<g class="track-ray-label" data-ray-label="${a}" transform="translate(${labelX},${baseline+i*26})"><rect/><text>${a}° · ${distance(s.first_hits[String(a)]?.distance_m)}</text></g>`;
   }
   svg+=points;
   // Scale in the upper left sky, away from the right/down-moving near point.
   const x=16,y=32,bar=w/12;svg+=`<g class="track-scale"><path d="M${x},${y-5}v5h${bar}v-5"/><text x="${x}" y="${y-10}">5°</text></g>`;
   if(selected){const [x,y]=xy({relative_deg:selected.offset_deg,elevation_deg:selected.angle_deg});svg+=`<rect class="track-pick-mark" x="${x-5}" y="${y-5}" width="10" height="10"/>`;}
  }
  $('#track-overlay').setAttribute('viewBox',`0 0 ${w} ${h}`);$('#track-overlay').innerHTML=svg;
  // Use the browser's actual glyph bounds, including variable distance widths.
  root.querySelectorAll('.track-ray-label').forEach(g=>{
   const b=g.querySelector('text').getBBox(),rect=g.querySelector('rect'),m=g.transform.baseVal.consolidate().matrix;
   for(const [k,v]of Object.entries({x:b.x-5,y:b.y-3,width:b.width+10,height:b.height+6}))rect.setAttribute(k,v);
   root.querySelectorAll(`[data-ray="${g.dataset.rayLabel}"] path`).forEach(leader=>leader.setAttribute('d',leader.getAttribute('d').replace(/^M[^H]+H/,`M${m.e+b.x+b.width+8},${m.f-4}H`)));
  });
 }
 function surfacePick(e){if(!displayed||pending||error)return;const c=$('#track-mountain'),b=c.getBoundingClientRect(),x=e.clientX-b.left,y=e.clientY-b.top,angle=15+(b.height/2-y)*60/b.width;
  selected=pick(displayed.surface,x/b.width*(displayed.surface.cols-1),angle);
  $('#track-pick-note').textContent=selected?`${stationName(displayed.station)} · 点击仰角 ${nf(angle)}°；角列 ${selected.offset_deg>=0?'+':''}${nf(selected.offset_deg)}°。区间 ${nf(selected.interval_deg[0])}–${nf(selected.interval_deg[1])}° 的上沿代表样点：距眼 ${distance(selected.distance_m)} / 高程 ${nf(selected.height_m,0)} m；圆整近似，非精确点击交点，也不是固定标记点。`:'这里是天空；点山坡可取绘图区间代表样点。';draw();
 }
 $('#track-distance').oninput=e=>{if(!data)return;const v=Number(e.target.value);select(data.stations.reduce((best,s,i)=>Math.abs(s.distance_from_A_m-v)<Math.abs(data.stations[best].distance_from_A_m-v)?i:best,0));};
 $('#track-distance').onkeydown=e=>{const deltas={ArrowLeft:-1,ArrowDown:-1,ArrowRight:1,ArrowUp:1,PageDown:-1,PageUp:1};if(e.key in deltas||['Home','End'].includes(e.key)){e.preventDefault();select(e.key==='Home'?0:e.key==='End'?12:pathIndex+deltas[e.key]);}};
 $('#track-prev').onclick=()=>select(pathIndex-1);$('#track-next').onclick=()=>select(pathIndex+1);
 $('#track-stations').onclick=e=>{const b=e.target.closest('[data-station]');if(b&&data)select(data.stations.findIndex(s=>s.id===b.dataset.station));};
 $('#track-raised').onclick=()=>{if(!data)return;raised=true;holding=false;requestFrame();};$('#track-resume').onclick=()=>{raised=false;holding=false;requestFrame();};
 $('#track-retry').onclick=requestFrame;
 $('#track-marks').onclick=()=>{marks=!marks;$('#track-marks').setAttribute('aria-pressed',String(marks));$('#track-marks').textContent=marks?'净看山景':'显示标记';$('#track-legend').hidden=!marks;updateRayControls();draw();};
 $('#track-rays').onchange=e=>setRays(e.target.checked,true);
 $('#track-ray-button').onclick=()=>setRays(!(marks&&$('#track-rays').checked));
 $('#track-mountain').onclick=surfacePick;$('#track-mountain').onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();const b=e.target.getBoundingClientRect();surfacePick({clientX:b.x+b.width*.66,clientY:b.y+b.height*.8});}};
 const hold=$('#track-hold');
 const begin=()=>{if(!data||holding)return;holding=true;requestFrame();};
 const release=()=>{if(!holding)return;holding=false;requestFrame();};
 hold.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();hold.focus({preventScroll:true});hold.setPointerCapture(e.pointerId);begin();};
 hold.onpointerup=release;hold.onpointercancel=release;hold.onlostpointercapture=release;hold.oncontextmenu=e=>e.preventDefault();
 hold.onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();if(!e.repeat)begin();}else if(e.key==='Escape')release();};
 hold.onkeyup=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();release();}};hold.onblur=release;
 window.addEventListener('blur',release);document.addEventListener('visibilitychange',()=>{if(document.hidden)release();});
 new ResizeObserver(draw).observe($('#track-stage'));
 return {activate(){enabled=true;requestFrame();},deactivate(){enabled=false;holding=false;serial++;controller?.abort();pending=null;updateControls();}};
}
