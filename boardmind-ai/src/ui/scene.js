// The 3D bench: devices, ports, cables, camera and picking. Reads the simulator, never changes its physics.
import { PORTS, PORT, mismatch } from '../sim/ports.js';
import { CODE } from '../sim/faults.js';
const T = window.THREE;
export const DEV = {
  psu: { name: 'แหล่งจ่ายไฟ AC/DC', at: [-92, -38], h: 24 }, box: { name: 'กล่อง BoardMind AI', at: [0, -38], h: 18 }, pc: { name: 'คอมพิวเตอร์', at: [88, -42], h: 34 },
  odu: { name: 'บอร์ดคอยล์ร้อน', at: [-40, 18], h: 16 }, idu: { name: 'บอร์ดคอยล์เย็น', at: [50, 16], h: 13 },
  fanO: { name: 'พัดลมภายนอก', at: [-106, 12], h: 34 }, fanI: { name: 'พัดลมภายใน', at: [106, 18], h: 22 },
  comp: { name: 'ตัวจำลองคอมเพรสเซอร์', at: [-76, 58], h: 27 }, sens: { name: 'ตัวจำลองเซนเซอร์', at: [18, 58], h: 11 },
};
// Port position inside its device, then the direction its plug points
const PP = {
  'psu.out': [17, 5, 4, 1, 0, 0], 'box.in': [-23, 5, 3, -1, 0, 0], 'box.usb': [23, 5, 3, 1, 0, 0],
  'box.outO': [-18, 5, 14, 0, 0, 1], 'box.comO': [-11, 5, 14, 0, 0, 1], 'box.modC': [-4, 5, 14, 0, 0, 1], 'box.modS': [4, 5, 14, 0, 0, 1], 'box.comI': [11, 5, 14, 0, 0, 1], 'box.outI': [18, 5, 14, 0, 0, 1],
  'odu.ac': [-22, 4, -18, 0, 0, -1], 'odu.com': [20, 4, -18, 0, 0, -1], 'odu.fan': [-29, 4, 6, -1, 0, 0], 'odu.uvw': [-14, 4, 18, 0, 0, 1], 'odu.th': [22, 4, 18, 0, 0, 1],
  'idu.com': [-12, 4, -13, 0, 0, -1], 'idu.ac': [12, 4, -13, 0, 0, -1], 'idu.th': [-14, 4, 13, 0, 0, 1], 'idu.fan': [21, 4, 3, 1, 0, 0],
  'fanO.in': [8, 4, 6, 1, 0, 0], 'fanI.in': [-16, 4, 0, -1, 0, 0], 'comp.uvw': [11, 14, -3, 1, 0, 0], 'comp.mod': [11, 6, 5, 1, 0, 0],
  'sens.o': [-13, 4, 0, -1, 0, 0], 'sens.i': [13, 4, 0, 1, 0, 0], 'sens.mod': [0, 4, -8, 0, 0, -1], 'pc.usb': [-19, 2, 6, -1, 0, 0],
};
const COL = { mains: 0xd8452e, comm: 0xe8b923, module: 0x6b7a80, usb: 0x3d7fd9, sensor: 0x3aa76d, uvw: 0xe07b28, fan: 0x9a5cc4 };

export function createScene(host, labelBox, bench, on) {
  const R = new T.WebGLRenderer({ antialias: true, alpha: true }), S = new T.Scene(), C = new T.PerspectiveCamera(36, 1, 1, 1500);
  host.prepend(R.domElement); R.setPixelRatio(Math.min(devicePixelRatio, 2)); R.shadowMap.enabled = true; R.shadowMap.type = T.PCFSoftShadowMap; R.shadowMap.autoUpdate = false; // refreshed with the screens, a few times a second
  S.add(new T.HemisphereLight(0xffffff, 0x8a9a94, 0.72)); const sun = new T.DirectionalLight(0xfff4e6, 0.72); sun.position.set(-70, 190, 90); sun.castShadow = true;
  Object.assign(sun.shadow.camera, { left: -160, right: 160, top: 120, bottom: -120, far: 500 }); sun.shadow.mapSize.set(2048, 2048); S.add(sun);
  const mat = (c, o) => new T.MeshStandardMaterial({ color: c, roughness: 0.6, metalness: 0.08, ...o });
  const add = (g, geo, m, x, y, z, cast = true) => { const k = new T.Mesh(geo, m); k.position.set(x, y, z); k.castShadow = cast; k.receiveShadow = true; g.add(k); return k; };
  const box = (g, w, h, d, c, x, y, z, o) => add(g, new T.BoxGeometry(w, h, d), mat(c, o), x, y, z);
  const cyl = (g, r, h, c, x, y, z, o) => add(g, new T.CylinderGeometry(r, r, h, 32), mat(c, o), x, y, z);
  box(S, 270, 5, 160, 0xc9a677, 0, -3.6, 0); box(S, 250, 0.8, 142, 0x3f7f86, 0, -0.6, 0, { roughness: 0.95 });
  for (const [x, z] of [[-128, -72], [128, -72], [-128, 72], [128, 72]]) box(S, 7, 90, 7, 0x6d7b80, x, -51, z);

  const G = {}, hits = [], leds = {}, spin = {}, screens = {};
  for (const id in DEV) { G[id] = new T.Group(); G[id].position.set(DEV[id].at[0], 0, DEV[id].at[1]); G[id].userData.dev = id; S.add(G[id]); }
  const led = (id, name, x, y, z, c, r = 0.8) => { const m = add(G[id], new T.SphereGeometry(r, 12, 10), mat(0x333a3d), x, y, z, false); leds[id + '.' + name] = { m, c: new T.Color(c) }; };
  const screen = (id, w, h, px, x, y, z, rx = 0) => {
    const cv = document.createElement('canvas'); cv.width = px; cv.height = Math.round(px * h / w); const tx = new T.CanvasTexture(cv); tx.minFilter = T.LinearFilter;
    const m = add(G[id], new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map: tx }), x, y, z, false); m.rotation.x = rx; screens[id] = { cv, g: cv.getContext('2d'), tx };
  };
  // supply
  { const g = G.psu; box(g, 32, 20, 26, 0xe4e6e1, 0, 10, 0); box(g, 32.2, 3, 26.2, 0x44525a, 0, 18.7, 0); screen('psu', 18, 8, 288, -4, 12, 13.1); cyl(g, 2.4, 2, 0x2d373c, 11, 13, 13.6).rotation.x = Math.PI / 2; cyl(g, 1.6, 2, 0x2d373c, 11, 7.5, 13.6).rotation.x = Math.PI / 2; led('psu', 'on', -11, 5, 13.2, 0x35d07f); }
  // BoardMind box: sloped lid with a screen
  { const g = G.box; box(g, 45, 10, 27, 0x26343a, 0, 5.4, 0); const lid = box(g, 45, 1.6, 27, 0x0b6a63, 0, 12.4, -0.4); lid.rotation.x = 0.17; box(g, 45, 4, 4, 0x26343a, 0, 11.6, -11.4); screen('box', 27, 14, 432, -6, 13.35, -0.4, -Math.PI / 2 + 0.17);
    cyl(g, 3.2, 1.4, 0xe8c23a, 15, 12.9, 3.2); cyl(g, 2.3, 2.4, 0xc4281e, 15, 14, 3.2); led('box', 'on', 13, 13.9, -5.4, 0x35d07f); led('box', 'com', 17, 13.9, -5.4, 0xffc53a); }
  // laptop
  { const g = G.pc; box(g, 38, 1.6, 26, 0xaab4b8, 0, 1, 4); box(g, 34, 0.3, 12, 0x3c474c, 0, 1.9, 1); box(g, 10, 0.2, 6, 0x8d989c, 0, 1.9, 12); const l = box(g, 38, 25, 1.2, 0xaab4b8, 0, 14, -11); l.rotation.x = -0.2; screen('pc', 35, 22, 560, 0, 14.2, -10.3, -0.2); }
  const pcb = (g, w, d, c) => { box(g, w, 1, d, c, 0, 2.4, 0); for (const sx of [-1, 1]) for (const sz of [-1, 1]) cyl(g, 1, 2, 0xc9cfd1, sx * (w / 2 - 2), 1, sz * (d / 2 - 2)); };
  // outdoor board
  { const g = G.odu; pcb(g, 58, 36, 0x14714c);
    for (const x of [-4, 7]) { cyl(g, 4.6, 13, 0x23282c, x, 9.4, -8); cyl(g, 4.1, 0.3, 0xb7bfc3, x, 16, -8); } box(g, 9, 5, 2.4, 0x17191b, -14, 5.4, -9);
    box(g, 8, 2.6, 3, 0xe2dccb, -23, 4.2, -10); box(g, 5, 6, 2.4, 0x2f6fb5, -23, 6, -4); box(g, 6, 5, 6, 0x24282b, -16, 5.4, -1);
    box(g, 22, 2.6, 9, 0x202427, -9, 4.2, 9); for (let i = 0; i < 6; i++) box(g, 0.8, 6, 10, 0xb7c0c4, -18 + i * 3.6, 8.4, 9, { metalness: 0.5, roughness: 0.4 });
    box(g, 8, 7, 7, 0xe2b04a, 4, 6.4, 3); box(g, 5, 7.6, 7.8, 0x4a4038, 4, 6.5, 3); box(g, 8, 1, 8, 0x15181a, 18, 3.4, 3); for (let i = 0; i < 9; i++) box(g, 1.4, 0.7, 0.8, i % 2 ? 0x1b1d1f : 0xcdb28a, 10 + (i * 5) % 17, 3.2, 10 + (i * 3) % 6);
    led('odu', 'on', 13, 3.8, -5, 0x35d07f); led('odu', 'err', 17, 3.8, -5, 0xff3b30); led('odu', 'com', 21, 3.8, -5, 0xffc53a); }
  // indoor board
  { const g = G.idu; pcb(g, 42, 26, 0x2a6b8f); cyl(g, 3, 9, 0x23282c, 12, 7.4, -4); box(g, 6, 5, 5, 0xe2b04a, 4, 5.4, -4); box(g, 5, 5, 2, 0x2f6fb5, 17, 5.4, -6); box(g, 7, 1, 7, 0x15181a, -7, 3.4, 1); box(g, 5, 4, 4, 0xe6e9ea, 12, 4.9, 6);
    led('idu', 'on', -16, 3.8, -5, 0x35d07f); led('idu', 'err', -16, 3.8, -2, 0xff3b30); led('idu', 'com', -16, 3.8, 1, 0xffc53a); }
  // outdoor fan: axial blades on a stand, faces the technician
  { const g = G.fanO; box(g, 16, 2, 14, 0x55636a, 0, 1, 0); box(g, 4, 16, 3, 0x55636a, 0, 9, -5); const m = cyl(g, 5, 9, 0xd7dbd9, 0, 18, -3); m.rotation.x = Math.PI / 2; const r = new T.Group(); r.position.set(0, 18, 3.2); g.add(r); cyl(r, 2.8, 3, 0x3b474d, 0, 0, 0).rotation.x = Math.PI / 2;
    for (let i = 0; i < 3; i++) { const a = new T.Group(); a.rotation.z = i * 2.094; r.add(a); const b = box(a, 6.4, 11, 0.5, i ? 0x4b98a4 : 0xe07b28, 0, 8, 0); b.rotation.y = 0.45; } spin.fanO = [r, 'z']; }
  // indoor fan: long cross-flow drum
  { const g = G.fanI; box(g, 34, 2, 14, 0x55636a, 0, 1, 0); for (const x of [-15, 15]) box(g, 1.6, 14, 10, 0xd7dbd9, x, 8, 0); const m = cyl(g, 4, 5, 0xd7dbd9, -11, 9, 0); m.rotation.z = Math.PI / 2; const r = new T.Group(); r.position.set(3, 9, 0); g.add(r); for (const x of [-10, 10]) cyl(r, 5.4, 0.6, 0x3b474d, x, 0, 0).rotation.z = Math.PI / 2;
    for (let i = 0; i < 14; i++) { const a = i / 14 * 2 * Math.PI, b = box(r, 20, 0.4, 2, i ? 0x4b98a4 : 0xe07b28, 0, Math.cos(a) * 4.6, Math.sin(a) * 4.6); b.rotation.x = a + 0.5; } spin.fanI = [r, 'x']; }
  // compressor simulator: motor drum with a marked rotor on top
  { const g = G.comp; box(g, 26, 2, 24, 0x55636a, 0, 1, 0); cyl(g, 9, 19, 0x2b3438, 0, 11.5, 0); cyl(g, 9.2, 1.4, 0xe07b28, 0, 6, 0); const r = new T.Group(); r.position.set(0, 22, 0); g.add(r); cyl(r, 6.5, 1.6, 0xb7c0c4, 0, 0, 0, { metalness: 0.5 }); box(r, 11, 0.5, 1.6, 0xe07b28, 0, 1, 0); spin.comp = [r, 'y']; led('comp', 'on', 0, 14, 9.2, 0xffa23a, 1.1); }
  // sensor simulator
  { const g = G.sens; box(g, 26, 7, 15, 0xe4e6e1, 0, 3.6, 0); box(g, 24, 0.4, 13, 0x3aa76d, 0, 7.2, 0); for (let i = 0; i < 5; i++) { cyl(g, 1.6, 1.8, 0x26343a, -9 + i * 4.5, 8.2, 1.5); box(g, 0.4, 0.2, 1.4, 0xffffff, -9 + i * 4.5, 9.2, 0.9); } }

  const world = id => { const a = DEV[PORT[id].dev].at, p = PP[id]; return new T.Vector3(a[0] + p[0], p[1], a[1] + p[2]); }, out = id => new T.Vector3(...PP[id].slice(3)), pm = {};
  for (const p of PORTS) {
    const g = G[p.dev], q = PP[p.id], m = box(g, q[3] ? 3 : 4.4, 3.2, q[3] ? 4.4 : 3, COL[p.kind], q[0], q[1], q[2]); pm[p.id] = m;
    const h = add(g, new T.SphereGeometry(3.6, 8, 6), new T.MeshBasicMaterial({ visible: false }), q[0], q[1], q[2], false); h.receiveShadow = false; h.userData.port = p.id; hits.push(h);
  }
  const solids = Object.values(G);

  // ---- cables ----
  const cg = new T.Group(); S.add(cg); let cab = {}, key = '';
  const curve = (a, da, b, db, n = 0) => {
    const len = a.distanceTo(b), A = a.clone().addScaledVector(da, Math.min(6, len / 3)), B = b.clone().addScaledVector(db, Math.min(6, len / 3)), pts = [a, A];
    if (len > 26) for (const t of [0.33, 0.67]) { const m = A.clone().lerp(B, t); m.y = 0.9 + n % 4 * 0.5; pts.push(m); }
    return new T.CatmullRomCurve3([...pts, B, b], false, 'centripetal');
  };
  const drop = o => { cg.remove(o); o.geometry.dispose(); o.material.dispose(); };
  function rebuild() {
    for (const c of Object.values(cab)) { drop(c.tube); c.dots.forEach(drop); } cab = {};
    bench.cables.forEach((c, n) => {
      const k = PORT[c.a].kind, cv = curve(world(c.a), out(c.a), world(c.b), out(c.b), n), r = k === 'mains' || k === 'uvw' ? 0.85 : 0.55;
      const tube = new T.Mesh(new T.TubeGeometry(cv, 60, r, 8), mat(COL[k], { roughness: 0.5 })); tube.castShadow = true; tube.userData.cable = c.id; cg.add(tube);
      const num = Math.max(4, Math.round(cv.getLength() / 8)), dots = Array.from({ length: num }, () => { const d = new T.Mesh(new T.SphereGeometry(r * 1.75, 10, 8), new T.MeshBasicMaterial({ color: 0xffffff })); d.visible = false; cg.add(d); return d; });
      cab[c.id] = { c, cv, tube, dots, ph: 0, mid: cv.getPointAt(0.5) };
    });
  }
  let ghost = null;
  function rubber(from, to) {
    if (ghost) { S.remove(ghost); ghost.geometry.dispose(); ghost.material.dispose(); ghost = null; } if (!from) return;
    ghost = new T.Mesh(new T.TubeGeometry(curve(world(from), out(from), to, new T.Vector3(0, 1, 0)), 40, 0.7, 6), new T.MeshBasicMaterial({ color: COL[PORT[from].kind], transparent: true, opacity: 0.75 })); S.add(ghost);
  }

  // ---- camera ----
  const HOME = { x: 0, y: 2, z: 4, yaw: 0.12, tilt: 0.8, d: 292 }, cam = { ...HOME }; let goal = null, w = 1, h = 1;
  const wide = () => Math.max(1, 1.5 / C.aspect);
  function place() { const d = cam.d * wide(); C.position.set(cam.x + Math.sin(cam.yaw) * Math.cos(cam.tilt) * d, cam.y + Math.sin(cam.tilt) * d, cam.z + Math.cos(cam.yaw) * Math.cos(cam.tilt) * d); C.lookAt(cam.x, cam.y, cam.z); C.updateMatrixWorld(); }
  const zoom = f => { goal = null; cam.d = Math.min(420, Math.max(28, cam.d * f)); };
  const look = id => { const yaw = cam.yaw + Math.atan2(Math.sin(0.12 - cam.yaw), Math.cos(0.12 - cam.yaw)); goal = id ? { x: DEV[id].at[0], y: DEV[id].h * 0.35, z: DEV[id].at[1], yaw, tilt: 0.72, d: 88 } : { ...HOME, yaw }; };
  const pan = (dx, dy) => { goal = null; const s = cam.d * wide() / h * 0.65, c = Math.cos(cam.yaw), n = Math.sin(cam.yaw); cam.x = Math.max(-130, Math.min(130, cam.x - (dx * c + dy * n) * s)); cam.z = Math.max(-80, Math.min(80, cam.z - (dy * c - dx * n) * s)); };
  new ResizeObserver(() => { w = host.clientWidth || 1; h = host.clientHeight || 1; R.setSize(w, h, false); C.aspect = w / h; C.updateProjectionMatrix(); }).observe(host);

  // ---- picking and dragging ----
  const ray = new T.Raycaster(), ptr = new Map(); let act = null, pend = null, focus = null, over = null;
  const aim = e => { const r = R.domElement.getBoundingClientRect(); ray.setFromCamera({ x: (e.clientX - r.left) / r.width * 2 - 1, y: 1 - (e.clientY - r.top) / r.height * 2 }, C); };
  const portAt = e => { aim(e); return ray.intersectObjects(hits)[0]?.object.userData.port ?? null; };
  const devAt = e => { aim(e); let o = ray.intersectObjects(solids, true).find(x => x.object.material.visible !== false)?.object; while (o && !o.userData.dev) o = o.parent; return o?.userData.dev ?? null; };
  const floor = e => { aim(e); return ray.ray.intersectPlane(new T.Plane(new T.Vector3(0, 1, 0), -4), new T.Vector3()) || new T.Vector3(); };
  const cancel = () => { pend = null; over = null; rubber(null); };
  function join(a, b) { const why = bench.connect(a, b); on.wire(why); }
  const el = R.domElement;
  el.addEventListener('pointerdown', e => {
    try { el.setPointerCapture(e.pointerId); } catch { /* synthetic pointer */ } ptr.set(e.pointerId, [e.clientX, e.clientY]);
    if (ptr.size > 1) { act = { kind: 'pinch' }; rubber(null); return; }
    const p = portAt(e); act = { kind: p ? 'port' : 'cam', port: p, x: e.clientX, y: e.clientY, moved: false, pan: e.button === 2 || e.shiftKey };
  });
  el.addEventListener('pointermove', e => {
    const old = ptr.get(e.pointerId); if (!old) { host.style.cursor = portAt(e) ? 'crosshair' : ''; return; }
    if (act.kind === 'pinch' && ptr.size === 2) {
      const o = [...ptr.entries()].find(([k]) => k !== e.pointerId)[1], was = Math.hypot(old[0] - o[0], old[1] - o[1]), now = Math.hypot(e.clientX - o[0], e.clientY - o[1]);
      if (now > 1) zoom(was / now); pan((e.clientX - old[0]) / 2, (e.clientY - old[1]) / 2); ptr.set(e.pointerId, [e.clientX, e.clientY]); return;
    }
    if (!act.moved && Math.hypot(e.clientX - act.x, e.clientY - act.y) > 6) {
      act.moved = true;
      if (act.kind === 'port') { // grabbing a used port pulls that plug out and keeps hold of the other end
        const c = bench.cables.find(c => c.a === act.port || c.b === act.port); if (c) { act.port = c.a === act.port ? c.b : c.a; bench.disconnect(c.id); on.wire('', true); } pend = act.port;
      }
    }
    if (act.moved && act.kind === 'port') { over = portAt(e); rubber(act.port, over && over !== act.port ? world(over) : floor(e)); }
    else if (act.moved && act.kind === 'cam') { const dx = e.clientX - old[0], dy = e.clientY - old[1]; if (act.pan) pan(dx, dy); else { goal = null; cam.yaw -= dx * 0.007; cam.tilt = Math.min(1.5, Math.max(0.08, cam.tilt + dy * 0.006)); } }
    ptr.set(e.pointerId, [e.clientX, e.clientY]);
  });
  const up = (e, ok) => {
    if (!ptr.delete(e.pointerId)) return; if (act?.kind === 'pinch') { if (!ptr.size) act = null; return; }
    const a = act; act = null; if (!a) return; if (!ok) return cancel();
    if (a.kind === 'port' && a.moved) { const t = portAt(e); cancel(); if (t && t !== a.port) join(a.port, t); return; }
    if (a.moved) return;
    if (a.kind === 'port') { // tap one port, then another
      if (pend && pend !== a.port) { const f = pend; cancel(); return join(f, a.port); }
      if (pend === a.port) return cancel(); focus = PORT[a.port].dev; if (!bench.at(a.port)) pend = a.port; on.pick(focus, a.port); return;
    }
    cancel(); const d = devAt(e); if (d) { focus = d; on.pick(d); }
  };
  el.addEventListener('pointerup', e => up(e, true)); el.addEventListener('pointercancel', e => up(e, false));
  el.addEventListener('contextmenu', e => e.preventDefault()); el.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(e.deltaY * 0.001)); }, { passive: false });
  el.addEventListener('dblclick', e => { const d = devAt(e); if (d) look(d); });

  // ---- labels ----
  const L = {}; const lab = (k, cls) => { if (!L[k]) { L[k] = document.createElement('span'); labelBox.append(L[k]); } L[k].className = cls; L[k].dataset.seen = 1; return L[k]; };
  const put = (e, v, txt) => { const p = v.clone().project(C); if (p.z > 1) { e.style.display = 'none'; return; } e.style.display = ''; if (e.textContent !== txt) e.textContent = txt; const hw = txt.length * 3.4 + 8, x = (p.x + 1) / 2 * w; e.style.transform = `translate(${(x > -20 && x < w + 20 ? Math.max(hw, Math.min(w - hw, x)) : x).toFixed(1)}px,${((1 - p.y) / 2 * h).toFixed(1)}px) translate(-50%,-100%)`; };
  function labels() {
    for (const k in L) L[k].dataset.seen = '';
    for (const id in DEV) { const err = id === 'odu' || id === 'idu' ? bench[id].err : 0; put(lab('d' + id, err ? 'err' : ''), new T.Vector3(DEV[id].at[0], DEV[id].h + 3, DEV[id].at[1]), DEV[id].name + (err ? ' ' + CODE[err][0] : '')); }
    const near = cam.d < 170 && focus; // port names only where they are readable or useful
    for (const p of PORTS) { const can = pend && p.id !== pend && !bench.at(p.id) && !mismatch(pend, p.id); if (can || p.id === pend || (!pend && near && p.dev === focus)) { const v = world(p.id); v.y += 4; put(lab('p' + p.id, 'port' + (can ? ' ok' : '')), v, p.label); } }
    for (const k in L) if (!L[k].dataset.seen) { L[k].remove(); delete L[k]; }
  }

  // ---- screens ----
  function draw(id, bg, fn) { const s = screens[id], { g, cv } = s; g.fillStyle = bg; g.fillRect(0, 0, cv.width, cv.height); g.textBaseline = 'alphabetic'; fn(g, cv.width, cv.height); s.tx.needsUpdate = true; }
  const F = (g, px, c, b) => { g.font = `${b ? 600 : 400} ${px}px "IBM Plex Sans Thai",Sarabun,Tahoma,sans-serif`; g.fillStyle = c; };
  function paint() {
    const p = bench.psu, n = (x, d = 0) => x == null ? '--' : x.toFixed(d);
    draw('psu', p.on ? '#10251d' : '#141a1c', (g, W) => { if (!p.on) { F(g, 40, '#6d7b80'); g.fillText('OFF', 104, 78); return; } F(g, 54, '#6df0b0', 1); g.fillText(`${n(p.v)} V`, 16, 58); g.fillText(`${n(p.i, 2)} A`, 16, 114); F(g, 30, p.cc ? '#ff8d6b' : '#9fc9b6', 1); g.fillText(p.cc ? 'LIMIT' : p.mode, W - 100, 56); });
    const t = bench.box.on ? bench.measured() : null;
    draw('box', t ? '#0d1f22' : '#141a1c', (g, W, H) => { if (!t) return; F(g, 34, '#8fe3d6', 1); g.fillText('BoardMind AI', 18, 44); F(g, 28, '#e8f3f1'); g.fillText(`ไฟเข้า  ${n(t.vin)} V`, 18, 94); g.fillText(`คอยล์ร้อน  ${n(t.iO, 2)} A`, 18, 132); g.fillText(`คอยล์เย็น  ${n(t.iI, 2)} A`, 18, 170); g.fillStyle = t.estop ? '#ff8d6b' : '#ffd166'; g.fillText(t.estop ? 'ตัดฉุกเฉินอยู่' : t.link ? `สื่อสาร ${t.link.ok} เสีย ${t.link.bad}` : 'ยังไม่ได้ต่อสายสื่อสาร', 18, H - 14); });
    const u = bench.usb, d = u.host; draw('pc', '#10181c', (g, W, H) => { F(g, 28, '#8fe3d6', 1); g.fillText('BoardMind Studio', 24, 44); F(g, 22, u.st === 'พร้อม' ? '#6df0b0' : '#ffb199'); g.fillText('USB ' + u.st, W - 210, 44); if (!d) { F(g, 28, '#a2afb3'); g.fillText('รอข้อมูลจากกล่อง', 24, 180); return; }
      F(g, 24, '#e8f3f1'); [`ไฟเข้า ${n(d.vin)} V`, `คอยล์ร้อน ${n(d.iO, 2)} A`, `คอยล์เย็น ${n(d.iI, 2)} A`, `คอมฯ ${d.comp ? n(d.comp.hz) + ' Hz' : '--'}`].forEach((x, i) => g.fillText(x, 24, 92 + i * 36));
      const tr = bench.trace; g.strokeStyle = '#ffd166'; g.lineWidth = 3; g.beginPath(); tr.forEach((q, i) => g.lineTo(270 + i / 400 * (W - 294), 220 - q.i / 10 * 140)); g.stroke(); F(g, 18, '#a2afb3'); g.fillText('กระแสเข้า', 270, 250); F(g, 20, '#a2afb3'); bench.log.slice(-2).forEach((l, i) => g.fillText(l.text, 24, H - 48 + i * 30)); });
  }

  let tick = 1; const lit = (k, v) => { const l = leds[k]; l.m.material.emissive.copy(l.c); l.m.material.emissiveIntensity = v; };
  function frame(dt, speed) {
    if (goal) { let far = 0; const f = 1 - Math.exp(-dt * 6); for (const k in goal) { const g = goal[k] - cam[k]; far = Math.max(far, Math.abs(g) / (k === 'yaw' || k === 'tilt' ? 0.01 : 0.5)); cam[k] += g * f; } if (far < 1) goal = null; }
    const now = bench.cables.map(c => c.id).join(); if (now !== key) { key = now; rebuild(); }
    for (const c of Object.values(cab)) { const f = bench.flow(c.c); c.ph = (c.ph + f.dir * dt * Math.min(speed, 2) * (0.12 + f.s * 0.5) * 60 / c.cv.getLength() + 1) % 1; c.dots.forEach((d, i) => { d.visible = f.s > 0; if (f.s > 0) { d.position.copy(c.cv.getPointAt((i / c.dots.length + c.ph) % 1)); d.scale.setScalar(0.75 + f.s * 0.5); } }); }
    for (const [id, a] of [['fanO', bench.fan.fanO.angle], ['fanI', bench.fan.fanI.angle], ['comp', bench.comp.angle]]) spin[id][0].rotation[spin[id][1]] = -a * 0.2; // slowed so the eye can follow
    const com = bench.wire.busy > bench.t ? 1 : 0; lit('psu.on', +bench.psu.on); lit('box.on', +bench.box.on); lit('box.com', com * +bench.box.on); for (const b of ['odu', 'idu']) { lit(b + '.on', bench[b].v5 > 4 ? 1 : 0); lit(b + '.com', bench[b].v5 > 4 ? com : 0); lit(b + '.err', bench[b].err && bench.t % 1 < 0.5 ? 1 : 0); } lit('comp.on', Math.min(1, Math.max(...bench.comp.i) / 3));
    for (const p of PORTS) { const can = pend && p.id !== pend && !bench.at(p.id) && !mismatch(pend, p.id), m = pm[p.id]; m.scale.setScalar(p.id === pend || p.id === over ? 1.6 : can ? 1.35 : 1); m.material.emissive.setHex(can || p.id === pend ? COL[p.kind] : 0); m.material.emissiveIntensity = 0.7; }
    place(); if ((tick += dt) > 0.2) { tick = 0; paint(); R.shadowMap.needsUpdate = true; } R.render(S, C); labels();
  }
  const xy = v => { const p = v.clone().project(C), r = el.getBoundingClientRect(); return [r.left + (p.x + 1) / 2 * r.width, r.top + (1 - p.y) / 2 * r.height]; };
  return { frame, look, zoom, focus: d => { focus = d; }, cancel, pending: () => pend, portXY: id => { place(); return xy(world(id)); }, cam };
}
