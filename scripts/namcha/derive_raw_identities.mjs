// Derived transport aliases, keyed by scene.json's compressed identity.
import fs from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {createHash} from 'node:crypto';
const root=new URL('../../public/namcha/',import.meta.url);
const scene=JSON.parse(fs.readFileSync(new URL('scene.json',root)));
const sha=b=>createHash('sha256').update(b).digest('hex');
const result={};
for(const [file,hash] of [...scene.stations.map(s=>[s.surface_file,s.surface_sha256]),['map.bin.gz',scene.map_sha256]]){
 const gzip=fs.readFileSync(new URL(file,root));if(sha(gzip)!==hash)throw Error(`scene identity mismatch: ${file}`);
 const raw=gunzipSync(gzip);result[hash]={gzipBytes:gzip.length,bytes:raw.length,sha256:sha(raw)};
}
const text=JSON.stringify(result,null,2)+'\n',target=new URL('../../src/namcha/raw-identities.json',import.meta.url);
if(process.argv.includes('--check')){if(fs.readFileSync(target,'utf8')!==text)throw Error('Regenerate raw-identities.json');}
else fs.writeFileSync(target,text);
