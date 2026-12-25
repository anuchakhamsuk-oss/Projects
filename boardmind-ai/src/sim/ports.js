// Every port on the bench. A cable joins two ports of one kind: src to sink, or any two "bi" ports.
const p = (id, kind, role, label) => ({ id, dev: id.split('.')[0], kind, role, label });
export const PORTS = [
  p('psu.out', 'mains', 'src', 'ไฟออก'),
  p('box.in', 'mains', 'sink', 'ไฟเข้า'),
  p('box.outO', 'mains', 'src', 'ไฟไปคอยล์ร้อน'),
  p('box.outI', 'mains', 'src', 'ไฟไปคอยล์เย็น'),
  p('box.comO', 'comm', 'bi', 'สื่อสารคอยล์ร้อน'),
  p('box.comI', 'comm', 'bi', 'สื่อสารคอยล์เย็น'),
  p('box.modS', 'module', 'sink', 'โมดูลเซนเซอร์'),
  p('box.modC', 'module', 'sink', 'โมดูลคอมฯ'),
  p('box.usb', 'usb', 'src', 'USB'),
  p('odu.ac', 'mains', 'sink', 'ไฟเข้า L N'),
  p('odu.com', 'comm', 'bi', 'สายสื่อสาร'),
  p('odu.th', 'sensor', 'sink', 'เซนเซอร์'),
  p('odu.uvw', 'uvw', 'src', 'U V W'),
  p('odu.fan', 'fan', 'src', 'พัดลม'),
  p('idu.ac', 'mains', 'sink', 'ไฟเข้า L N'),
  p('idu.com', 'comm', 'bi', 'สายสื่อสาร'),
  p('idu.th', 'sensor', 'sink', 'เซนเซอร์'),
  p('idu.fan', 'fan', 'src', 'พัดลม'),
  p('fanO.in', 'fan', 'sink', 'ปลั๊กมอเตอร์'),
  p('fanI.in', 'fan', 'sink', 'ปลั๊กมอเตอร์'),
  p('sens.o', 'sensor', 'src', 'ชุดคอยล์ร้อน'),
  p('sens.i', 'sensor', 'src', 'ชุดคอยล์เย็น'),
  p('sens.mod', 'module', 'src', 'ต่อกล่อง'),
  p('comp.uvw', 'uvw', 'sink', 'U V W'),
  p('comp.mod', 'module', 'src', 'ต่อกล่อง'),
  p('pc.usb', 'usb', 'sink', 'USB'),
];
export const PORT = Object.fromEntries(PORTS.map(x => [x.id, x]));
export const KIND = {
  mains: 'ไฟหลัก', comm: 'สื่อสาร', module: 'โมดูล', usb: 'USB', sensor: 'เซนเซอร์', uvw: 'ไฟคอมฯ 3 เฟส', fan: 'พัดลม',
};
// Returns '' when the two ports can be joined, else the reason in Thai
export function mismatch(a, b) {
  const x = PORT[a], y = PORT[b];
  if (!x || !y) return 'ไม่รู้จักพอร์ตนี้';
  if (x.dev === y.dev) return 'อยู่บนอุปกรณ์เดียวกัน';
  if (x.kind !== y.kind) return `หัวปลั๊กไม่ตรงกัน: ${KIND[x.kind]} กับ ${KIND[y.kind]}`;
  if (x.role !== 'bi' && x.role === y.role) return x.role === 'src' ? 'เป็นขาออกทั้งคู่' : 'เป็นขาเข้าทั้งคู่';
  return '';
}
export const DEFAULT_WIRING = [
  ['psu.out', 'box.in'], ['box.outO', 'odu.ac'], ['box.outI', 'idu.ac'], ['box.comO', 'odu.com'], ['box.comI', 'idu.com'],
  ['sens.o', 'odu.th'], ['sens.i', 'idu.th'], ['sens.mod', 'box.modS'], ['odu.uvw', 'comp.uvw'], ['comp.mod', 'box.modC'],
  ['odu.fan', 'fanO.in'], ['idu.fan', 'fanI.in'], ['box.usb', 'pc.usb'],
];
