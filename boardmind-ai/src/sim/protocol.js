// Two protocols, both our own. Real air conditioners use maker-specific frames.
// 1) Indoor/outdoor link, 8 bytes: AA from seq hz temp state err sum
export function linkFrame(from, seq, hz, temp, state, err) {
  const b = [0xaa, from, seq & 255, Math.round(hz) & 255, Math.round(temp + 40) & 255, state & 255, err & 255];
  return [...b, b.reduce((a, x) => a + x, 0) & 255];
}
export function readLink(b) {
  if (b.length !== 8 || b[0] !== 0xaa || (b.slice(0, 7).reduce((a, x) => a + x, 0) & 255) !== b[7]) return null;
  return { from: b[1], seq: b[2], hz: b[3], temp: b[4] - 40, state: b[5], err: b[6] };
}
// 2) Box to computer over USB: B5 4D type seq lenLo lenHi payload crcLo crcHi
export const MSG = { HELLO: 1, TELEMETRY: 2, EVENT: 3, COMMAND: 16, ACK: 17 };
export function crc16(bytes) {
  let c = 0xffff;
  for (const x of bytes) { c ^= x << 8; for (let i = 0; i < 8; i++) c = (c & 0x8000 ? (c << 1) ^ 0x1021 : c << 1) & 0xffff; }
  return c;
}
export function pack(type, seq, data) {
  const body = new TextEncoder().encode(JSON.stringify(data));
  const f = new Uint8Array(body.length + 8);
  f.set([0xb5, 0x4d, type, seq & 255, body.length & 255, body.length >> 8]); f.set(body, 6);
  const c = crc16(f.subarray(2, 6 + body.length)); f[6 + body.length] = c & 255; f[7 + body.length] = c >> 8;
  return f;
}
// Feed bytes in any split; get whole, checked messages out
export class Unpacker {
  constructor() { this.buf = new Uint8Array(0); this.bad = 0; }
  push(chunk) {
    const j = new Uint8Array(this.buf.length + chunk.length); j.set(this.buf); j.set(chunk, this.buf.length);
    const out = []; let i = 0;
    while (j.length - i >= 8) {
      if (j[i] !== 0xb5 || j[i + 1] !== 0x4d) { i++; continue; }
      const n = j[i + 4] | j[i + 5] << 8;
      if (n > 4096) { i++; this.bad++; continue; }
      if (j.length - i < n + 8) break;
      if (crc16(j.subarray(i + 2, i + 6 + n)) !== (j[i + 6 + n] | j[i + 7 + n] << 8)) { this.bad++; i++; continue; }
      try { out.push({ type: j[i + 2], seq: j[i + 3], data: JSON.parse(new TextDecoder().decode(j.subarray(i + 6, i + 6 + n))) }); } catch { this.bad++; }
      i += n + 8;
    }
    this.buf = j.slice(i);
    return out;
  }
}
