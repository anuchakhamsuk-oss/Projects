// The automatic test. It drives only what the box controls and reads only what the box can measure.
import { readLink } from './protocol.js';
import { FAULTS } from './faults.js';
import { DEFAULT_WIRING } from './ports.js';
// Hardware blocks, in the order one would add them. Each owns some features.
export const HW = [
  { id: 'amp', name: 'วัดกระแสไฟเข้า' }, { id: 'sniff', name: 'ดักสายสื่อสาร ดูว่ามีข้อมูลไหม' }, { id: 'decode', name: 'แปลข้อมูลในสายสื่อสาร' }, { id: 'comp', name: 'โมดูลวัดกระแสคอมฯ' },
  { id: 'bus', name: 'หัววัดไฟบัส P-N' }, { id: 'rail', name: 'หัววัดไฟ 12V และ 5V' }, { id: 'rpm', name: 'เซนเซอร์รอบพัดลม' },
];
// feature -> [hardware block, smallest believable spread, Thai label]
export const FEAT = {
  iI: ['amp', 0.02, 'กระแสบอร์ดเย็น'], iIPk: ['amp', 0.04, 'กระแสสูงสุดบอร์ดเย็น'], iPk: ['amp', 0.15, 'กระแสกระชากบอร์ดร้อน'], iO: ['amp', 0.012, 'กระแสบอร์ดร้อนตอนรอ'], sag: ['amp', 0.03, 'ไฟตกเพราะชนลิมิต'], iRun: ['amp', 0.3, 'กระแสบอร์ดร้อนตอนทำงาน'],
  fI: ['sniff', 0.1, 'บอร์ดเย็นส่งข้อมูล'], fO: ['sniff', 0.1, 'บอร์ดร้อนตอบข้อมูล'], bad: ['sniff', 0.06, 'ข้อมูลเพี้ยน'],
  ...Object.fromEntries([1, 2, 3, 4, 5, 6].flatMap(c => [['eO' + c, ['decode', 0.12, 'รหัสบอร์ดร้อน ' + c]], ['eI' + c, ['decode', 0.12, 'รหัสบอร์ดเย็น ' + c]]])), hz: ['decode', 4, 'ความถี่ที่บอร์ดรายงาน'],
  cMax: ['comp', 0.5, 'กระแสคอมฯ สูงสุด'], cBal: ['comp', 0.08, 'สมดุล 3 เฟส'],
  bus: ['bus', 6, 'ไฟบัสตอนรอ'], busLo: ['bus', 8, 'ไฟบัสต่ำสุดตอนทำงาน'], v12: ['rail', 0.4, 'ไฟ 12V'], v5: ['rail', 0.2, 'ไฟ 5V'], rO: ['rpm', 40, 'รอบพัดลมนอก'], rI: ['rpm', 40, 'รอบพัดลมใน'],
};
const STEPS = [['คายประจุและเตรียมกล่อง', 9], ['ตรวจบอร์ดเย็นอย่างเดียว', 9], ['จ่ายไฟบอร์ดร้อนแบบจำกัด 3A', 6], ['สั่งคอมฯ 60 Hz ดูตอนทำงาน', 16]];
export const TEST_SECONDS = STEPS.reduce((a, s) => a + s[1], 0);

export class Tester {
  constructor(bench, done, noise = () => 1) {
    for (const [a, b] of DEFAULT_WIRING) if (a !== 'box.usb' && bench.at(a) !== b) throw new Error('ต้องต่อสายครบชุดก่อน');
    this.b = bench; this.done = done; this.noise = noise; this.n = -1; this.left = 0; this.stopped = ''; this.f = {};
    this.keep = JSON.parse(JSON.stringify({ psu: { set: bench.psu.set, mode: bench.psu.mode, limit: bench.psu.limit }, sens: bench.sens, load: bench.comp.load, box: { relayO: bench.box.relayO, relayI: bench.box.relayI, emuI: bench.box.emuI, emuO: bench.box.emuO, emuHz: bench.box.emuHz }, run: bench.idu.run, setT: bench.idu.setT }));
    bench.onStep = dt => this.step(dt); this.next();
  }
  get label() { return STEPS[this.n]?.[0] ?? ''; }
  get progress() { return Math.min(1, (STEPS.slice(0, this.n).reduce((a, s) => a + s[1], 0) + STEPS[this.n]?.[1] - this.left) / TEST_SECONDS) || 0; }
  next() {
    const { b } = this, x = b.box; this.n++; if (this.n >= STEPS.length) return this.finish();
    this.left = STEPS[this.n][1]; this.s = { pk: 0, vmin: 1e9, iSum: 0, k: 0, seen: 0, all: 0, badN: 0, errs: new Set(), hz: 0, cm: 0, bal: 1, busLo: 1e9, r: 0, t0: b.t };
    if (this.n === 0) { b.psu.on = false; Object.assign(b.psu, { mode: 'AC', set: 220, limit: 3 }); Object.assign(x, { estop: false, bleed: true, relayO: false, relayI: false, emuI: false, emuO: false, emuHz: 0 }); b.sens = { o: [35, 40, 60], i: [30, 15] }; b.comp.load = 100; b.idu.run = true; b.idu.setT = 24; }
    if (this.n === 1) { b.psu.on = true; x.bleed = false; x.relayI = true; x.emuO = true; }
    if (this.n === 2) { x.relayI = false; x.emuO = false; x.emuI = true; x.relayO = true; }
    if (this.n === 3) { b.psu.limit = 12; x.emuHz = 60; }
  }
  step(dt) {
    const { b, s } = this, i = this.n === 1 ? b.box.iI : b.box.iO, side = this.n === 1 ? 'idu' : 'odu';
    s.pk = Math.max(s.pk, i); s.vmin = Math.min(s.vmin, b.psu.v); if (this.left < 1) { s.iSum += i; s.k++; }
    if (b.t - s.t0 > 0.5 && s.frame !== b.wire.frames.at(-1)) { s.frame = b.wire.frames.at(-1); s.all++; const m = readLink(s.frame.bytes); if (!m) s.badN++; if (s.frame.from === side) { s.seen++; if (m) { if (m.err) s.errs.add(m.err); s.hz = Math.max(s.hz, m.hz); } } }
    if (this.n === 3) { const c = b.comp.i, mx = Math.max(...c); if (mx > s.cm) s.cm = mx; if (mx > 1) s.bal = Math.min(s.bal, Math.min(...c) / mx); s.busLo = Math.min(s.busLo, b.odu.vbus - (b.odu.ripple || 0) / 2); s.r = Math.max(s.r, b.fan.fanO.rpm); }
    if (this.n === 1) s.r = Math.max(s.r, b.fan.fanI.rpm);
    if ((this.left -= dt) <= 0) this.close();
  }
  close() {
    const { b, s, f } = this, q = x => x * this.noise(), avg = s.k ? s.iSum / s.k : 0, codes = k => { for (let c = 1; c <= 6; c++) f[k + c] = +s.errs.has(c); };
    if (this.n === 1) { f.iI = q(avg); f.iIPk = q(s.pk); f.fI = +(s.seen > 2); f.bad = s.all ? s.badN / s.all : 0; codes('eI'); f.rI = q(s.r); }
    if (this.n === 2) {
      f.iPk = q(s.pk); f.iO = q(avg); f.sag = s.vmin / 220; f.fO = +(s.seen > 2); codes('eO'); f.bus = q(b.odu.vbus); f.v12 = q(b.odu.v12); f.v5 = q(b.odu.v5);
      if (s.all) f.bad = Math.max(f.bad, s.badN / s.all);
      if (avg > 1) { this.stopped = 'กระแสสูงผิดปกติทั้งที่ยังไม่สั่งทำงาน กล่องตัดไฟเพื่อไม่ให้เสียเพิ่ม'; Object.assign(f, { iRun: -1, hz: -10, cMax: -1, cBal: -0.5, busLo: -20, rO: -50 }); return this.finish(); }
    }
    if (this.n === 3) { f.iRun = q(s.pk); for (let c = 1; c <= 6; c++) f['eO' + c] = Math.max(f['eO' + c], +s.errs.has(c)); f.hz = s.hz; f.cMax = q(s.cm); f.cBal = s.bal; f.busLo = q(s.busLo); f.rO = q(s.r); }
    this.next();
  }
  finish(cancelled) {
    const { b, keep: k } = this; b.onStep = null; b.psu.on = false; Object.assign(b.psu, k.psu); b.sens = k.sens; b.comp.load = k.load; Object.assign(b.box, k.box, { bleed: false }); b.idu.run = k.run; b.idu.setT = k.setT; this.n = STEPS.length;
    if (!cancelled) this.done?.(this.f, this.stopped);
  }
  cancel() { this.finish(true); }
}

export const CLASSES = ['ok', ...FAULTS.map(f => f.id)];
export function train(rows) { // rows: [class, features]
  const M = {}; for (const c of CLASSES) { const R = rows.filter(r => r[0] === c).map(r => r[1]); M[c] = {}; for (const k in FEAT) { const v = R.map(r => r[k]), m = v.reduce((a, x) => a + x, 0) / v.length, sd = Math.sqrt(v.reduce((a, x) => a + (x - m) ** 2, 0) / v.length); M[c][k] = [+m.toFixed(4), +Math.hypot(sd, FEAT[k][1]).toFixed(4)]; } } return M;
}
// Probability of each fault given the fitted hardware blocks
export function judge(M, f, hw = HW.map(h => h.id)) {
  const keys = Object.keys(FEAT).filter(k => hw.includes(FEAT[k][0])), L = CLASSES.map(c => keys.reduce((a, k) => { const [m, s] = M[c][k]; return a - 0.5 * Math.min(((f[k] - m) / s) ** 2, 40) - Math.log(s); }, 0)), top = Math.max(...L), e = L.map(x => Math.exp(x - top)), sum = e.reduce((a, x) => a + x, 0);
  return CLASSES.map((c, i) => ({ id: c, p: e[i] / sum })).sort((a, b) => b.p - a.p);
}
// Faults the box cannot tell apart by itself, and the hand measurement that settles it
export const SPLIT = [
  { ids: ['odu.fuse', 'odu.ptc'], how: 'ถอดปลั๊ก คายประจุ แล้ววัดโอห์มคร่อมฟิวส์และคร่อม PTC ตัวที่ขึ้น OL คือตัวเสีย' },
  { ids: ['odu.phase', 'comp.open'], how: 'ถอดปลั๊ก คายประจุ ถอดสายคอมฯ แล้ววัดโอห์ม U-V, V-W, W-U ถ้าไม่เท่ากันคือขดลวดขาด ถ้าเท่ากันให้สงสัย IPM' },
  { ids: ['sens.oOpen', 'sens.oShort'], how: 'ถอดปลั๊กเซนเซอร์แล้ววัดโอห์ม OL คือขาด ใกล้ 0 คือช็อต เปลี่ยนเซนเซอร์เหมือนกันทั้งคู่' },
];
export const twin = id => SPLIT.find(s => s.ids.includes(id));
// What looked most unlike a healthy board
export function evidence(M, f, hw) { return Object.keys(FEAT).filter(k => hw.includes(FEAT[k][0])).map(k => ({ label: FEAT[k][2], got: f[k], ok: M.ok[k][0], z: Math.abs((f[k] - M.ok[k][0]) / M.ok[k][1]) })).filter(x => x.z > 3.5).sort((a, b) => b.z - a.z).slice(0, 5); }
