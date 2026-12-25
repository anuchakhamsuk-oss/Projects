import test from 'node:test';
import assert from 'node:assert/strict';
import { Bench } from '../src/sim/bench.js';
import { pack, Unpacker, MSG, linkFrame, readLink } from '../src/sim/protocol.js';
import { mismatch, DEFAULT_WIRING } from '../src/sim/ports.js';
import { Tester, judge, HW, TEST_SECONDS, twin } from '../src/sim/tester.js';
import { MODEL } from '../src/sim/model.js';
import { FAULTS } from '../src/sim/faults.js';
const run = (b, s) => { for (let i = 0; i < s * 10; i++) b.advance(0.1); return b; };
const ready = (faults = [], edit = () => {}) => { const b = new Bench({ random: () => 0.5 }); b.wireAll(); faults.forEach(f => b.setFault(f, true)); edit(b); b.psu.on = true; return b; };

test('healthy system starts and keeps running', () => {
  const b = run(ready(), 30);
  assert.equal(b.odu.st, 4); assert.equal(b.odu.err, 0); assert.equal(b.idu.err, 0); assert.ok(b.odu.fuse);
  assert.ok(b.odu.vbus > 280 && b.odu.vbus < 320, `bus ${b.odu.vbus}`); assert.ok(b.comp.hz > 60, `hz ${b.comp.hz}`);
  assert.ok(b.fan.fanO.rpm > 500 && b.fan.fanI.rpm > 1000); assert.ok(b.psu.i > 1 && b.psu.i < 8, `i ${b.psu.i}`); assert.equal(b.psu.cc, false);
});
test('input power covers the load', () => { const b = run(ready(), 40), out = b.comp.p + (b.fan.fanO.i + b.fan.fanI.i) * 310; assert.ok(b.psu.p > out * 0.95 && b.psu.p < out * 1.6, `${b.psu.p} for ${out}`); });
test('nothing runs unplugged or switched off', () => { const b = new Bench(); b.psu.on = true; run(b, 5); assert.equal(b.odu.vbus, 0); assert.equal(b.psu.i, 0); const c = ready(); c.psu.on = false; run(c, 5); assert.equal(c.comp.hz, 0); });
test('bus stays charged after power off, then drains', () => { const b = run(ready(), 20); b.psu.on = false; run(b, 0.2); assert.ok(b.odu.vbus > 100); run(b, 1500); assert.ok(b.odu.vbus < 60, `bus ${b.odu.vbus}`); });
test('works from a DC supply too', () => { const b = run(ready([], b => { b.psu.mode = 'DC'; b.psu.set = 310; }), 30); assert.equal(b.odu.st, 4); });
for (const [f, code] of [['odu.tx', 0], ['idu.tx', 1], ['sens.oOpen', 2], ['sens.oShort', 2], ['odu.fanDrv', 4], ['fanO.lock', 4], ['odu.phase', 5], ['comp.open', 5], ['comp.lock', 5]])
  test(`outdoor code for ${f}`, () => { const b = ready([f]), seen = new Set(); for (let i = 0; i < 300; i++) { b.advance(0.1); seen.add(b.odu.err); } if (code) assert.ok(seen.has(code), [...seen].join()); else assert.equal(b.idu.err, 1); });
test('weak bus capacitor trips under load, not at standby', () => { const b = ready(['odu.cap'], b => { b.idu.run = false; b.comp.load = 100; }); run(b, 10); assert.equal(b.odu.err, 0); b.idu.run = true; const s = new Set(); for (let i = 0; i < 300; i++) { b.advance(0.1); s.add(b.odu.err); } assert.ok(s.has(3), [...s].join()); });
test('current limit saves the fuse on a shorted bridge; a high limit blows it', () => { const a = run(ready(['odu.bridge'], b => { b.psu.limit = 2; }), 10); assert.ok(a.odu.fuse); assert.ok(a.psu.cc); const c = run(ready(['odu.bridge'], b => { b.psu.limit = 30; }), 10); assert.equal(c.odu.fuse, false); });
test('dead supplies leave the outdoor board dark', () => { for (const f of ['odu.fuse', 'odu.ptc', 'odu.smps', 'odu.v5', 'odu.ipm']) assert.equal(run(ready([f]), 10).odu.st, 0, f); });
test('box stands in for a missing indoor board', () => { const b = ready([], b => { b.disconnect(b.cables.find(c => c.b === 'idu.com' || c.a === 'idu.com').id); b.box.emuI = true; b.box.emuHz = 50; }); run(b, 30); assert.ok(Math.abs(b.comp.hz - 50) < 2, `hz ${b.comp.hz}`); });
test('noise makes bad frames', () => { const b = new Bench({ random: (() => { let s = 3; return () => (s = s * 16807 % 2147483647) / 2147483647; })() }); b.wireAll(); b.setFault('link.noise', true); b.psu.on = true; run(b, 30); assert.ok(b.box.badFrames > 3); });
test('emergency stop cuts the boards', () => { const b = run(ready(), 20); assert.equal(b.command({ cmd: 'estop', on: true }), ''); run(b, 5); assert.equal(b.odu.vin, 0); assert.ok(b.comp.hz < 1); });
test('ports refuse wrong plugs and double plugs', () => { assert.ok(mismatch('psu.out', 'pc.usb')); assert.ok(mismatch('psu.out', 'box.outO')); for (const [a, b] of DEFAULT_WIRING) assert.equal(mismatch(a, b), ''); const b = new Bench(); b.wireAll(); assert.ok(b.connect('psu.out', 'odu.ac')); });
test('computer sees only what the box is wired to', () => { const b = run(ready(), 10); assert.ok(b.usb.host.comp); assert.ok(b.usb.host.vin > 200); b.disconnect(b.cables.find(c => c.a === 'comp.mod').id); run(b, 1); assert.equal(b.usb.host.comp, null); b.disconnect(b.cables.find(c => c.a === 'box.usb').id); run(b, 1); assert.equal(b.usb.host, null); assert.ok(b.command({ cmd: 'estop', on: true })); });
test('usb frames survive splitting and reject damage', () => { const f = pack(MSG.EVENT, 7, { text: 'ทดสอบ' }), u = new Unpacker(); assert.equal(u.push(f.slice(0, 5)).length, 0); assert.equal(u.push(f.slice(5))[0].data.text, 'ทดสอบ'); const g = f.slice(); g[9] ^= 1; assert.equal(new Unpacker().push(g).length, 0); });
test('link frames carry a checksum', () => { const f = linkFrame(0, 1, 60, 30, 4, 0); assert.equal(readLink(f).hz, 60); f[3]++; assert.equal(readLink(f), null); });
test('settings survive save and load', () => { const a = ready(['odu.tx']); a.psu.limit = 3; const b = new Bench(); b.load(JSON.parse(JSON.stringify(a.save()))); assert.equal(b.cables.length, 13); assert.equal(b.psu.limit, 3); assert.ok(b.faults.has('odu.tx')); });
const check = (faults, prep = () => {}) => { const b = new Bench({ random: () => 0.5 }); b.wireAll(); faults.forEach(f => b.setFault(f, true)); prep(b); let r; new Tester(b, (f, note) => { r = { f, note }; }); run(b, TEST_SECONDS + 1); return { b, ...r }; };
test('automatic test finds each fault, or the pair that needs a meter', () => { for (const id of ['ok', ...FAULTS.map(f => f.id)]) { if (id === 'link.noise') continue; const g = judge(MODEL, check(id === 'ok' ? [] : [id]).f)[0].id; assert.ok(g === id || twin(id)?.ids.includes(g), `${id} -> ${g}`); } });
test('automatic test stops early on a short and never blows the fuse', () => { for (const id of ['odu.ipm', 'odu.bridge']) { const r = check([id]); assert.ok(r.note, id); assert.ok(r.b.odu.fuse, id); assert.equal(r.b.psu.on, false); } });
test('automatic test puts settings back', () => { const r = check([], b => { b.psu.limit = 5; b.idu.setT = 20; b.sens.o[0] = 12; }); assert.equal(r.b.psu.limit, 5); assert.equal(r.b.idu.setT, 20); assert.equal(r.b.sens.o[0], 12); assert.equal(r.b.box.bleed, false); });
test('automatic test refuses missing cables', () => { assert.throws(() => new Tester(new Bench(), () => {})); });
