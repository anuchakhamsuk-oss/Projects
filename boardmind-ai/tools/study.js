// Runs many varied broken boards through the automatic test, writes src/sim/model.js and study.md.
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { writeFileSync } from 'node:fs';
import { Bench } from '../src/sim/bench.js';
import { Tester, CLASSES, HW, TEST_SECONDS, train, judge, twin } from '../src/sim/tester.js';
import { FAULTS } from '../src/sim/faults.js';
const rng = seed => () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
function trial(c, seed, wide) {
  const r = rng(seed), u = (a, b) => a + (b - a) * r(), w = wide, b = new Bench({ random: r });
  b.wireAll(); b.disconnect(b.cables.find(x => x.a === 'box.usb').id);
  b.tol = { cap: u(1 - 0.15 * w, 1 + 0.15 * w), weak: u(0.05, 0.2), ptc: u(1 - 0.2 * w, 1 + 0.2 * w), idle: u(1 - 0.25 * w, 1 + 0.25 * w), fan: u(1 - 0.2 * w, 1 + 0.2 * w), comp: u(1 - 0.15 * w, 1 + 0.15 * w) };
  if (c !== 'ok') b.setFault(c, true);
  let out = null; new Tester(b, f => { out = f; }, () => 1 + (r() + r() + r() - 1.5) * 0.02 * w);
  for (let i = 0; i < TEST_SECONDS * 10 + 20 && !out; i++) b.advance(0.1);
  if (!out) throw new Error('no result ' + c); return [c, out];
}
if (!isMainThread) { parentPort.postMessage(workerData.map(a => trial(...a))); }
else {
  const jobs = []; CLASSES.forEach((c, i) => { for (let n = 0; n < 25; n++) jobs.push([c, 1000 * i + n, 1]); for (let n = 0; n < 20; n++) jobs.push([c, 500000 + 1000 * i + n, 1], [c, 900000 + 1000 * i + n, 2]); });
  const W = 4, parts = await Promise.all(Array.from({ length: W }, (_, k) => new Promise((ok, no) => { const w = new Worker(new URL(import.meta.url), { workerData: jobs.filter((_, i) => i % W === k) }); w.on('message', ok); w.on('error', no); })));
  const res = []; parts.forEach((p, k) => p.forEach((r, i) => { res[i * W + k] = r; }));
  const pick = f => res.filter((_, i) => f(jobs[i][1])), M = train(pick(s => s < 500000)), T = pick(s => s >= 500000 && s < 900000), X = pick(s => s >= 900000);
  writeFileSync(new URL('../src/sim/model.js', import.meta.url), '// Made by tools/study.js. Mean and spread of every reading, per fault.\nexport const MODEL = ' + JSON.stringify(M) + ';\n');
  const score = (set, hw) => { let a = 0, g = 0; for (const [c, f] of set) { const j = judge(M, f, hw); a += j[0].id === c; g += j[0].id === c || !!twin(c)?.ids.includes(j[0].id); } return [100 * a / set.length, 100 * g / set.length].map(x => x.toFixed(0) + '%'); };
  const all = HW.map(h => h.id), name = id => id === 'ok' ? 'ปกติ' : (f => `${f.dev} ${f.name}`)(FAULTS.find(f => f.id === id));
  let md = `# ผลทดลอง: กล่องต้องมีหัววัดอะไรบ้าง\n\nบอร์ดจำลอง ${jobs.length} ตัว จุดเสีย ${FAULTS.length} แบบและปกติ 1 แบบ เรียนรู้จาก 25 ตัวต่อแบบ ทดสอบกับ 20 ตัวต่อแบบที่ไม่เคยเห็น "เพี้ยนมาก" คือค่าอะไหล่และมิเตอร์เพี้ยนสองเท่าของตอนเรียน ต่างกันไม่ถึงราว 4% ถือว่าเท่ากัน เพราะทดสอบแค่ 440 ตัว\n\n## เพิ่มหัววัดทีละอย่าง\n\n| มีถึง | ถูกตัวแรก | ถูก หรืออยู่ในคู่ที่ต้องใช้มิเตอร์แยก | ถูกตัวแรก บอร์ดเพี้ยนมาก |\n|---|---|---|---|\n`;
  HW.forEach((h, i) => { const hw = all.slice(0, i + 1), s = score(T, hw); md += `| ${h.name} | ${s[0]} | ${s[1]} | ${score(X, hw)[0]} |\n`; });
  md += `\n## ถอดออกทีละอย่างจากชุดเต็ม\n\n| ถอด | ถูกตัวแรก | ถูก หรืออยู่ในคู่ที่ต้องใช้มิเตอร์แยก |\n|---|---|---|\n`; HW.forEach(h => { const s = score(T, all.filter(x => x !== h.id)); md += `| ${h.name} | ${s[0]} | ${s[1]} |\n`; });
  // every combination, cheapest that comes close to the full set
  const combos = Array.from({ length: 127 }, (_, i) => all.filter((_, k) => (i + 1) >> k & 1)).map(hw => ({ hw, s: parseInt(score(T, hw)[0]) })); md += `\n## ชุดที่ดีที่สุดของแต่ละจำนวนหัววัด\n\n| จำนวน | ชุด | ถูกตัวแรก |\n|---|---|---|\n`; for (let n = 1; n <= 7; n++) { const b = combos.filter(c => c.hw.length === n).sort((a, b) => b.s - a.s)[0]; md += `| ${n} | ${b.hw.map(x => HW.find(h => h.id === x).name).join(' + ')} | ${b.s}% |\n`; }
  const conf = {}; for (const [c, f] of T) { const g = judge(M, f, all)[0].id; if (g !== c) conf[[c, g].sort().join('|')] = (conf[[c, g].sort().join('|')] || 0) + 1; } md += `\n## คู่ที่ชุดเต็มยังแยกไม่ออก\n\n` + (Object.entries(conf).sort((a, b) => b[1] - a[1]).map(([k, v]) => `- ${k.split('|').map(name).join(' กับ ')}: สลับ ${v} ครั้งจาก 40`).join('\n') || 'ไม่มี') + '\n\nผลนี้มาจากแบบจำลองเดียวกันทั้งตอนเรียนและตอนทดสอบ จึงดีกว่าที่จะเจอกับบอร์ดจริง ใช้เทียบว่าหัววัดไหนคุ้มกว่ากันได้ แต่ใช้เป็นความแม่นของเครื่องไม่ได้\n';
  writeFileSync(new URL('../study.md', import.meta.url), md); console.log(md);
}
