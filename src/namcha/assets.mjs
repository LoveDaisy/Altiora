import rawIdentities from './raw-identities.json' with {type:'json'};
export async function digest(buffer){
 if(!globalThis.crypto?.subtle)throw Error('六眼位需要 Web Crypto SHA-256；请用 localhost 或 HTTPS 安全上下文打开。');
 return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buffer)),v=>v.toString(16).padStart(2,'0')).join('');
}
function identity(ok,name){if(!ok)throw Error(`六眼位数据不完整：${name} 身份或长度不符`);}
export async function verifiedJson(response,hash,name){
 identity(await digest(await response.clone().arrayBuffer())===hash,name);
 return response.json();
}
export async function verifiedBinary(response,hash,bytes,name){
 const body=await response.arrayBuffer(),u=new Uint8Array(body),gzip=u[0]===31&&u[1]===139;
 if(gzip){
  identity(await digest(body)===hash&&body.byteLength===(bytes??rawIdentities[hash]?.gzipBytes??body.byteLength),name);
  return new Response(new Blob([body]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
 }
 const alias=rawIdentities[hash];
 identity(alias&&body.byteLength===alias.bytes&&await digest(body)===alias.sha256,name);
 return body;
}
export function validateSurface(s,d){
 const fail=()=>{throw Error(`六眼位数据不完整：${d.id} 山景有效列或中心天际线不符`);};
 if(s.cols!==1201||s.offsets[0]!==0||s.offsets[s.cols]!==s.count||!Number.isFinite(s.quantum)||Math.abs(s.quantum-.012)>1e-8||s.low!==-12||s.high!==36)fail();
 for(let col=0;col<s.cols;col++){
  const a=s.offsets[col],b=s.offsets[col+1];if(b<=a||b>s.count)fail();
  let last=0;for(let j=a;j<b;j++){if(s.top[j]<=last||s.top[j]>4000||s.distance[j]===0||s.distance[j]>45000||s.height[j]===0||s.height[j]>=8000)fail();last=s.top[j];}
 }
 const skyline=s.low+s.top[s.offsets[601]-1]*s.quantum;
 if(!Number.isFinite(d.central_skyline_deg)||Math.abs(skyline-d.central_skyline_deg)>=.0121)fail();
}
