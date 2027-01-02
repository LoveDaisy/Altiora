import * as THREE from 'three';
import { wallData, directionPoint, envelopeAt, saddleGap } from './wall-cases.js';
export function makeWallView(model,camera,viewport) {
  const $=id=>document.getElementById(id);
  const overlay=document.createElementNS('http://www.w3.org/2000/svg','svg');
  overlay.id='wall-overlay';overlay.setAttribute('aria-hidden','true');viewport.append(overlay);
  const project=(theta,alpha)=>{
    const p=new THREE.Vector3(...directionPoint(model,theta,alpha)).project(camera);
    return [(p.x+1)*viewport.clientWidth/2,(1-p.y)*viewport.clientHeight/2];
  };
  const path=(points)=>points.map((p,i)=>`${i?'L':'M'}${p[0].toFixed(4)},${p[1].toFixed(4)}`).join(' ');
  const line=(a,b,alpha)=>{
    const n=Math.max(2,Math.ceil((b-a)/.15));
    return path(Array.from({length:n+1},(_,i)=>project(a+(b-a)*i/n,alpha)));
  };
  let snapshot;
  function draw(mode,name,index,visible) {
    overlay.toggleAttribute('hidden',mode!=='wall'||!visible);
    $('wall-zoom').replaceChildren();
    $('wall-zoom').toggleAttribute('hidden',true);
    if(mode!=='wall') return;
    const rec=wallData.cases[name],level=rec.levels[index];
    snapshot={name,index,...level};
    $('wall-q').textContent=level.q.toFixed(3);
    $('wall-level').value=index;
    $('wall-level').setAttribute('aria-valuetext',`q ${level.q.toFixed(3)}，连续角宽 ${level.connectedDegrees.toFixed(5)} 度`);
    document.querySelectorAll('[data-wall-case]').forEach(btn=>btn.setAttribute('aria-pressed',String(btn.dataset.wallCase===name)));
    $('wall-readout').innerHTML=`<span>中心连续 W <b title="${level.connectedDegrees.toFixed(5)}°">${level.connectedDegrees.toFixed(1)}°</b></span><span>±30° 总宽 T <b title="${level.totalDegrees.toFixed(5)}°">${level.totalDegrees.toFixed(1)}°</b></span>`;
    const s=rec.saddle;
    $('wall-before').disabled=$('wall-after').disabled=!s;
    $('wall-feedback').textContent=s
      ? Math.abs(level.q-s.q)<.003 ? level.q>s.q ? '量线越过鞍部：金段仍然过线，却已与中心分离。' : '先看山，再跨过鞍部；山不动，只抬量线。' : '比较同一高度：W 只计含中心的连续段，T 保留其它过线段。'
      : '降低两翼，中心剖面不动。用 .800 / .950 对照不同高度。';
    overlay.setAttribute('viewBox',`0 0 ${viewport.clientWidth} ${viewport.clientHeight}`);
    let drawing=`<path d="${line(-30,30,level.elevationDegrees)}" stroke="#f8faf9" stroke-width="1" opacity=".7"/>`;
    for(const [a,b] of level.intervalsDegrees) drawing+=`<path d="${line(a,b,level.elevationDegrees)}" stroke="${a<=0&&b>=0?'#167963':'#dba042'}" stroke-width="3"/>`;
    if(s){
      const [x,y]=project(s.azimuthDegrees,s.elevationDegrees);
      drawing+=`<circle cx="${x}" cy="${y}" r="7" stroke="#9e3e68" stroke-width="1.5"/><path d="M${x+7},${y}l20,-24" stroke="#9e3e68"/><text x="${x+30}" y="${y-24}">鞍部</text>`;
    }
    overlay.innerHTML=drawing;
    if(!s){ $('wall-zoom-note').textContent='此态用于三态比较。切到真实或抬宽态，亲手跨过已核验的鞍部。';return; }
    $('wall-zoom').toggleAttribute('hidden',false);
    const [left,right]=level.zoomBoundsDegrees,events=rec.localEnvelope;
    const gap=saddleGap(level,s.azimuthDegrees);
    // Keep the .870 fine scale; wider post-saddle views include both roots and
    // actual passing terrain on either side, with independent vertical padding.
    const angles=[left,right,...events.filter(([a])=>a>left&&a<right).map(([a])=>a),
      ...Array.from({length:241},(_,i)=>left+(right-left)*i/240)];
    const samples=angles.sort((a,b)=>a-b).map(a=>[a,envelopeAt(events,a)]);
    const half=name==='real'?.035:.019;
    const maxAlpha=Math.max(...samples.map(p=>p[1]));
    const bottom=s.elevationDegrees-half,top=Math.max(s.elevationDegrees+half,maxAlpha+.003);
    const X=t=>52+(t-left)/(right-left)*231,Y=a=>126-(a-bottom)/(top-bottom)*101;
    const qY=Y(level.elevationDegrees);
    $('wall-zoom').innerHTML=`<defs><clipPath id="zoom-clip"><rect x="52" y="24" width="232" height="103"/></clipPath></defs>
      <text x="4" y="13">仰角 ° · 数值放大（两轴独立）</text>
      ${[bottom,s.elevationDegrees,top].map(a=>`<text x="47" y="${Y(a)+4}" text-anchor="end">${a.toFixed(3)}</text><path d="M52,${Y(a)}H284" stroke="#d5ddde"/>`).join('')}
      <g clip-path="url(#zoom-clip)"><path d="${path(samples.map(([a,b])=>[X(a),Y(b)]))}" stroke="#516b76" stroke-width="1.5"/>
      <path d="M52,${qY}H284" stroke="#9e3e68" stroke-width="1.3"/>
      ${level.intervalsDegrees.filter(([a,b])=>a<right&&b>left).map(([a,b])=>`<path data-zoom-segment="${a<=0&&b>=0?'central':'other'}" d="M${X(Math.max(left,a))},${qY}H${X(Math.min(right,b))}" stroke="${a<=0&&b>=0?'#167963':'#dba042'}" stroke-width="3"/>`).join('')}
      ${gap?gap.filter(a=>a>left&&a<right).map(a=>`<circle data-zoom-crossing="${a}" cx="${X(a)}" cy="${qY}" r="2" fill="#9e3e68"/>`).join(''):''}
      <circle cx="${X(s.azimuthDegrees)}" cy="${Y(s.elevationDegrees)}" r="3" fill="#9e3e68"/></g>
      <text x="52" y="147">${left.toFixed(3)}°</text><text x="284" y="147" text-anchor="end">${right.toFixed(3)}°</text><text x="168" y="163" text-anchor="middle">相对峰顶方位 θ</text>`;
    const gapPixels=gap?Math.abs(project(gap[1],level.elevationDegrees)[0]-project(gap[0],level.elevationDegrees)[0]):null;
    const gapNote=gap
      ? `当前断口 ${(gap[1]-gap[0]).toFixed(6)}°；主山景投影宽约 ${gapPixels.toFixed(gapPixels<1?3:1)} CSS 像素。${gapPixels<1?'小于一像素，数值分离不保证肉眼可辨。':'已超过一像素；请同时看量线上的间隔和数值放大。'}`
      : level.q<=s.q ? '量线尚未在此鞍部形成断口；可跨过鞍部再比较。'
      : '量线已越过此鞍部，但鞍部一侧已无过线段，不能再量取两侧之间的断口。';
    $('wall-zoom-note').textContent=`鞍部 θ ${s.azimuthDegrees.toFixed(6)}° · q ${s.q.toFixed(6)}。${gapNote}${level.elevationDegrees<bottom||level.elevationDegrees>top?'当前量线在此放大窗之外；点鞍部前 / 后。':''}`;
  }
  return {draw,project,get snapshot(){return snapshot;}};
}
