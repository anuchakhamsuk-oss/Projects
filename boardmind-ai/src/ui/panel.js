// Side panel. Controls are built once per view; numbers are refreshed in place so sliders are never interrupted.
import { PORTS, PORT, KIND, mismatch } from '../sim/ports.js';
import { FAULTS, CODE } from '../sim/faults.js';
import { ST } from '../sim/bench.js';
import { readLink } from '../sim/protocol.js';
import { Tester, HW, judge, evidence, twin } from '../sim/tester.js';
import { MODEL } from '../sim/model.js';
import { DEV } from './scene.js';
const n = (x, d = 0, u = '') => x == null ? 'ไม่มีข้อมูล' : x.toFixed(d) + u;
const TABS = [['ai', 'ตรวจ AI'], ['dev', 'อุปกรณ์'], ['wire', 'สาย'], ['fault', 'จุดเสีย'], ['plot', 'กราฟ'], ['usb', 'USB']];
export function createPanel(tabs, el, b, go) {
  let test = null, res = null, secret = null, msg = '', hw = HW.map(h => h.id); let tab = 'dev', dev = 'box', live = [], reads = {};
  const rows = list => '<dl>' + list.map(([k, f], i) => { reads['r' + i] = f; return `<dt>${k}</dt><dd data-r="r${i}"></dd>`; }).join('') + '</dl>';
  const slide = (id, label, min, max, step, v, unit) => `<label class="f"><span>${label}<b data-v="${id}">${v}${unit}</b></span><input type="range" data-s="${id}" data-u="${unit}" min="${min}" max="${max}" step="${step}" value="${v}"></label>`;
  const check = (id, label, on) => `<label class="ck"><input type="checkbox" data-c="${id}" ${on ? 'checked' : ''}><span>${label}</span></label>`;
  const err = d => d.err ? `${CODE[d.err][0]} ${CODE[d.err][1]}` : 'ไม่มี', deg = x => x == null ? 'อ่านไม่ได้' : x.toFixed(1) + '°C';
  const set = { // sliders and selects: id -> write to the simulator
    volt: v => { b.psu.set = +v; }, limit: v => { b.psu.limit = +v; }, mode: v => { b.psu.mode = v; b.psu.set = v === 'AC' ? 220 : 310; show(); }, o0: v => { b.sens.o[0] = +v; }, o1: v => { b.sens.o[1] = +v; }, o2: v => { b.sens.o[2] = +v; }, i0: v => { b.sens.i[0] = +v; }, i1: v => { b.sens.i[1] = +v; },
    load: v => { b.comp.load = +v; }, setT: v => { b.idu.setT = +v; }, hz: v => { b.box.emuHz = +v; },
  };
  const chk = { run: v => { b.idu.run = v; }, rO: v => { b.box.relayO = v; }, rI: v => { b.box.relayI = v; }, emI: v => { b.box.emuI = v; }, emO: v => { b.box.emuO = v; } };
  const D = {
    psu: () => `<p class="dim">จ่ายไฟทดสอบและจำกัดกระแส ตั้งลิมิตต่ำไว้ก่อนเมื่อสงสัยว่าบอร์ดช็อต</p>` + rows([['แรงดันออก', () => n(b.psu.v, 0, ' V')], ['กระแส', () => n(b.psu.i, 2, ' A')], ['กำลังปรากฏ', () => n(b.psu.p, 0, ' VA')], ['จำกัดกระแส', () => b.psu.cc ? '!ทำงานอยู่' : 'ไม่ทำงาน']]) +
      `<label class="f">ชนิดไฟ<select data-s="mode"><option value="AC" ${b.psu.mode === 'AC' ? 'selected' : ''}>AC 50 Hz</option><option value="DC" ${b.psu.mode === 'DC' ? 'selected' : ''}>DC</option></select></label>` + slide('volt', 'ตั้งแรงดัน', 0, b.psu.mode === 'AC' ? 260 : 380, 5, b.psu.set, ' V') + slide('limit', 'จำกัดกระแส', 0.5, 20, 0.5, b.psu.limit, ' A'),
    box: () => `<p class="dim">ตัวต้นแบบที่เราจะผลิต คั่นกลางระหว่างแหล่งจ่ายกับบอร์ด วัดกระแส ดักฟังสายสื่อสาร และแสดงตัวแทนบอร์ดที่ขาดไปได้</p>` + rows([['ไฟเข้า', () => n(b.measured().vin, 0, ' V')], ['กระแสคอยล์ร้อน', () => n(b.measured().iO, 2, ' A')], ['กระแสคอยล์เย็น', () => n(b.measured().iI, 2, ' A')], ['ข้อมูลดี / เสีย', () => `${b.box.frames} / ${b.box.badFrames}`], ['USB', () => b.usb.st]]) +
      check('rO', 'จ่ายไฟคอยล์ร้อน', b.box.relayO) + check('rI', 'จ่ายไฟคอยล์เย็น', b.box.relayI) + check('emI', 'กล่องแสดงเป็นคอยล์เย็น (ตอนไม่ได้ต่อบอร์ดเย็น)', b.box.emuI) + check('emO', 'กล่องแสดงเป็นคอยล์ร้อน (ตอนไม่ได้ต่อบอร์ดร้อน)', b.box.emuO) + slide('hz', 'ความถี่ที่สั่งแทนคอยล์เย็น', 0, 90, 5, b.box.emuHz, ' Hz'),
    odu: () => rows([['สถานะ', () => ST[b.odu.st]], ['รหัสผิดปกติ', () => (b.odu.err ? '!' : '') + err(b.odu)], ['ฟิวส์', () => b.odu.fuse ? 'ดี' : '!ขาด'], ['ไฟบัส P-N', () => n(b.odu.vbus, 0, ' V')], ['ริปเปิล', () => n(b.odu.ripple ?? 0, 1, ' V')], ['ไฟ 15V', () => n(b.odu.v15, 1, ' V')], ['ไฟ 12V', () => n(b.odu.v12, 1, ' V')], ['ไฟ 5V', () => n(b.odu.v5, 1, ' V')], ['รีเลย์คร่อม PTC', () => b.odu.relay ? 'ต่อ' : 'เปิด'], ['PTC', () => n(b.odu.ptcT, 0, '°C')], ['สั่งคอมฯ', () => `${n(b.odu.hz)} จาก ${n(b.odu.want)} Hz`], ['อากาศนอก', () => deg(b.odu.v5 > 4 ? b.odu.temps[0] : null)], ['คอยล์', () => deg(b.odu.v5 > 4 ? b.odu.temps[1] : null)], ['ท่อออก', () => deg(b.odu.v5 > 4 ? b.odu.temps[2] : null)]]),
    idu: () => rows([['สถานะ', () => ST[b.idu.st]], ['รหัสผิดปกติ', () => (b.idu.err ? '!' : '') + err(b.idu)], ['ไฟ 12V', () => n(b.idu.v12, 1, ' V')], ['ไฟ 5V', () => n(b.idu.v5, 1, ' V')], ['ขอความถี่คอมฯ', () => n(b.idu.want, 0, ' Hz')], ['อุณหภูมิห้อง', () => deg(b.idu.v5 > 4 ? b.idu.temps[0] : null)], ['คอยล์', () => deg(b.idu.v5 > 4 ? b.idu.temps[1] : null)]]) + check('run', 'สั่งเปิดแอร์จากรีโมต', b.idu.run) + slide('setT', 'ตั้งอุณหภูมิ', 16, 30, 1, b.idu.setT, '°C'),
    fanO: () => rows([['ความเร็ว', () => n(b.fan.fanO.rpm, 0, ' rpm')], ['กระแส', () => n(b.fan.fanO.i * 1000, 0, ' mA')]]), fanI: () => rows([['ความเร็ว', () => n(b.fan.fanI.rpm, 0, ' rpm')], ['กระแส', () => n(b.fan.fanI.i * 1000, 0, ' mA')]]),
    comp: () => `<p class="dim">โหลดแทนคอมเพรสเซอร์ ไม่มีน้ำยาและไม่มีวงจรความเย็น</p>` + rows([['ความถี่', () => n(b.comp.hz, 0, ' Hz')], ['กระแส U', () => n(b.comp.i[0], 1, ' A')], ['กระแส V', () => n(b.comp.i[1], 1, ' A')], ['กระแส W', () => n(b.comp.i[2], 1, ' A')], ['กำลัง', () => n(b.comp.p, 0, ' W')]]) + slide('load', 'โหลด', 0, 100, 5, b.comp.load, '%'),
    sens: () => `<p class="dim">แทนเซนเซอร์ NTC 10k จริงด้วยค่าที่ปรับได้</p>` + slide('o0', 'อากาศนอก', -10, 55, 1, b.sens.o[0], '°C') + slide('o1', 'คอยล์ร้อน', -10, 80, 1, b.sens.o[1], '°C') + slide('o2', 'ท่อออกคอมฯ', 0, 130, 1, b.sens.o[2], '°C') + slide('i0', 'อุณหภูมิห้อง', 10, 40, 1, b.sens.i[0], '°C') + slide('i1', 'คอยล์เย็น', -10, 40, 1, b.sens.i[1], '°C'),
    pc: () => rows([['USB', () => b.usb.st], ['อุปกรณ์', () => b.usb.hello?.name ?? 'ยังไม่พบ'], ['เฟิร์มแวร์', () => b.usb.hello?.fw ?? 'ยังไม่พบ']]),
  };
  const name = id => `${DEV[PORT[id].dev].name} (${PORT[id].label})`;
  const title = id => id === 'ok' ? 'ไม่พบจุดเสีย' : (f => (f.dev === 'box' ? '' : DEV[f.dev].name + ': ') + f.name)(FAULTS.find(f => f.id === id));
  const stopTest = () => { test?.cancel(); test = null; };
  function begin() {
    msg = ''; res = null; try { test = new Tester(b, (f, note) => { test = null; res = { f, note }; if (tab === 'ai') show(); }); b.say('เริ่มตรวจอัตโนมัติ'); } catch (e) { msg = e.message; } show();
  }
  function hide() { stopTest(); res = null; b.repair(); secret = FAULTS[Math.floor(Math.random() * FAULTS.length)].id; b.setFault(secret, true); msg = 'ซ่อนจุดเสียไว้ 1 จุดแล้ว กดเริ่มตรวจได้เลย'; show(); }
  function verdict() {
    const j = judge(MODEL, res.f, hw), ev = evidence(MODEL, res.f, hw), t = twin(j[0].id), ok = secret && b.faults.size === 1 && b.faults.has(secret);
    return (res.note ? `<p class="bad">${res.note}</p>` : '') + `<h3>ผลตรวจ</h3>` + j.slice(0, 3).filter((x, i) => !i || x.p > 0.005).map(x => `<div class="sus"><span>${title(x.id)}</span><b>${x.p > 0.99 ? 'มากกว่า 99' : Math.round(x.p * 100)}%</b><i style="width:${x.p * 100}%"></i></div>`).join('') +
      (t ? `<p>กล่องแยกสองจุดนี้เองไม่ได้ ${t.how}</p>` : '') + (ev.length ? `<h3>ค่าที่ต่างจากบอร์ดดี</h3><ul id="log">${ev.map(e => `<li>${e.label}: ${e.got < -0.01 ? 'ไม่ได้วัด เพราะหยุดก่อน' : +e.got.toFixed(2)} <span class="dim">(บอร์ดดีราว ${+e.ok.toFixed(2)})</span></li>`).join('')}</ul>` : '') +
      (ok ? `<div class="row"><button data-act="reveal">ดูเฉลย</button></div>` : '') + `<p class="dim">เปอร์เซ็นต์ใช้เทียบกันเองเท่านั้น โปรแกรมเรียนจากบอร์ดจำลอง และคิดว่าเสียจุดเดียว</p>`;
  }
  function show() {
    reads = {}; live = []; tabs.innerHTML = TABS.map(([k, t]) => `<button role="tab" data-t="${k}" aria-selected="${k === tab}">${t}</button>`).join('');
    if (tab === 'ai') {
      el.innerHTML = `<h2>ตรวจอัตโนมัติ</h2><p class="dim">กล่องจ่ายไฟทีละบอร์ด ตั้งลิมิตกระแส แล้วสรุปจากค่าที่วัดได้เท่านั้น ใช้เวลาจำลองราว 40 วินาที</p><div class="row"><button class="main" data-act="${test ? 'stop' : 'begin'}">${test ? 'หยุดตรวจ' : 'เริ่มตรวจ'}</button><button data-act="hide">สุ่มจุดเสียแบบซ่อน</button></div><p>${msg}</p>` +
        (test ? `<p data-r="step"></p><progress id="prog" max="1"></progress>` : '') + (res ? verdict() : '') + `<h3>หัววัดที่กล่องมี</h3><p class="dim">เอาออกแล้วดูว่ายังวินิจฉัยได้ไหม</p>` + HW.map(h => `<label class="ck"><input type="checkbox" data-hw="${h.id}" ${hw.includes(h.id) ? 'checked' : ''}><span>${h.name}</span></label>`).join('');
      reads.step = () => test?.label ?? ''; live = [() => { const p = el.querySelector('#prog'); if (p && test) p.value = test.progress; }];
    }
    if (tab === 'dev') el.innerHTML = `<label class="f">เลือกอุปกรณ์<select data-dev>${Object.keys(DEV).map(k => `<option value="${k}" ${k === dev ? 'selected' : ''}>${DEV[k].name}</option>`).join('')}</select></label><button data-look>ซูมดูใกล้ๆ</button><h3>${DEV[dev].name}</h3>${D[dev]()}`;
    if (tab === 'wire') {
      const free = PORTS.filter(p => !b.at(p.id)), op = free.map(p => `<option value="${p.id}">${name(p.id)}</option>`).join('');
      el.innerHTML = `<h2>สายที่ต่ออยู่ ${b.cables.length} เส้น</h2><p class="dim">ลากจากพอร์ตหนึ่งไปอีกพอร์ตบนโต๊ะ หรือแตะทีละพอร์ต ลากปลั๊กออกเพื่อถอด</p><div class="row"><button data-act="all">ต่อครบชุด</button><button data-act="none">ถอดทั้งหมด</button></div>` +
        b.cables.map((c, i) => { reads['f' + i] = () => b.flow(c).text; return `<div class="cab"><span>${name(c.a)} ไป ${name(c.b)}<br><span class="dim" data-r="f${i}"></span></span><button data-off="${c.id}">ถอด</button></div>`; }).join('') +
        (free.length > 1 ? `<h3>ต่อสายจากรายการ</h3><label class="f">จาก<select id="wa">${op}</select></label><label class="f">ไป<select id="wb"></select></label><button class="main" data-act="join">ต่อสาย</button>` : '');
      const a = el.querySelector('#wa'); if (a) { const fill = () => { const ok = free.filter(p => !mismatch(a.value, p.id)); el.querySelector('#wb').innerHTML = ok.map(p => `<option value="${p.id}">${name(p.id)}</option>`).join('') || '<option value="">ไม่มีพอร์ตที่เข้ากันว่างอยู่</option>'; }; a.onchange = fill; fill(); }
    }
    if (tab === 'fault') el.innerHTML = `<h2>ใส่จุดเสีย</h2><p class="dim">ติ๊กแล้วดูว่าบอร์ดแสดงอาการอย่างไร ใส่พร้อมกันหลายจุดได้</p><button data-act="fix">ซ่อมทั้งหมดและเปลี่ยนฟิวส์</button>` + [...new Set(FAULTS.map(f => f.dev))].map(d => `<h3>${d === 'box' ? 'สายสื่อสาร' : DEV[d].name}</h3>` + FAULTS.filter(f => f.dev === d).map(f => `<label class="ck"><input type="checkbox" data-f="${f.id}" ${b.faults.has(f.id) ? 'checked' : ''}><span>${f.name}</span></label>`).join('')).join('');
    if (tab === 'plot') { el.innerHTML = `<h2>สายสื่อสาร</h2><canvas class="plot" id="p0"></canvas><p class="dim">ลอจิกของข้อมูลชุดล่าสุด 1200 บิตต่อวินาที เป็นโปรโตคอลที่เราตั้งเอง ไม่ใช่ของยี่ห้อใด</p>${rows([['ชุดล่าสุด', () => { const f = b.wire.frames.at(-1); if (!f) return 'ยังไม่มี'; const m = readLink(f.bytes); return m ? `${m.from ? 'คอยล์ร้อน' : 'คอยล์เย็น'} ${m.hz} Hz ${m.temp}°C` : '!ผลรวมไม่ตรง'; }]])}<p><code data-r="hex"></code></p><h3>ไฟบัส (V)</h3><canvas class="plot" id="p1"></canvas><h3>กระแสเข้า (A)</h3><canvas class="plot" id="p2"></canvas><h3>ความถี่คอมฯ (Hz)</h3><canvas class="plot" id="p3"></canvas>`; reads.hex = () => b.wire.frames.at(-1)?.bytes.map(x => x.toString(16).padStart(2, '0')).join(' ') ?? ''; live = [plots]; }
    if (tab === 'usb') { el.innerHTML = `<h2>ข้อมูลที่คอมฯ ได้รับ</h2><p class="dim">เห็นเฉพาะสิ่งที่กล่องวัดได้ผ่านสายที่ต่อจริง เครื่องจริงจะเห็นเท่านี้เหมือนกัน</p>` + rows([['สถานะ', () => b.usb.st], ['รับแล้ว', () => n(b.usb.tx / 1024, 1, ' KB')], ['ไฟเข้า', () => n(b.usb.host?.vin, 0, ' V')], ['กระแสคอยล์ร้อน', () => n(b.usb.host?.iO, 2, ' A')], ['กระแสคอยล์เย็น', () => n(b.usb.host?.iI, 2, ' A')], ['ความถี่คอมฯ', () => n(b.usb.host?.comp?.hz, 0, ' Hz')]]) + `<h3>ส่งคำสั่งไปที่กล่อง</h3><div class="row"><button data-cmd='{"cmd":"relay","ch":"O","on":false}'>ตัดไฟคอยล์ร้อน</button><button data-cmd='{"cmd":"relay","ch":"O","on":true}'>จ่ายไฟคอยล์ร้อน</button></div><p data-r="ack" class="dim"></p><h3>เหตุการณ์</h3><ul id="log"></ul>`; reads.ack = () => b.usb.ack ? `กล่องตอบ: ${b.usb.ack.cmd} ${b.usb.ack.ok ? 'สำเร็จ' : 'ไม่สำเร็จ'}` : ''; let last = null; live = [() => { const e = b.log.at(-1); if (e === last && last) return; last = e; el.querySelector('#log').innerHTML = b.log.slice(-25).reverse().map(l => `<li>${l.t.toFixed(1)} วิ ${l.text}</li>`).join('') || '<li class="dim">ยังไม่มี</li>'; }]; }
    refresh();
  }
  function plot(id, pts, max, step) {
    const c = el.querySelector('#' + id); if (!c) return; const q = Math.min(devicePixelRatio, 2), W = c.clientWidth, H = c.clientHeight; if (c.width !== W * q) { c.width = W * q; c.height = H * q; } const g = c.getContext('2d'), s = getComputedStyle(document.body); g.setTransform(q, 0, 0, q, 0, 0); g.clearRect(0, 0, W, H);
    g.fillStyle = s.color; g.font = '12px sans-serif'; const y = v => H - 8 - v / max * (H - 24); if (!step) { g.globalAlpha = 0.25; g.fillRect(0, y(max), W, 1); g.fillRect(0, y(0), W, 1); g.globalAlpha = 0.8; g.fillText(max, 6, y(max) - 3); g.globalAlpha = 1; }
    g.strokeStyle = getComputedStyle(c).getPropertyValue('--act') && getComputedStyle(tabs.querySelector('[aria-selected=true]')).borderBottomColor; g.lineWidth = 2; g.beginPath(); pts.forEach((v, i) => { const x = i / Math.max(pts.length - 1, 1) * W; if (step && i) g.lineTo(x, y(pts[i - 1])); g.lineTo(x, y(v)); }); g.stroke();
  }
  function plots() { const f = b.wire.frames.at(-1), N = 360, t0 = f ? f.t - 0.004 : 0; plot('p0', Array.from({ length: N }, (_, i) => b.level(t0 + i / N * 0.076)), 1, true); const t = b.trace; plot('p1', t.map(x => x.bus), 400); plot('p2', t.map(x => x.i), 12); plot('p3', t.map(x => x.hz), 100); }
  function refresh() { for (const e of el.querySelectorAll('[data-r]')) { let v = String(reads[e.dataset.r]?.() ?? ''); const bad = v[0] === '!'; if (bad) v = v.slice(1); if (e.textContent !== v) e.textContent = v; if (e.tagName === 'DD') e.classList.toggle('bad', bad); } live.forEach(f => f()); }
  tabs.onclick = e => { const t = e.target.dataset.t; if (t) { tab = t; show(); } };
  el.addEventListener('input', e => { const d = e.target.dataset; if (d.s && set[d.s]) { const o = el.querySelector(`[data-v="${d.s}"]`); if (o) o.textContent = e.target.value + d.u; set[d.s](e.target.value); go.saved(); } });
  el.addEventListener('change', e => { const d = e.target.dataset; if (d.c) chk[d.c](e.target.checked); if (d.f) { b.setFault(d.f, e.target.checked); secret = null; } if (d.hw) { hw = HW.map(h => h.id).filter(x => x === d.hw ? e.target.checked : hw.includes(x)); show(); } if ('dev' in d) { dev = e.target.value; go.focus(dev); show(); } go.saved(); });
  el.addEventListener('click', e => { const t = e.target.closest('button'), d = t?.dataset; if (!d) return; if ('look' in d) go.look(dev); if (d.off) { b.disconnect(+d.off); show(); } if (d.cmd) go.say(b.command(JSON.parse(d.cmd))); if (d.act === 'begin') return begin(); if (d.act === 'hide') return hide(); if (d.act === 'stop') { stopTest(); msg = 'หยุดแล้ว'; } if (d.act === 'reveal') { msg = 'เฉลย: ' + title(secret); secret = null; go.say(msg); } if (['all', 'none', 'fix'].includes(d.act)) { stopTest(); secret = null; } if (d.act === 'all') b.wireAll(); if (d.act === 'none') b.cables = []; if (d.act === 'fix') b.repair(); if (d.act === 'join') go.say(b.connect(el.querySelector('#wa').value, el.querySelector('#wb').value)); if (d.act) show(); go.saved(); });
  return { show, refresh, stopTest, pick(d) { dev = d; tab = 'dev'; show(); }, wired() { if (tab === 'wire') show(); } };
}
