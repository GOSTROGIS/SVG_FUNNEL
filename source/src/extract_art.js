// Adds the current library art (engineer, trades, layperson) for the given keys to current_art.json. Reads the packs only.
const fs=require('fs'),path=require('path');const [dir,...keys]=process.argv.slice(2);
const P='/tmp/symbols-pilot/src/current_art.json';const cur=JSON.parse(fs.readFileSync(P,'utf8'));
for(const f of fs.readdirSync(dir).filter(f=>/^div(\d\d|an)\.js$/.test(f))){
  const g={MCSYM:{register:(p)=>{for(const k of keys){const m=(p.meta||{})[k];if(m)cur[k]={art:m.art||(p.art||{})[k],name:m.name,csi:m.csi,artSrc:m.artSrc}}}}};
  new Function('window','globalThis','self',fs.readFileSync(path.join(dir,f),'utf8'))(g,g,g);}
fs.writeFileSync(P,JSON.stringify(cur));console.log(keys.map(k=>k+':'+(cur[k]&&cur[k].art?Object.keys(cur[k].art):'missing')).join(' '));
