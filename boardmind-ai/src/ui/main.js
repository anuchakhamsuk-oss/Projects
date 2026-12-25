import { Bench } from '../sim/bench.js';
import { createScene } from './scene.js';
import { createPanel } from './panel.js';
import { PORT } from '../sim/ports.js';
const $ = id => document.getElementById(id), KEY = 'boardmind-bench-1', bench = new Bench(); let scene = null, panel, hintEnd = 0, dirty = false;
const say = (t, s = 4) => { if (!t) return; $('hint').textContent = t; hintEnd = performance.now() + s * 1000; };
const saved = () => { dirty = true; };
const start = data => {
  try { data ||= JSON.parse(localStorage.getItem(KEY)); } catch { /* storage blocked or damaged: start fresh */ }
  if (data?.cables) bench.load(data); else bench.wireAll();
  panel = createPanel($('tabs'), $('panel'), bench, { look: d => scene?.look(d), focus: d => scene?.focus(d), say, saved });
  try {
    scene = createScene($('view'), $('labels'), bench, {
      pick(d, port) { panel.pick(d); if (port) say(bench.at(port) ? `${PORT[port].label}: ลากปลั๊กออกเพื่อถอด` : `${PORT[port].label}: แตะพอร์ตที่สว่างเพื่อต่อสาย`); },
      wire(why, quiet) { if (!quiet) say(why || 'ต่อสายแล้ว'); panel.wired(); saved(); },
    });
  } catch (e) { console.error(e); $('hint').textContent = 'เครื่องนี้แสดงภาพ 3 มิติไม่ได้ แต่ยังใช้แผงควบคุมได้'; hintEnd = Infinity; }
  panel.show(); if (scene) say('ลากเพื่อหมุน เลื่อนล้อหรือถ่างนิ้วเพื่อซูม ลากจากพอร์ตสีเพื่อต่อสาย กดเปิดไฟเพื่อเริ่ม', 12);
  $('power').onclick = () => { panel.stopTest(); panel.show(); bench.psu.on = !bench.psu.on; bench.say(bench.psu.on ? 'เปิดไฟ' : 'ปิดไฟ'); if (bench.psu.on && !bench.cables.some(c => c.a === 'psu.out')) say('แหล่งจ่ายยังไม่ได้ต่อสายไปไหน'); };
  $('estop').onclick = () => { panel.stopTest(); panel.show(); bench.box.estop = !bench.box.estop; bench.say(bench.box.estop ? 'กดตัดฉุกเฉิน' : 'ปลดตัดฉุกเฉิน'); };
  $('all').onclick = () => scene?.look(null); $('in').onclick = () => scene?.zoom(0.8); $('out').onclick = () => scene?.zoom(1.25);
  addEventListener('keydown', e => { if (e.key === 'Escape') scene?.cancel(); });
  let last = performance.now(), slow = 0;
  const loop = now => {
    const dt = Math.min((now - last) / 1000, 0.1), sp = +$('speed').value; last = now; bench.advance(dt * sp); scene?.frame(dt, sp);
    if ((slow += dt) > 0.15) {
      slow = 0; panel.refresh(); const p = $('power'), on = bench.psu.on; p.textContent = on ? 'ปิดไฟ' : 'เปิดไฟ'; p.className = on ? 'stop' : 'main'; $('estop').textContent = bench.box.estop ? 'ปลดตัดฉุกเฉิน' : 'ตัดฉุกเฉิน';
      if (now > hintEnd) $('hint').textContent = ''; if (dirty) { dirty = false; try { localStorage.setItem(KEY, JSON.stringify(bench.save())); } catch { /* storage blocked */ } }
    }
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop); window.boardmind = { bench, scene };
};
const hot = window.claude?.hot; hot?.snapshot(() => bench.save());
if (hot?.ready) hot.ready(start); else start(hot?.data);
