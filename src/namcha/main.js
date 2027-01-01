import { setReadingContext } from '../reading.js';
import {verifiedJson,verifiedBinary,validateSurface} from './assets.mjs';
import './style.css';
import './parallax.css';
import { mountParallax } from './parallax.js';
import { imageFor } from './render.js';
import { mountNavigation } from '../navigation.js';
import {decode,pick,color,angleY,destination,labels} from './model.js';
const $=s=>document.querySelector(s),nf=(n,d=1)=>Number(n).toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d});
const get=async (p,signal)=>{const r=await fetch('/namcha/'+p,{signal});if(!r.ok)throw Error(`无法读取 ${p}（HTTP ${r.status}）`);return r;};
const json=async (p,signal)=>(await get(p,signal)).json();
const assetJson=async (p,hash,signal)=>verifiedJson(await get(p,signal),hash,p);
const assetBinary=async (p,hash,bytes,signal)=>verifiedBinary(await get(p,signal),hash,bytes,p);
const stories={
 terrain_low_40km:'地面最低，目标却藏在前景后。6650.5 米是端点与地面的差，不是眼睛能看见的一整面山。',
 max_line:'5993.6 米只是离散候选里的单线最优。向北挪 30 米并把眼高降到 1 米，眼前约 150 米的近坡就截断视线。',
 max_stencil:'离单线点约 88 米，少了 15.2 米高差。中心与八个方向各移 30 米、眼高各 1 米，九条线全部通过；不是整片区域的保证。',
 west_8_12km:'高差只有 3995.2 米，目标仰角却更大。这里是西侧 8–12 公里子集的抽样最优，不能直接称为某村庄的实地站位。',
 legacy_false:'近峰约 26 米处仅高出视线 0.405 米；删掉峰周 500 米会误判为可见。这小于地形误差，不能据此判断现场。',
 north30:'同一个表面模型，换一个眼睛位置。近坡在约 150 米处挡住约 3.23 米；这是位移与眼高共同改变后的结果。'
};
$('#app').innerHTML=`<header data-altiora-nav data-mountain="namcha" data-method="#method"></header>
<main><div class="intro"><h1>南迦巴瓦</h1><p>站得更低，就能看见更多吗？</p></div>
<nav class="experiment-modes" aria-label="南迦巴瓦实验"><button id="mode-parallax" aria-pressed="true">拖动眼位 · 近坡让出远山</button><button id="mode-eyes" aria-pressed="false">六个眼位 · 距离与高差</button></nav>
<div id="track-experiment" data-ui></div><div id="legacy-experiment" hidden><div class="explorer" data-ui><section class="visual" aria-label="同角尺度山景与距离曲线">
<div class="stage" id="stage"><canvas id="mountain" aria-label="DSM 可见表面山景，可点击坡面定位" aria-describedby="endpoint-note" tabindex="0"></canvas><svg id="overlay" aria-hidden="true"></svg><div class="scene-head"><span id="scene-title"></span><span>同角尺度 · 不夸大高差</span></div><div class="scene-foot"><span id="scene-bearing"></span><button id="marks" aria-pressed="true">隐藏标记</button></div></div><div class="scene-caption"><div id="angle-labels" aria-live="polite"></div><div id="surface-note" role="status">点山坡，查看绘图区间的代表样点。</div><button id="legacy-retry" hidden>重试六眼位地形</button><p class="endpoint-note" id="endpoint-note">7354.9 m 表面代理 · ASTER 填补 · 未确认真峰</p></div>
<div class="curve-head"><h2>距离与高差</h2><div class="segmented" role="group" aria-label="曲线含义"><button id="band" aria-pressed="true">逐公里分带</button><button id="radius" aria-pressed="false">半径内累计</button></div></div><svg id="curve" viewBox="0 0 900 173" role="group" aria-label="距离—高差曲线，彩色点可切换眼位"></svg><div id="curve-choices" hidden aria-label="东侧密集眼位选择"></div><p class="curve-note" id="curve-note"></p>
</section><aside aria-label="眼位选择与结果"><h2>换个眼位，再看山</h2><div id="stations" role="group" aria-label="四个原生眼位"></div>
<div class="reading" aria-live="polite"><div><strong id="drop"></strong><span>目标 − 地面高差</span></div><div><strong id="angle"></strong><span>目标方向仰角</span></div></div><div class="verdict"><span id="status"></span><p id="story"></p></div><button id="perturb">北移 30 米 / 眼高 1 米</button>
<div data-reading-context></div><div class="map-wrap"><canvas id="map" aria-label="同一 DSM 的眼位相对位置图"></canvas><svg id="map-overlay" preserveAspectRatio="none" viewBox="0 0 360 175" role="group" aria-label="可选择的计算眼位地图"></svg><span>北 ↑ · DSM 位置（非等距）</span></div><p class="position" id="position"></p></aside></div>
<div class="bottom-note"><p>看到的是 <b>7354.9 米表面代理端点</b>，在 ASTER 填补区，尚未确认为真实主峰。</p><button id="negative">查看近峰裁剪反例 ↗</button></div>
</div><section class="explanation" id="method"><div id="track-method"></div><div id="legacy-method" hidden><h2>数据与方法 · 哪些结论仍有条件？</h2><p class="cross-view-note">本站各眼位共用角尺度；三座山的投影与视场不同，不能直接跨图比较山高。米数是目标减地面的高差，角度是目标相对眼睛水平面的方向仰角，都不等于眼见的一整面山。</p><div class="method-grid"><article><h3>山景有层次，判定另有细线</h3><p>山景来自真实 GLO-30 DSM 可见表面，以等角柱面投影重建；各眼位横纵一度等长，同画幅共用 60° 水平视场、15° 中心仰角。坡面侧光、雪色与空气透视是示意，不是照片。点山坡能查看该层距离，并在位置图与剖面中定位。</p><p>画面方位步长 0.05°，远处距离步长至 40 米、仰角量化 0.012°；中心射线额外保留 1 米采样。精确通视取原研究完整射线，自峰周 0.25 米起，不删近峰地形。1 米采样没有创造 1 米精度，绘图中的细缝也不构成可见证据。</p></article>
<article><h3>7354.9 与 7782 不能拼成一座山</h3><p>GLO 在公开标注坐标仅约 6243 米，附近最高像元 7354.9 米与其相距约 1.33 公里。该端点处已确认是 ASTER 填补；其他表面产品与卫星小窗也未闭合真实峰位与峰高。</p><p>只把目标抬到 7782 米，固定东侧单线原点可得 6420.7 米高差；换坐标并重新搜索还会改变可见候选。这些都是空中的端点假设，未改动山体，不能画成真山或当作误差上下界。旧说“约 33 公里、6300 米”仍未决。</p></article>
<article><h3>曲线连接的是候选，不是行走路线</h3><p id="sampling">候选距离为 1–40 公里：主网格方位 0.25°、距离 100 米；错位网格偏 0.125° / 50 米，两组联合，并非完整加密网格。分带为 [1,2]、(2,3]…(39,40] 公里；单线眼高 2 米，九点各在自己的 DSM 地面加 1 米。</p><p>分带可下降，也可因方向换到另一条射线而跳升；累计只在 [1,R] 已检验候选中取最优，按定义不下降。连线只是离散读数的引导，0–1 公里未研究。只有有派生山景的点可切换眼位，× 表示被挡负例，不进入可见最优。</p></article></div>
<details open><summary>当前眼位的精算视线与九点记录</summary><div class="diagnostics"><div><svg id="profile" viewBox="0 0 800 220" role="img" aria-label="当前眼位的穿峰剖面，纵轴夸张"></svg><p id="ray-note"></p></div><div><p id="coords"></p><p id="control"></p><p id="independent"></p><div id="trials"></div></div></div></details>
<details><summary>来源、许可、误差与复现</summary><p>Copernicus GLO-30，AWS 公共 N29E094 / N29E095 原生 1 角秒表面模型，像元约 27 × 31 米；WGS84 水平坐标、EGM2008 正高、双线性像元中心插值。© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved. 依 <a href="https://spacedata.copernicus.eu/collections/copernicus-digital-elevation-model">Copernicus DEM 许可</a>使用并改编；提供方不对本作品负责。</p><p>球体半径 6371008.8 米、不折射。独立链用 WGS84 测地线 / ECEF 与原生瓦片核验，关键射线分类一致；球面与椭球距离可差约 63 米。独立链仍把正高近似当椭球高，未引入大地水准面，不能消除共同 DSM 和基准误差。树木、云雪、气象与实地站立条件未验证；这些是计算眼位，不是旅行建议。</p><p>离散扫描没有全域最大证明或遗漏上界。九点只证明有限的九条测试射线；北移反例同时改了位移与眼高。目标附近退化的约 0.03 米最小净空不宜用作稳健性分数；请同时看中心 5–95% 路段净空。</p><p>端点和关键地形的来源边界见仓库 <code>research/namcha/ENDPOINTS.md</code>、<code>research/terrain-sources/README.md</code>；代理位于 ASTER 填补区，尚未确认真实峰位与峰高。</p><p>本地运行无需任何外部数据服务。构建与复现实验入口：<code>scripts/namcha/build_scene.py</code>、<code>node --test tests/namcha.test.mjs</code>、<code>node scripts/namcha/verify_browser.mjs</code>。完整方法与输入哈希见仓库 <code>docs/namcha/README.md</code> 及 <a href="/namcha/scene.json">派生清单</a>。</p></details>
</div><a class="return-link" href="#" data-return-scene>↑ 回到山景与眼位</a></section></main><footer><a href="/">← 回到寻找高山</a><span>真实地形 · 有条件的发现 · 本地探索</span></footer>`;
mountNavigation();
const trackView = mountParallax();
function switchExperiment(value) {
 const track=value==='parallax';
 setReadingContext('namcha', value);
 document.body.dataset.namchaMode=value;
 for (const [id,show] of [['track-experiment',track],['track-method',track],['legacy-experiment',!track],['legacy-method',!track]]) $('#'+id).hidden=!show;
 for(const id of ['parallax','eyes']) $('#mode-'+id).setAttribute('aria-pressed',String(value===id));
 $('.intro p').textContent=track?'只换了约87米，右侧为什么换了一座山？':'站得更低，就能看见更多吗？';
 const url=new URL(location.href);url.searchParams.set('mode',value);history.replaceState(null,'',url);
 if(track) trackView.activate(); else {trackView.deactivate();loadLegacy();}
}
$('#mode-parallax').onclick=()=>switchExperiment('parallax');
$('#mode-eyes').onclick=()=>switchExperiment('eyes');
let scene,curves,stations={},surfaces={},current='max_line',mode='band',marks=true,selected=null,mapImage;
// Readiness belongs to the whole initialization, never to an individual redraw.
let legacyState='idle',legacyError=null,legacyLoading;
const legacyActive=()=>legacyState==='ready'&&document.body.dataset.namchaMode==='eyes';
function active(){return stations[current];}
function drawMountain(){if(!legacyActive())return;const s=surfaces[current];const canvas=$('#mountain'),box=$('#stage').getBoundingClientRect();const w=Math.round(box.width),h=Math.round(box.height),ratio=Math.min(devicePixelRatio||1,2);canvas.width=w*ratio;canvas.height=h*ratio;const ctx=canvas.getContext('2d');ctx.scale(ratio,ratio);ctx.fillStyle='#dce6e7';ctx.fillRect(0,0,w,h);const cached=s.image;const ppd=w/60;const topAngle=15+h/(2*ppd),bottomAngle=15-h/(2*ppd);ctx.imageSmoothingEnabled=true;ctx.drawImage(cached,0,(36-topAngle)/48*cached.height,cached.width,(topAngle-bottomAngle)/48*cached.height,0,0,w,h);
const st=active(),targetY=angleY(st.target_angle_deg,w,h),skyY=angleY(st.central_skyline_deg,w,h);let html='';
$('#angle-labels').hidden=!marks;
$('#angle-labels').innerHTML=`<span id="target-angle">○ 代理端点 ${nf(st.target_angle_deg,2)}°${st.visible?'':' · 被挡'}</span>${!st.visible?`<span id="foreground-angle">前景 ${nf(st.central_skyline_deg,2)}°</span>`:''}`;
if(marks){html+=`<circle class="target ${st.visible?'':'blocked'}" cx="${w/2}" cy="${targetY}" r="5"/>`;if(!st.visible&&skyY<targetY-1)html+=`<path class="blocked" d="M${w/2},${targetY} V${skyY}"/>`;
const gy=angleY(0,w,h);if(gy>65&&gy<h-45)html+=`<path class="horizon" d="M16,${gy}h45"/><text x="17" y="${gy-8}">0° 水平</text>`;
const bar=5*ppd,x=w-16-bar,y=h-61;html+=`<g class="angle-scale"><rect x="${x-8}" y="${y-29}" width="${bar+16}" height="37" rx="3"/><path d="M${x},${y-5}v5h${bar}v-5"/><text x="${x+5}" y="${y-10}">5°</text></g>`;
}
if(selected){const x=(selected.offset_deg+30)/60*w,y=angleY(selected.angle_deg,w,h);html+=`<circle class="picked" cx="${x}" cy="${y}" r="6"/>`;}
$('#overlay').setAttribute('viewBox',`0 0 ${w} ${h}`);$('#overlay').innerHTML=html;
}
function update(){try{renderLegacy();}catch(e){failLegacy(e);}}
function renderLegacy(){if(!legacyActive())return;const s=active();$('#scene-title').textContent=labels[current];$('#scene-bearing').textContent=`朝向 ${nf(s.azimuth_deg,1)}° · 眼高 ${s.eye_m} 米`;
$('#drop').textContent=nf(s.drop_m)+' m';$('#angle').textContent=nf(s.target_angle_deg,2)+'°';$('#status').textContent=s.visible?'代理端点单线通视':'代理端点被地形遮挡';$('#status').className=s.visible?'pass':'fail';$('#story').textContent=stories[current];$('#position').textContent=`距目标 ${nf(s.distance_m/1000,2)} km · 地面 ${nf(s.ground_m)} m`;
$('#perturb').hidden=!['max_line','north30','max_stencil'].includes(current);$('#perturb').textContent=current==='north30'?'回到单线原点 / 眼高 2 米':current==='max_stencil'?'比较单线点的北移反例':'北移 30 米 / 眼高 1 米';$('#stations').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.id===current)));
$('#coords').textContent=`眼位 ${nf(s.lon,6)}°E / ${nf(s.lat,6)}°N；眼睛高程 ${nf(s.ground_m+s.eye_m)} m。高差不含眼高。`;
$('#control').textContent=`最高前景方向 ${nf(s.control_angle_deg,4)}°，距眼 ${nf(s.control_from_eye_m)} m，高程 ${nf(s.control_height_m)} m。全线最小净空 ${nf(s.min_clearance_m,4)} m，位于距目标 ${nf(s.bottleneck_from_peak_m,2)} m；中心 5–95% 路段 ${nf(s.central_clearance_m,2)} m。`;
const ind=current==='north30'?independent.max_line.stencil_trials[1]:independent[current];$('#independent').textContent=`独立 WGS84 / ECEF：${ind.visible?'通视':'遮挡'}，最小净空 ${nf(ind.min_clearance_m,4)} m；与球体主链分类一致。两者净空方向定义不同，不能直接当作误差。`;
$('#trials').innerHTML=s.stencil_trials?.length?`<p>九点测试 · 各点自己的地面 + 1 米${s.stencil_trials.length<9?'；遇首败即停，其余未检验':''}</p><p>主链每 2 米重算；独立链每 1 米核验。下表瓶颈指最小净空所在的采样地形，不一定是画面最高的前景。</p><div class="trial-table"><table><thead><tr><th>眼位</th><th>眼睛 m</th><th>距离 km</th><th>净空 m</th><th>瓶颈距眼 m</th></tr></thead><tbody>${s.stencil_trials.map((v,i)=>`<tr><th class="${v.visible?'pass':'fail'}">${['中心','北','东北','东','东南','南','西南','西','西北'][i]} ${v.visible?'通':'挡'}</th><td>${nf(v.ground_m+1)}</td><td>${nf(v.distance_m/1000,2)}</td><td>${nf(v.min_clearance_m,3)}</td><td>${nf(v.distance_m-v.bottleneck_from_peak_m)}</td></tr>`).join('')}</tbody></table></div>`:'<p>本位移点是单线原点的九点测试之一，眼高 1 米。</p>';
$('#ray-note').textContent='横轴从眼睛量起，纵轴夸张。地形加球面曲率弓高、红线为眼睛到代理端点的直线示意；数字与分类取未压缩细算，点坡面可同步定位。';
if(!selected)$('#surface-note').textContent='点山坡，查看绘图区间的代表样点。';drawMountain();drawCurve();drawMap();drawProfile();}
let independent;
async function choose(id){if(!legacyActive()||!stations[id])return;current=id;selected=null;update();}
function dot(x,y,id,label,negative=false,selectedDot=false){const m=negative?`<path d="M${x-5},${y-5}l10,10m-10,0l10,-10"/>`:`<circle cx="${x}" cy="${y}" r="${selectedDot?7:5}"/>`;return `<g class="point ${negative?'negative':''} ${selectedDot?'selected':''}" role="button" tabindex="0" data-id="${id}" aria-label="${label}"><title>${label}</title><circle class="hit" cx="${x}" cy="${y}" r="15"/>${m}</g>`;}
function wirePoints(root){root.querySelectorAll('[data-id]').forEach(el=>{el.addEventListener('click',()=>choose(el.dataset.id));el.addEventListener('keydown',e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();choose(el.dataset.id);}});});}
function drawCurve(){if(!legacyActive())return;
// Redrawing an SVG replaces its nodes; retain the keyboard destination on resize and selection.
const focused=document.activeElement,root=focused?.closest('#curve,#curve-choices');
const focusSelector=root?(focused.id?'#'+focused.id:focused.dataset.id?`#${root.id} [data-id="${focused.dataset.id}"]`:'#curve .cluster-hit'):null;
const {width:W,height:H}=$('#curve').getBoundingClientRect();$('#curve').setAttribute('viewBox',`0 0 ${W} ${H}`);const sx=d=>45+d/40*(W-65),sy=v=>H-25-v/7000*(H-66);let svg='';for(const y of [2000,4000,6000])svg+=`<text x="2" y="${sy(y)+4}">${y}</text>`;for(const x of [0,10,20,30,40])svg+=`<text x="${sx(x)-8}" y="${H-5}">${x}${x===40?' km':''}</text>`;
for(const [kind,cl] of [['line','single'],['stencil','nine']]){const points=curves.filter(c=>c[(mode==='radius'?'radius_':'')+kind]).map(c=>[sx(mode==='radius'?c.band_end_km:(c.band_start_km+c.band_end_km)/2),sy(c[(mode==='radius'?'radius_':'')+kind].drop_m)]);svg+=`<polyline class="series ${cl} ${mode}" points="${points.map(v=>v.join(',')).join(' ')}"/>`;for(const v of points)svg+=`<circle class="sample ${cl}" cx="${v[0]}" cy="${v[1]}" r="1.8"/>`;}
for(const id of ['terrain_low_40km','west_8_12km']){const s=stations[id];svg+=dot(sx(s.distance_m/1000),sy(s.drop_m),id,labels[id],!s.visible,id===current);}
const dense=['max_line','max_stencil','legacy_false','north30'];
const anchors=dense.map(id=>({id,x:sx(stations[id].distance_m/1000),y:sy(stations[id].drop_m)}));
for(const {id,x,y} of [...anchors].sort((a,b)=>Number(a.id===current)-Number(b.id===current))){const blocked=!stations[id].visible;svg+=`<g class="curve-anchor ${blocked?'negative':''} ${id===current?'selected':''}" data-anchor="${id}">${id===current?`<circle class="selection-ring" cx="${x}" cy="${y}" r="10"/>`:''}${blocked?`<path d="M${x-5},${y-5}l10,10m-10,0l10,-10"/>`:`<circle cx="${x}" cy="${y}" r="5"/>`}</g>`;}
const left=Math.min(...anchors.map(a=>a.x))-16,top=Math.min(...anchors.map(a=>a.y))-16,right=Math.max(...anchors.map(a=>a.x))+16,bottom=Math.max(...anchors.map(a=>a.y))+16;
svg+=`<rect class="cluster-hit" x="${left}" y="${top}" width="${right-left}" height="${bottom-top}" role="button" tabindex="0" aria-label="展开东侧四个重合眼位" aria-controls="curve-choices" aria-expanded="${!$('#curve-choices').hidden}"/>`;
$('#curve-choices').innerHTML=`<p>东侧实距锚点接近，请明确选择：</p>${dense.map(id=>`<button data-id="${id}" aria-pressed="${id===current}">${stations[id].visible?'○ 通视':'× 被挡'} · ${labels[id]} · ${nf(stations[id].distance_m/1000,2)} km</button>`).join('')}<button id="close-choices">收起选择</button>`;
wirePoints($('#curve-choices'));$('#close-choices').onclick=()=>{if(!legacyActive())return;$('#curve-choices').hidden=true;$('#curve .cluster-hit').setAttribute('aria-expanded','false');$('#curve .cluster-hit').focus({preventScroll:true});};
const s=active(),cx=sx(s.distance_m/1000);
svg+=`<text class="curve-label" x="${Math.max(47,Math.min(W-240,cx-110))}" y="14">${labels[current]} · ${nf(s.drop_m)} m</text><text x="2" y="13">高差 m</text>`;
$('#curve').innerHTML=svg;wirePoints($('#curve'));const expand=()=>{if(!legacyActive())return;$('#curve-choices').hidden=false;$('#curve .cluster-hit').setAttribute('aria-expanded','true');$('#curve-choices').scrollIntoView({block:'nearest'});$('#curve-choices button').focus({preventScroll:true});};$('#curve .cluster-hit').onclick=expand;$('#curve .cluster-hit').onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();expand();}};$('#curve-note').innerHTML=`<span class="key single">● 单线</span><span class="key nine">● 九点</span><span>× 被挡负例</span> · ${mode==='band'?'淡线在各带中点，彩色眼位按实距；可升可降。':'虚线连接整数半径内已检验最优；累计不下降。'}东侧密集点点击展开选择。`;
if(focusSelector)$(focusSelector)?.focus({preventScroll:true});
}
function drawMap(){if(!legacyActive())return;const c=$('#map');c.width=720;c.height=350;const ctx=c.getContext('2d');ctx.drawImage(mapImage,0,0,720,350);const proj=(lo,la)=>[(lo-94.85)/.63*360,(29.80-la)/.5*175];const [px,py]=proj(scene.target.lon,scene.target.lat);let svg=`<path class="peak" d="M${px},${py-5}l5,9h-10z"/><text x="${px+9}" y="${py+3}">代理端点</text>`;
const s=active(),[ex,ey]=proj(s.lon,s.lat);svg+=`<path class="map-ray" d="M${px},${py}L${ex},${ey}"/>`;
for(const id of ['terrain_low_40km','max_line','west_8_12km']){const t=stations[id],[x,y]=proj(t.lon,t.lat);svg+=dot(x,y,id,labels[id],!t.visible,id===current);svg+=`<text class="station-label" text-anchor="${x>260?'end':'start'}" x="${x+(x>260?-10:9)}" y="${y-5}">${id==='max_line'?'东侧两点':id==='west_8_12km'?'西侧':'低谷'}</text>`;}
// The 88 m pair would coincide at this map scale; explicitly show the actual separation.
svg+=`<text x="12" y="164">东侧两点相距约 88 m（此比例重合）</text>`;
if(selected){const ll=destination(s.lon,s.lat,s.azimuth_deg+selected.offset_deg,selected.distance_m),[x,y]=proj(...ll);svg+=`<circle class="picked" cx="${x}" cy="${y}" r="4"/>`;}
$('#map-overlay').innerHTML=svg;wirePoints($('#map-overlay'));
}
function drawProfile(){
 if(!legacyActive())return;
 const s=active(),svg=$('#profile'),w=svg.getBoundingClientRect().width,h=220,D=s.distance_m;
 if(!w)return;
 svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
 const sx=d=>45+d/D*(w-61),sy=z=>185-z/8500*160;
 const pts=s.profile.map(([d,z])=>[sx(d),sy(z+d*(D-d)/(2*6371008.8))]);
 let v=`<path class="profile-ground" d="M45,185 ${pts.map(p=>'L'+p.join(',')).join(' ')} L${w-16},185Z"/><path class="profile-ray" d="M45,${sy(s.ground_m+s.eye_m)} L${w-16},${sy(scene.target.height_m)}"/><text x="45" y="209">眼睛 · 0 km</text><text text-anchor="end" x="${w-16}" y="209">${nf(D/1000,2)} km · 目标</text><text x="8" y="${sy(6000)}">6000</text><text x="8" y="${sy(3000)}">3000</text><text x="45" y="15">高程 m + 曲率弓高（示意）</text>`;
 if(selected&&Math.abs(selected.offset_deg)<1e-9)v+=`<circle class="picked" cx="${sx(selected.distance_m)}" cy="${sy(selected.height_m+selected.distance_m*(D-selected.distance_m)/(2*6371008.8))}" r="5"/>`;
 else if(selected)v+=`<text x="45" y="36"><tspan>偏离中心剖面 ${nf(selected.offset_deg,2)}°</tspan><tspan x="45" dy="16">位置见地图，不投到本剖面</tspan></text>`;
 svg.innerHTML=v;
}
function surfacePick(ev){const s=surfaces[current];if(!legacyActive()||!s)return;const r=$('#mountain').getBoundingClientRect();const x=ev.clientX-r.left,y=ev.clientY-r.top;const angle=15+(r.height/2-y)*60/r.width;selected=pick(s,x/r.width*(s.cols-1),angle);$('#surface-note').textContent=selected?`点击方向 ${nf(angle,2)}°；绘图区间 ${nf(selected.interval_deg[0],2)}–${nf(selected.interval_deg[1],2)}° 的代表样点：距眼 ${selected.distance_m<1000?nf(selected.distance_m,0)+' m':nf(selected.distance_m/1000,2)+' km'}，高程 ${nf(selected.height_m,0)} m；不是精确点击交点。`:'这里是天空，向下点一层山坡。';drawMountain();drawMap();drawProfile();}
$('#mountain').addEventListener('click',surfacePick);$('#mountain').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();const r=e.target.getBoundingClientRect();surfacePick({clientX:r.left+r.width/2,clientY:r.top+r.height*.65});}});
$('#marks').onclick=()=>{if(!legacyActive())return;marks=!marks;$('#marks').setAttribute('aria-pressed',String(marks));$('#marks').textContent=marks?'隐藏标记':'显示标记';drawMountain();};
for(const m of ['band','radius'])$('#'+m).onclick=()=>{if(!legacyActive())return;mode=m;for(const id of ['band','radius'])$('#'+id).setAttribute('aria-pressed',String(mode===id));drawCurve();};
$('#negative').onclick=()=>choose('legacy_false');$('#perturb').onclick=()=>choose(current==='north30'?'max_line':'north30');
window.namcha={get ready(){return legacyState==='ready';},choose,snapshot:()=>({id:current,mode,marks,selected,station:active(),projection:scene?.projection,loadState:legacyState,error:legacyError})};
new ResizeObserver(()=>guardLegacyDraw(drawMountain)).observe($('#stage'));
new ResizeObserver(()=>guardLegacyDraw(drawCurve)).observe($('#curve'));
new ResizeObserver(()=>guardLegacyDraw(drawProfile)).observe($('#profile'));
function legacyControls(){
 const enabled=legacyState==='ready';
 $('#legacy-experiment').dataset.loadState=legacyState;
 $('#legacy-experiment [data-reading-context]').inert=!enabled;
 for(const el of document.querySelectorAll('#legacy-experiment .explorer button, #negative')){
  if(el.id!=='legacy-retry')el.disabled=!enabled;
 }
 for(const id of ['mountain','curve','curve-choices','map-overlay','stations']){
  const el=$('#'+id);el.setAttribute('aria-disabled',String(!enabled));
  if(id==='mountain')el.tabIndex=enabled?0:-1;else el.inert=!enabled;
 }
 $('#mountain').setAttribute('aria-busy',String(legacyState==='loading'));
}
// Validate the consumer contract even when no visible render can run yet.
const requiredEyes=Object.keys(labels);
function requireData(ok,where){if(!ok)throw Error(`六眼位数据不完整：${where}`);}
function numbers(value,keys,where){requireData(value&&keys.every(k=>Number.isFinite(value[k])),where);}
function validateManifest(value){
 requireData(Array.isArray(value?.stations)&&value.stations.length===requiredEyes.length&&new Set(value.stations.map(s=>s.id)).size===requiredEyes.length,'scene.json 六个唯一眼位');
 for(const id of requiredEyes){const st=value.stations.find(s=>s.id===id);requireData(st&&st.surface_file===id+'.bin.gz',`scene.json ${id}`);}
 numbers(value.target,['lon','lat','height_m'],'scene.json target');
 requireData(value.projection&&Array.isArray(value.projection.offset_deg)&&value.projection.offset_deg.length===2&&value.projection.offset_deg.every(Number.isFinite),'scene.json projection');
}
function validateRecords(entries,curveData,ind){
 const trialKeys=['ground_m','distance_m','min_clearance_m','bottleneck_from_peak_m'];
 for(const [id,d] of entries){
  requireData(d?.id===id,`${id}.json 眼位身份`);
  numbers(d,['azimuth_deg','eye_m','drop_m','target_angle_deg','central_skyline_deg','distance_m','ground_m','lon','lat','control_angle_deg','control_from_eye_m','control_height_m','min_clearance_m','bottleneck_from_peak_m','central_clearance_m'],`${id}.json 读数`);
  requireData(typeof d.visible==='boolean'&&d.distance_m>0,`${id}.json 分类与距离`);
  requireData(Array.isArray(d.profile)&&d.profile.length>1&&d.profile.every(p=>Array.isArray(p)&&p.length>=2&&p.slice(0,2).every(Number.isFinite)),`${id}.json profile`);
  requireData(Array.isArray(d.stencil_trials),`${id}.json stencil_trials`);
  const trials=d.stencil_trials;
  requireData(id==='north30'?trials.length===0:trials.length>=1&&trials.length<=9,`${id}.json 必需试验记录`);
  if(id==='max_stencil')requireData(trials.length===9&&trials.every(t=>t.visible===true),`${id}.json 九点检验`);
  if(id==='max_line')requireData(trials.length===2,`${id}.json 单线试验`);
  if(id!=='north30'){
   const independentTrials=ind?.[id]?.stencil_trials;
   requireData(Array.isArray(independentTrials)&&independentTrials.length===trials.length,`independent.json ${id} stencil_trials`);
   requireData(trials[0].visible===d.visible&&trials.slice(0,-1).every(t=>t.visible===true)&&(trials.length===9||trials.at(-1).visible===false),`${id}.json 首败即停`);
   for(const [i,trial] of trials.entries()){
    numbers(trial,[...trialKeys,'lon','lat'],`${id}.json trial`);
    const audit=independentTrials[i],offset=i===0?null:(i-1)*45;
    requireData(typeof trial.visible==='boolean'&&trial.offset_bearing_deg===offset,`${id}.json trial 顺序`);
    numbers(audit,['min_clearance_m','lon','lat'],`independent.json ${id} trial`);
    requireData(audit.visible===trial.visible&&audit.primary_visible===trial.visible&&audit.offset_bearing_deg===offset&&Math.abs(audit.lon-trial.lon)<1e-8&&Math.abs(audit.lat-trial.lat)<1e-8,`independent.json ${id} trial 身份`);
   }
  }
  const record=id==='north30'?ind?.max_line?.stencil_trials?.[1]:ind?.[id];
  numbers(record,['min_clearance_m'],`independent.json ${id}`);
  requireData(record.visible===d.visible,`independent.json ${id}.visible`);
 }
 requireData(Array.isArray(curveData)&&curveData.length===39,'curves.json 39个分带');
 const best={line:-Infinity,stencil:-Infinity};
 for(const [i,row] of curveData.entries()){
  requireData(row?.band_start_km===i+1&&row.band_end_km===i+2,'curves.json 连续分带');
  for(const kind of ['line','stencil']){
   requireData(Object.hasOwn(row,kind),`curves.json ${kind} 缺字段`);
   const band=row[kind],radius=row['radius_'+kind];
   if(band!==null){
    numbers(band,['drop_m','distance_m'],`curves.json ${kind}`);
    requireData(band.visible===true&&band.distance_m>=(i+1)*1000-1e-4&&band.distance_m<=(i+2)*1000+1e-4,`curves.json ${kind} 分带候选`);
    best[kind]=Math.max(best[kind],band.drop_m);
   }
   numbers(radius,['drop_m','distance_m'],`curves.json radius_${kind}`);
   requireData(radius.visible===true&&radius.distance_m>=1000-1e-4&&radius.distance_m<=(i+2)*1000+1e-4&&Math.abs(radius.drop_m-best[kind])<1e-6,`curves.json radius_${kind} 累计记录`);
  }
 }

}
function guardLegacyDraw(draw){try{draw();}catch(e){failLegacy(e);}}
function failLegacy(e){
 scene=curves=independent=mapImage=undefined;stations={};surfaces={};selected=null;
 legacyState='failed';legacyError=e.message;
 for(const id of ['stations','overlay','angle-labels','curve','curve-choices','map-overlay','profile','scene-bearing','drop','angle','status','story','position','coords','control','independent','trials','ray-note','curve-note'])$('#'+id).replaceChildren();
 for(const id of ['mountain','map']){const c=$('#'+id);c.width=300;c.height=150;}
 $('#curve').setAttribute('viewBox','0 0 900 173');
 $('#curve-choices').hidden=true;$('#perturb').hidden=false;
 legacyControls();$('#legacy-retry').hidden=false;
 $('#scene-title').textContent='地形未能打开';
 $('#surface-note').textContent=e.message+'；请检查本地 HTTP 服务后重试。';
 console.error(e);
}
function loadLegacy(){
 if(legacyState==='ready'){update();return Promise.resolve();}
 if(legacyLoading)return legacyLoading;
 legacyState='loading';legacyError=null;legacyControls();
 $('#legacy-retry').hidden=true;
 $('#scene-title').textContent='正在打开六眼位…';
 $('#surface-note').textContent='正在加载地形，完成后可以点击取样。';
 const controller=new AbortController(),signal=controller.signal;
 legacyLoading=(async()=>{try{
  // All workers write only into this attempt's candidate. A failed attempt,
  // including late responses after retry, cannot publish a partial station.
  const nextScene=await json('scene.json',signal);validateManifest(nextScene);
  const [nextCurves,nextIndependent]=await Promise.all([assetJson('curves.json',nextScene.curves_sha256,signal),assetJson('independent.json',nextScene.independent_sha256,signal)]);
  const entries=await Promise.all(nextScene.stations.map(async st=>{
   const [detail,buffer]=await Promise.all([assetJson(st.id+'.json',st.detail_sha256,signal),assetBinary(st.surface_file,st.surface_sha256,st.surface_bytes,signal)]);
   const surface=decode(buffer);validateSurface(surface,detail);surface.image=imageFor(surface);
   return [st.id,detail,surface];
  }));
  validateRecords(entries,nextCurves,nextIndependent);
  const mb=await assetBinary('map.bin.gz',nextScene.map_sha256,undefined,signal);
  requireData(mb.byteLength>=40,'map.bin.gz 头部长度');
  const v=new DataView(mb),mw=v.getUint32(0,true),mh=v.getUint32(4,true);
  requireData(mw===351&&mh===321&&mb.byteLength===40+3*mw*mh,'map.bin.gz 尺寸或完整字节数');
  requireData([94.85,95.48,29.30,29.80].every((value,i)=>Math.abs(v.getFloat64(8+i*8,true)-value)<1e-10),'map.bin.gz 地理边界');
  const heights=new Uint16Array(mb,40,mw*mh),lights=new Uint8Array(mb,40+mw*mh*2,mw*mh);
  const nextMap=document.createElement('canvas');nextMap.width=mw;nextMap.height=mh;
  const ctx=nextMap.getContext('2d'),im=ctx.createImageData(mw,mh);
  for(let i=0;i<mw*mh;i++){const rgb=color(heights[i],lights[i],12000);im.data.set([...rgb,255],((mh-1-Math.floor(i/mw))*mw+i%mw)*4);}ctx.putImageData(im,0,0);
  scene=nextScene;curves=nextCurves;independent=nextIndependent;
  stations=Object.fromEntries(entries.map(([id,detail])=>[id,detail]));
  surfaces=Object.fromEntries(entries.map(([id,,surface])=>[id,surface]));mapImage=nextMap;
  $('#stations').innerHTML=['terrain_low_40km','max_line','max_stencil','west_8_12km'].map(id=>`<button data-id="${id}" aria-pressed="${id===current}"><span>${labels[id]}</span><b>${nf(stations[id].drop_m)} <small>m</small></b></button>`).join('');wirePoints($('#stations'));
  $('#stations').onkeydown=e=>{if(!legacyActive())return;if(['ArrowDown','ArrowUp','ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();const bs=[...$('#stations').querySelectorAll('button')],i=bs.indexOf(document.activeElement),next=bs[(i+(['ArrowDown','ArrowRight'].includes(e.key)?1:3))%4];next.focus();choose(next.dataset.id);}};
  legacyState='ready';legacyControls();update();
 }catch(e){
  controller.abort();
  failLegacy(e);
 }finally{legacyLoading=null;}})();
 return legacyLoading;
}
$('#legacy-retry').onclick=loadLegacy;
legacyControls();
switchExperiment(new URL(location.href).searchParams.get('mode')==='eyes'?'eyes':'parallax');
