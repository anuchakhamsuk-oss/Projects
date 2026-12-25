// The whole bench as plain numbers. No screen code here, so tests and, later, real hardware can use the same shape.
// Behavioural model: averages over the mains cycle, generic values, not any maker's board.
import { PORT, DEFAULT_WIRING, mismatch } from './ports.js';
import { linkFrame, readLink, pack, Unpacker, MSG } from './protocol.js';
import { FAULTS, CODE } from './faults.js';

const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const ease = (x, to, dt, tau) => x + (to - x) * (1 - Math.exp(-dt / tau));
const ntc = t => 10000 * Math.exp(3950 * (1 / (t + 273.15) - 1 / 298.15));
const DT = 0.01, C_BUS = 1360e-6, FUSE_A = 15, LINK_TIMEOUT = 5, BIT = 1 / 1200;
export const ST = ['ไม่มีไฟ', 'เริ่มระบบ', 'พร้อม', 'กำลังสตาร์ต', 'ทำงาน', 'หยุดเพราะผิดปกติ'];
const [OFF, BOOT, READY, START, RUN, FAULT] = [0, 1, 2, 3, 4, 5];

export class Bench {
  constructor({ random = Math.random } = {}) {
    this.random = random; this.cables = []; this.nextCable = 1; this.t = 0; this.acc = 0; this.log = []; this.faults = new Set();
    this.psu = { on: false, mode: 'AC', set: 220, limit: 8, v: 0, i: 0, p: 0, cc: false, fold: 1 };
    this.box = { on: false, relayO: true, relayI: true, estop: false, bleed: false, emuI: false, emuO: false, emuHz: 40, iO: 0, iI: 0, frames: 0, badFrames: 0 };
    this.odu = { fuse: true, heat: 0, ptcT: 25, relay: false, vbus: 0, v15: 0, v12: 0, v5: 0, st: OFF, t: 0, err: 0, tries: 0, hz: 0, want: 0, rx: 0, seq: 0, i: 0, temps: [0, 0, 0], fanT: 0, cmpT: 0, vin: 0 };
    this.idu = { v12: 0, v5: 0, st: OFF, t: 0, err: 0, run: true, setT: 24, want: 0, rx: 0, tx: 0, seq: 0, i: 0, temps: [0, 0], fanT: 0, vin: 0 };
    this.fan = { fanO: { rpm: 0, i: 0, angle: 0 }, fanI: { rpm: 0, i: 0, angle: 0 } };
    this.sens = { o: [35, 40, 60], i: [30, 15] };
    this.comp = { hz: 0, i: [0, 0, 0], p: 0, load: 60, angle: 0 };
    this.wire = { busy: 0, frames: [], reply: null };
    this.usb = { st: 'ถอดอยู่', t: 0, seq: 0, tx: 0, rx: 0, last: 0, un: new Unpacker(), host: null, hello: null, pending: [] };
    this.trace = [];
    // how this particular board differs from the nominal one, and a hook that runs after every step
    this.tol = { cap: 1, weak: 0.1, ptc: 1, idle: 1, fan: 1, comp: 1 }; this.onStep = null;
  }

  // ---- wiring ----
  at(port) { const c = this.cables.find(c => c.a === port || c.b === port); return c ? (c.a === port ? c.b : c.a) : null; }
  connect(a, b) {
    const why = mismatch(a, b); if (why) return why;
    if (this.at(a) || this.at(b)) return 'พอร์ตนี้มีสายเสียบอยู่แล้ว';
    if (PORT[a].role === 'sink') [a, b] = [b, a];
    this.cables.push({ id: this.nextCable++, a, b }); this.say('ต่อสาย ' + PORT[a].label); return '';
  }
  disconnect(id) { this.cables = this.cables.filter(c => c.id !== id); }
  wireAll() { this.cables = []; for (const [a, b] of DEFAULT_WIRING) this.connect(a, b); this.log = this.log.slice(0, -DEFAULT_WIRING.length); this.say('ต่อสายครบชุดแล้ว'); }
  setFault(id, on) {
    if (!FAULTS.some(f => f.id === id)) throw new Error('unknown fault ' + id);
    on ? this.faults.add(id) : this.faults.delete(id);
  }
  repair() { this.faults.clear(); Object.assign(this.odu, { fuse: true, heat: 0, ptcT: 25, tries: 0 }); this.say('ซ่อมทุกจุดและเปลี่ยนฟิวส์แล้ว'); }
  say(text) { this.log.push({ t: this.t, text }); if (this.log.length > 200) this.log.shift(); this.send(MSG.EVENT, { t: +this.t.toFixed(1), text }); }

  // Supply seen at a board's mains socket, and whether the box meters it
  feed(port) {
    const from = this.at(port), b = this.box;
    if (from === 'psu.out') return { live: true, metered: false };
    const relay = from === 'box.outO' ? b.relayO : from === 'box.outI' ? b.relayI : false;
    return { live: relay && !b.estop && this.at('box.in') === 'psu.out', metered: true };
  }

  // ---- time ----
  advance(sec) { this.acc += Math.min(sec, 0.5); while (this.acc >= DT) { this.acc -= DT; this.step(DT); } }
  step(dt) {
    this.t += dt; const { psu, box, odu, idu } = this;
    psu.v = psu.on ? psu.set * psu.fold : 0;
    const fO = this.feed('odu.ac'), fI = this.feed('idu.ac');
    odu.vin = fO.live ? psu.v : 0; idu.vin = fI.live ? psu.v : 0;
    const usbPower = this.at('box.usb') === 'pc.usb'; box.on = usbPower || (this.at('box.in') === 'psu.out' && psu.v > 80);
    this.stepOutdoor(dt); this.stepIndoor(dt); this.stepLink(dt); this.stepComp(dt);
    this.stepFan('fanO', dt); this.stepFan('fanI', dt);
    // current limit: fold the output back until the draw fits
    const i = odu.i + idu.i; box.iO = fO.metered ? odu.i : 0; box.iI = fI.metered ? idu.i : 0;
    const over = i > psu.limit; psu.cc = psu.on && (over || psu.fold < 0.98);
    psu.fold = !psu.on ? 1 : over ? psu.fold * Math.max(0.5, psu.limit / i) : Math.min(1, psu.fold + dt * 0.8);
    psu.i = psu.on ? Math.min(i, psu.limit) : 0; psu.p = psu.v * psu.i;
    this.stepUsb(dt);
    if (!this.trace.length || this.t - this.trace.at(-1).t > 0.05) {
      this.trace.push({ t: this.t, bus: odu.vbus, hz: this.comp.hz, i: psu.i, rpmO: this.fan.fanO.rpm, rpmI: this.fan.fanI.rpm }); if (this.trace.length > 400) this.trace.shift();
    }
    this.onStep?.(dt);
  }

  readTemps(board) {
    const set = this.at(board + '.th'), k = set === 'sens.o' ? 'o' : set === 'sens.i' ? 'i' : null, n = board === 'odu' ? 3 : 2;
    return Array.from({ length: n }, (_, j) => {
      let r = k && this.sens[k][j] != null ? ntc(this.sens[k][j]) : 1e9;
      if (k && this.faults.has(`sens.${k}Open`)) r = 1e9;
      if (k && this.faults.has(`sens.${k}Short`)) r = 1;
      const adc = Math.round(1023 * 10000 / (10000 + r)); // 10k pull-down, 10-bit
      if (adc < 8 || adc > 1015) return null;
      const m = 10000 * (1023 / adc - 1); return 1 / (Math.log(m / 10000) / 3950 + 1 / 298.15) - 273.15;
    });
  }

  stepOutdoor(dt) {
    const o = this.odu, F = this.faults, ac = this.psu.mode === 'AC';
    if (F.has('odu.fuse') && o.fuse) { o.fuse = false; this.say('คอยล์ร้อน: ฟิวส์ขาด'); }
    const vin = o.fuse ? o.vin : 0, peak = Math.max(0, vin * (ac ? Math.SQRT2 : 1) - 1.6);
    const C = C_BUS * this.tol.cap * (F.has('odu.cap') ? this.tol.weak : 1);
    const ptc = F.has('odu.ptc') ? 1e9 : 47 * this.tol.ptc * (1 + (Math.max(0, o.ptcT) / 130) ** 8), R = o.relay ? 0.3 : ptc, duty = ac ? 0.35 : 1;
    const run = this.comp.p + this.fan.fanO.i * 310 * (this.at('odu.fan') === 'fanO.in' ? 1 : 0) + this.fan.fanI.i * 310 * (this.at('odu.fan') === 'fanI.in' ? 1 : 0);
    let load = (o.v5 > 4 ? 5 : o.vbus > 90 ? 1 : 0) * this.tol.idle + run, iin;
    if (F.has('odu.bridge')) { iin = vin / 0.25; o.vbus = Math.max(0, o.vbus - o.vbus * dt * 40); }
    else {
      const short = F.has('odu.ipm') ? 0.2 : 1e9, iLoad = load / Math.max(o.vbus, 20) + o.vbus / 200e3;
      const target = Math.max(0, (peak - iLoad * R / duty) * short / (short + R / duty));
      let iCap;
      if (short < 1) { o.vbus = ease(o.vbus, target, dt, 1e-3); iCap = Math.max(0, peak - o.vbus) / (R / duty); }
      else if (target > o.vbus) { const before = o.vbus; o.vbus = ease(o.vbus, target, dt, C * R / duty); iCap = C * (o.vbus - before) / dt + iLoad; }
      else { o.vbus = Math.max(target, o.vbus - iLoad * dt / C); iCap = o.vbus > target + 0.01 ? 0 : iLoad; }
      // a rectifier draws short pulses: RMS line current is higher than power / volts (power factor about 0.75)
      iin = vin > 1 ? iCap * (ac ? Math.max(1.15, o.vbus / (vin * 0.75)) : 1) : 0;
      o.ptcT += dt * ((o.relay ? 0 : iCap * iCap * Math.min(ptc, 1e6) * 0.12) - (o.ptcT - 25) * 0.08); o.ptcT = clamp(o.ptcT, 25, 260);
    }
    if (this.box.bleed) o.vbus *= Math.exp(-dt / (2200 * C)); // resistor across P-N through the probe leads
    o.i = ease(o.i, iin, dt, 0.02);
    // the supply can only deliver its limit, so that is what heats the fuse
    const real = Math.min(o.i, this.psu.limit * 1.05); o.heat = Math.max(0, o.heat + dt * ((real / FUSE_A) ** 2 - 1));
    if (o.fuse && o.heat > 0.15) { o.fuse = false; this.say('คอยล์ร้อน: ฟิวส์ขาดเพราะกระแสเกิน'); }
    o.ripple = ac ? (load / Math.max(o.vbus, 50)) / (2 * 50 * C) : 0;
    const sm = o.vbus - o.ripple / 2 > (o.v12 > 6 ? 70 : 90) && !F.has('odu.smps');
    o.v15 = ease(o.v15, sm ? 15 : 0, dt, 0.06); o.v12 = ease(o.v12, sm ? 12 : 0, dt, 0.06); o.v5 = ease(o.v5, o.v12 > 7 && !F.has('odu.v5') ? 5 : 0, dt, 0.02);
    if (o.v5 < 4.3) { Object.assign(o, { st: OFF, t: 0, relay: false, err: 0, want: 0, hz: 0, tries: o.st === OFF ? o.tries : 0 }); return; }
    if (o.st === OFF) { o.st = BOOT; o.t = 0; o.rx = this.t; }
    o.t += dt; o.temps = this.readTemps('odu');
    if (o.st === BOOT) { if (o.t > 1.2 && o.vbus > 100) { o.relay = true; o.st = READY; o.t = 0; this.say('คอยล์ร้อน: พร้อมทำงาน'); } return; }
    const fail = c => { if (o.st === FAULT && o.err === c) return; o.err = c; o.st = FAULT; o.t = 0; o.hz = 0; o.tries++; this.say(`คอยล์ร้อน: ${CODE[c][0]} ${CODE[c][1]}`); };
    const link = this.t - o.rx < LINK_TIMEOUT, badT = o.temps.some(x => x == null), wantFan = o.st === START || o.st === RUN;
    o.fanT = wantFan && this.rpmFor('odu') < 150 ? o.fanT + dt : 0;
    const I = this.comp.i, big = Math.max(...I), bad = o.st === RUN && o.hz > 4 && (big > 14 || Math.min(...I) < 0.25 * big || big < 0.2);
    o.cmpT = bad ? o.cmpT + dt : 0;
    const vdc = o.vbus - o.ripple / 2 < 200 || o.vbus > 420;
    const c = !link ? 1 : badT ? 2 : o.temps[2] > 110 ? 6 : wantFan && vdc ? 3 : o.fanT > 3 ? 4 : o.cmpT > 0.5 ? 5 : 0;
    if (c) return fail(c);
    if (o.st === FAULT) {
      // link and sensor faults clear by themselves; the rest get three tries, then need the power off
      if (o.err <= 2 ? o.t > 1 : o.t > 4 && o.tries < 3) { o.st = READY; o.err = 0; o.t = 0; } return;
    }
    if (o.st === READY && o.want > 0 && o.t > 2) { o.st = START; o.t = 0; this.say('คอยล์ร้อน: เริ่มสตาร์ต'); }
    if ((o.st === START || o.st === RUN) && o.want === 0) { o.st = READY; o.t = 0; }
    if (o.st === START && o.t > 1.5) { o.st = RUN; o.t = 0; }
    const goal = o.st === RUN ? o.want : 0; o.hz += clamp(goal - o.hz, -30 * dt, 10 * dt);
    if (o.st === RUN && o.t > 20) o.tries = 0;
  }

  stepIndoor(dt) {
    const d = this.idu, F = this.faults, peak = d.vin * (this.psu.mode === 'AC' ? Math.SQRT2 : 1), on = peak > (d.v12 > 6 ? 70 : 90) && !F.has('idu.smps');
    d.v12 = ease(d.v12, on ? 12 : 0, dt, 0.06); d.v5 = ease(d.v5, d.v12 > 7 ? 5 : 0, dt, 0.02);
    const drv = this.at('idu.fan'), fi = drv ? this.fan[drv.split('.')[0]].i * 310 : 0;
    d.i = d.v5 > 4 && d.vin > 1 ? (4 * this.tol.idle + fi) / Math.max(d.vin, 60) / 0.6 : 0;
    if (d.v5 < 4.3) { Object.assign(d, { st: OFF, t: 0, err: 0, want: 0 }); return; }
    if (d.st === OFF) { d.st = BOOT; d.t = 0; d.rx = this.t; }
    d.t += dt; d.temps = this.readTemps('idu');
    if (d.st === BOOT) { if (d.t > 0.8) { d.st = READY; this.say('คอยล์เย็น: พร้อมทำงาน'); } return; }
    d.fanT = d.run && this.rpmFor('idu') < 150 ? d.fanT + dt : 0;
    const c = d.temps.some(x => x == null) ? 2 : d.fanT > 4 ? 4 : this.t - d.rx > LINK_TIMEOUT ? 1 : 0;
    if (c !== d.err) { d.err = c; if (c) this.say(`คอยล์เย็น: ${CODE[c][0]} ${CODE[c][1]}`); }
    const gap = (d.temps[0] ?? 0) - d.setT;
    d.want = d.run && !d.err && gap > (d.want ? -0.5 : 0.5) ? clamp(Math.round(25 + gap * 10), 20, 90) : 0;
    // a link fault must not stop the indoor side asking, or the link could never recover
    d.st = c && c !== 1 ? FAULT : d.run ? RUN : READY;
  }

  // ---- indoor/outdoor link ----
  path() {
    const o = this.at('odu.com'), i = this.at('idu.com'), box = this.box.on && !this.box.estop;
    return { oBox: box && !!o?.startsWith('box.'), iBox: box && !!i?.startsWith('box.'), direct: o === 'idu.com' };
  }
  put(from, bytes) {
    const tx = [...bytes]; if (this.faults.has('link.noise') && this.random() < 0.6) tx[1 + Math.floor(this.random() * 6)] ^= 1 << Math.floor(this.random() * 8);
    this.wire.frames.push({ from, bytes: tx, t: this.t }); if (this.wire.frames.length > 40) this.wire.frames.shift();
    this.wire.busy = this.t + tx.length * 10 * BIT; this.wire.due = { from, bytes: tx };
  }
  stepLink() {
    const { odu, idu, box, wire } = this, p = this.path();
    if (wire.due && this.t >= wire.busy) {
      const { from, bytes } = wire.due, m = readLink(bytes); wire.due = null;
      const seen = p.oBox || p.iBox; if (seen) m ? box.frames++ : box.badFrames++;
      if (m && from === 'idu') { if (odu.v5 > 4 && (p.direct || (p.oBox && p.iBox))) { odu.rx = this.t; odu.want = m.hz; wire.reply = { from: 'odu', t: this.t + 0.12 }; } else if (box.emuO && p.iBox) wire.reply = { from: 'boxO', t: this.t + 0.12 }; }
      if (m && from === 'boxI' && odu.v5 > 4 && p.oBox) { odu.rx = this.t; odu.want = m.hz; wire.reply = { from: 'odu', t: this.t + 0.12 }; }
      if (m && (from === 'boxO' ? p.iBox : from === 'odu' && (p.direct || (p.oBox && p.iBox))) && idu.v5 > 4) idu.rx = this.t;
    }
    if (wire.due) return;
    if (wire.reply && this.t >= wire.reply.t) {
      const f = wire.reply.from; wire.reply = null;
      if (f === 'boxO') this.put(f, linkFrame(1, this.idu.seq, idu.want, 35, idu.want ? RUN : READY, 0));
      else if (odu.v5 > 4 && !this.faults.has('odu.tx')) this.put(f, linkFrame(1, ++odu.seq, odu.hz, odu.temps[0] ?? -40, odu.st, odu.err));
      return;
    }
    if (wire.reply || this.t - idu.tx < 0.6) return;
    const real = idu.st > BOOT && !this.faults.has('idu.tx');
    if (box.emuI && p.oBox && (!p.iBox || !box.relayI)) { idu.tx = this.t; this.put('boxI', linkFrame(0, ++idu.seq, box.emuHz, 30, RUN, 0)); }
    else if (real && this.at('idu.com')) { idu.tx = this.t; this.put('idu', linkFrame(0, ++idu.seq, idu.want, idu.temps[0] ?? -40, idu.st, idu.err)); }
  }
  // Line level at time t, for the scope: idle high, start bit low, LSB first
  level(t) {
    for (const f of this.wire.frames) { const b = Math.floor((t - f.t) / BIT); if (b >= 0 && b < f.bytes.length * 10) { const k = b % 10; return k === 0 ? 0 : k === 9 ? 1 : f.bytes[Math.floor(b / 10)] >> (k - 1) & 1; } }
    return 1;
  }

  // ---- loads ----
  stepComp(dt) {
    const c = this.comp, o = this.odu, plug = this.at('odu.uvw') === 'comp.uvw', F = this.faults;
    const drive = o.st === RUN && o.vbus > 60 && !F.has('odu.ipm') ? o.hz : 0, open = F.has('comp.open') || F.has('odu.phase'), lock = F.has('comp.lock');
    const spins = plug && !open && !lock && drive > 0;
    c.hz = ease(c.hz, spins ? drive : 0, dt, spins ? 0.15 : 0.5); c.angle += c.hz * dt * 2 * Math.PI;
    const amp = !plug || drive <= 0 ? 0 : lock ? 18 : 0.8 + (c.load / 100) * (2 + drive / 90 * 6);
    const to = [amp * (open ? 1.3 : 1), open ? 0 : amp, amp * (open ? 1.3 : 1)]; c.i = c.i.map((x, k) => ease(x, to[k] * this.tol.comp, dt, 0.05));
    c.p = !plug || drive <= 0 ? 0 : lock ? 260 : open ? 90 : 25 + 18 * c.hz * (c.load / 100);
  }
  rpmFor(board) { const m = this.at(board + '.fan'); return m ? this.fan[m.split('.')[0]].rpm : 0; }
  stepFan(id, dt) {
    const m = this.fan[id], src = this.at(id + '.in'), o = this.odu, d = this.idu; let want = 0;
    if (src === 'odu.fan' && (o.st === START || o.st === RUN) && !this.faults.has('odu.fanDrv')) want = 500 + o.hz * 4;
    if (src === 'idu.fan' && d.st >= READY && d.run && d.err !== 4 && !this.faults.has('idu.fanDrv')) want = d.want ? 1200 : 700;
    const lock = this.faults.has(id + '.lock');
    m.rpm = ease(m.rpm, lock ? 0 : want, dt, lock ? 0.1 : 0.7); if (m.rpm < 1) m.rpm = 0; m.angle += m.rpm / 60 * 2 * Math.PI * dt;
    m.i = ease(m.i, want ? (lock ? 0.35 : 0.02 + 0.13 * (m.rpm / 1000) ** 2) * this.tol.fan : 0, dt, 0.1);
  }

  // ---- USB ----
  measured() {
    const v = this.at('box.in') === 'psu.out' ? this.psu.v : null, p = this.path(), r = x => x == null ? null : +x.toFixed(2);
    const s = this.at('sens.mod') === 'box.modS', c = this.at('comp.mod') === 'box.modC';
    return { t: r(this.t), vin: r(v), mode: this.psu.mode, iO: this.at('box.outO') ? r(this.box.iO) : null, iI: this.at('box.outI') ? r(this.box.iI) : null, estop: this.box.estop,
      link: p.oBox || p.iBox ? { ok: this.box.frames, bad: this.box.badFrames } : null, tempO: s ? this.sens.o : null, tempI: s ? this.sens.i : null, comp: c ? { hz: r(this.comp.hz), i: this.comp.i.map(r) } : null };
  }
  send(type, data) { if (this.usb?.st !== 'พร้อม') return; const f = pack(type, this.usb.seq++, data); this.usb.tx += f.length; for (const m of this.usb.un.push(f)) this.hostGot(m); }
  hostGot(m) { if (m.type === MSG.TELEMETRY) this.usb.host = m.data; else if (m.type === MSG.HELLO) this.usb.hello = m.data; else if (m.type === MSG.ACK) this.usb.ack = m.data; }
  // A command from the computer travels as bytes, is checked by the box, then answered
  command(data) {
    if (this.usb.st !== 'พร้อม') return 'ยังไม่ได้ต่อ USB'; const f = pack(MSG.COMMAND, this.usb.seq++, data); this.usb.rx += f.length;
    const [m] = new Unpacker().push(f), b = this.box; let ok = true;
    if (m.data.cmd === 'relay' && ['O', 'I'].includes(m.data.ch)) b['relay' + m.data.ch] = !!m.data.on; else if (m.data.cmd === 'estop') b.estop = !!m.data.on;
    else if (m.data.cmd === 'emulate' && ['I', 'O'].includes(m.data.side)) b['emu' + m.data.side] = !!m.data.on; else if (m.data.cmd === 'hz' && Number.isFinite(m.data.value)) b.emuHz = clamp(m.data.value, 0, 90); else ok = false;
    this.send(MSG.ACK, { cmd: m.data.cmd, ok }); return ok ? '' : 'กล่องไม่รู้จักคำสั่งนี้';
  }
  stepUsb(dt) {
    const u = this.usb, plug = this.at('box.usb') === 'pc.usb';
    if (!plug) { if (u.st !== 'ถอดอยู่') Object.assign(u, { st: 'ถอดอยู่', host: null, hello: null }); u.t = 0; return; }
    u.t += dt; if (u.t < 0.4) u.st = 'พบอุปกรณ์'; else if (u.t < 1) u.st = 'อ่านข้อมูลอุปกรณ์';
    else if (u.st !== 'พร้อม') { u.st = 'พร้อม'; this.send(MSG.HELLO, { name: 'BoardMind AI', fw: 'sim-0.1', proto: 1 }); }
    if (u.st === 'พร้อม' && this.t - u.last >= 0.1) { u.last = this.t; this.send(MSG.TELEMETRY, this.measured()); }
  }

  // What to draw moving along a cable: strength 0..1, direction (+1 from a to b), and a short reading
  flow(c) {
    const k = PORT[c.a].kind, o = this.odu, d = this.idu, n = (s, dir, text) => ({ s: clamp(s, 0, 1), dir, text });
    if (k === 'mains') {
      const at = c.b, i = at === 'odu.ac' ? o.i : at === 'idu.ac' ? d.i : o.i * (this.feed('odu.ac').metered ? 1 : 0) + d.i * (this.feed('idu.ac').metered ? 1 : 0);
      const v = at === 'odu.ac' ? o.vin : at === 'idu.ac' ? d.vin : this.psu.v, j = Math.min(i, this.psu.limit); return n(v > 1 ? 0.06 + j / 6 : 0, 1, `${v.toFixed(0)} V  ${j.toFixed(2)} A`);
    }
    if (k === 'comm') {
      const f = this.wire.frames.at(-1); if (!f || this.t - f.t > 0.25) return n(0, 1, this.wire.frames.length ? 'รอข้อมูล' : 'ไม่มีข้อมูล');
      const fromO = f.from === 'odu', q = this.path(), touchesO = c.a.startsWith('odu') || c.b.startsWith('odu'), touchesI = c.a.startsWith('idu') || c.b.startsWith('idu');
      const here = touchesO && touchesI ? true : touchesO ? (f.from !== 'boxO' && (fromO || f.from === 'boxI' || q.iBox)) : (f.from !== 'boxI' && (f.from !== 'odu' || q.oBox)); if (!here) return n(0, 1, 'รอข้อมูล');
      const side = touchesO ? 'odu' : 'idu', outward = touchesO ? fromO : f.from === 'idu', aIs = c.a.startsWith(side); return n(0.7, outward === aIs ? 1 : -1, readLink(f.bytes) ? 'ข้อมูลผ่าน' : 'ข้อมูลเพี้ยน');
    }
    if (k === 'uvw') return n(Math.max(...this.comp.i) / 10, 1, `${this.comp.hz.toFixed(0)} Hz  ${this.comp.i.map(x => x.toFixed(1)).join(' / ')} A`);
    if (k === 'fan') { const m = this.fan[c.b.split('.')[0]]; return n(m.i * 3, 1, `${m.rpm.toFixed(0)} rpm`); }
    if (k === 'sensor') { const on = (c.b.startsWith('odu') ? o : d).v5 > 4; return n(on ? 0.12 : 0, 1, this.sens[c.a.endsWith('.o') ? 'o' : 'i'].map(x => x.toFixed(0) + '°').join(' ')); }
    if (k === 'usb') return n(this.usb.st === 'พร้อม' ? 0.5 : 0, 1, this.usb.st);
    return n(this.box.on ? 0.2 : 0, 1, this.box.on ? 'ต่อกับกล่องแล้ว' : 'กล่องไม่มีไฟ');
  }
  save() { return { cables: this.cables.map(c => [c.a, c.b]), faults: [...this.faults], psu: (({ mode, set, limit }) => ({ mode, set, limit }))(this.psu), sens: this.sens, load: this.comp.load, idu: { run: this.idu.run, setT: this.idu.setT }, box: (({ relayO, relayI, emuI, emuO, emuHz }) => ({ relayO, relayI, emuI, emuO, emuHz }))(this.box) }; }
  load(d) {
    this.cables = []; for (const [a, b] of d.cables || []) this.connect(a, b); this.faults = new Set((d.faults || []).filter(x => FAULTS.some(f => f.id === x)));
    Object.assign(this.psu, d.psu); if (d.sens) this.sens = d.sens; if (d.load != null) this.comp.load = d.load; Object.assign(this.idu, d.idu); Object.assign(this.box, d.box); this.log = [];
  }
}
