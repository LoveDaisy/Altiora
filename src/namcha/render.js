import { color } from './model.js';

// Shared raster styling for both Namcha experiments; no frame interpolation.
export function imageFor(s){const canvas=document.createElement('canvas');canvas.width=s.cols;canvas.height=961;const ctx=canvas.getContext('2d'),im=ctx.createImageData(s.cols,961);for(let i=0;i<im.data.length;i+=4){im.data[i]=220;im.data[i+1]=230;im.data[i+2]=231;im.data[i+3]=255;}
for(let col=0;col<s.cols;col++){let bottom=0;for(let j=s.offsets[col];j<s.offsets[col+1];j++){const top=s.top[j],rgb=color(s.height[j],s.light[j],s.distance[j]);const y0=Math.max(0,Math.floor((s.high-s.low-top*s.quantum)/48*961)),y1=Math.min(961,Math.ceil((s.high-s.low-bottom*s.quantum)/48*961));for(let y=y0;y<y1;y++){const o=(y*s.cols+col)*4;im.data[o]=rgb[0];im.data[o+1]=rgb[1];im.data[o+2]=rgb[2];}bottom=top;}}
ctx.putImageData(im,0,0);return canvas;}
