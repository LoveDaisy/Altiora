/** Bounded serial browser gates against the identical ordinary static artifact. */
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
const flag=process.argv.indexOf('--out');
if(flag<0||!process.argv[flag+1])throw Error('Supply --out /absolute/external/evidence');
const out=path.resolve(process.argv[flag+1]);
if(out===process.cwd()||out.startsWith(process.cwd()+path.sep))throw Error('Evidence must be outside the delivery tree');
fs.mkdirSync(out,{recursive:true});
const scripts=['verify_three_mountains.mjs','verify_browser.mjs','verify_local_cases.mjs','verify_wall_cases.mjs','gongga/verify_browser.mjs','namcha/verify_browser.mjs','namcha/verify_parallax.mjs','verify-publication.mjs','verify_reader_journey.mjs'];
const results=[];
for(const script of scripts){
 const id=script.replaceAll('/','-').replace('.mjs','');
 const result=spawnSync(process.execPath,['scripts/'+script,'--static','--out',path.join(out,id)],{encoding:'utf8',timeout:600000});
 fs.writeFileSync(path.join(out,id+'.log'),(result.stdout||'')+(result.stderr||''));
 results.push({script,passed:result.status===0,exit:result.status});
 console.log(id,result.status===0?'PASS':'FAIL');
 if(result.status!==0){console.error(result.error||result.stderr);break;}
}
const passed=results.length===scripts.length&&results.every(r=>r.passed);
const report={passed,staticHosting:true,site_manifest_sha256:createHash('sha256').update(fs.readFileSync('dist/site-manifest.json')).digest('hex'),results};
fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(report,null,2)+'\n');
if(!passed)process.exitCode=1;
