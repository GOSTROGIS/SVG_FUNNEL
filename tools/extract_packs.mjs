// Reads SlipCurve's symbol packs (engine/symbols/div*.js) and prints every pack as JSON.
// Each pack calls MCSYM.register(pack). A stub register() keeps the pack exactly as the file holds it,
// so the artwork strings are the same bytes SlipCurve registers. Usage: node tools/extract_packs.mjs <slipcurve checkout>
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const root = process.argv[2];
if (!root) { console.error('usage: node tools/extract_packs.mjs <slipcurve checkout>'); process.exit(2); }
const dir = path.join(root, 'engine', 'symbols');
const packs = [];
const g = { MCSYM: { register: (p) => { packs.push(p); return {}; }, vocabulary: () => ({}) } };
g.window = g;
for (const name of fs.readdirSync(dir).filter((f) => /^div[0-9a-z]+\.js$/.test(f)).sort()) {
  const before = packs.length;
  vm.runInNewContext(fs.readFileSync(path.join(dir, name), 'utf8'), { window: g, globalThis: g });
  for (let i = before; i < packs.length; i++) packs[i].file = 'engine/symbols/' + name;
}
process.stdout.write(JSON.stringify(packs));
