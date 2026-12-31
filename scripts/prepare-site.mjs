import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';
for (const file of ['LICENSE','THIRD_PARTY_NOTICES.md']) {
 let text = await fs.readFile(file,'utf8');
 // Notices in the static site resolve research sources at their canonical repository paths.
 text = text.replace(/\]\((?!https?:|#)([^)]+)\)/g, ']('+ 'https://github.com/LoveDaisy/Altiora/blob/main/$1)');
 await fs.writeFile(path.join('dist',file),text);
}
await fs.writeFile('dist/.nojekyll','');
export async function manifest(root) {
 const files={};
 async function walk(dir){
  for(const e of (await fs.readdir(dir,{withFileTypes:true})).sort((a,b)=>a.name.localeCompare(b.name))){
   const p=path.join(dir,e.name);
   if(e.isDirectory())await walk(p);
   else if(e.name!=='site-manifest.json')files[path.relative(root,p).split(path.sep).join('/')]=createHash('sha256').update(await fs.readFile(p)).digest('hex');
  }
 }
 await walk(root);return {version:1,files};
}
await fs.writeFile('dist/site-manifest.json',JSON.stringify(await manifest('dist'),null,2)+'\n');
