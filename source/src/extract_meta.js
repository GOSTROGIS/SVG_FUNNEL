// Reads every engine/symbols/divNN.js (read-only) and dumps key -> meta (no art) to stdout as JSON.
const fs=require('fs'),path=require('path');const dir=process.argv[2];const out={};
for(const f of fs.readdirSync(dir).filter(f=>/^div(\d\d|an)\.js$/.test(f)).sort()){
  const g={MCSYM:{register:(p)=>{for(const k of p.order||Object.keys(p.meta||{})){const m=(p.meta||{})[k]||{};const c={};for(const [a,b] of Object.entries(m)){if(a!=='art')c[a]=b}out[k]={div:p.division,...c}}}}};
  new Function('window','globalThis','self',fs.readFileSync(path.join(dir,f),'utf8'))(g,g,g);
}
process.stdout.write(JSON.stringify(out));
