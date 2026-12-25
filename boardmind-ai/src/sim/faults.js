// Faults that can be injected. dev: where it lives.
const f = (id, dev, name) => ({ id, dev, name });
export const FAULTS = [
  f('odu.fuse', 'odu', 'ฟิวส์ขาด'), f('odu.bridge', 'odu', 'บริดจ์ช็อต'), f('odu.ptc', 'odu', 'PTC ขาด'), f('odu.cap', 'odu', 'C บัสเสื่อม เหลือ 10%'),
  f('odu.smps', 'odu', 'ภาคสวิตชิ่งไม่ทำงาน'), f('odu.v5', 'odu', 'ไฟ 5V หาย'), f('odu.ipm', 'odu', 'IPM ช็อต P-N'), f('odu.phase', 'odu', 'IPM เฟส V ไม่ออก'),
  f('odu.tx', 'odu', 'วงจรส่งสัญญาณเสีย'), f('odu.fanDrv', 'odu', 'วงจรขับพัดลมเสีย'),
  f('idu.smps', 'idu', 'ภาคจ่ายไฟไม่ทำงาน'), f('idu.tx', 'idu', 'วงจรส่งสัญญาณเสีย'), f('idu.fanDrv', 'idu', 'วงจรขับพัดลมเสีย'),
  f('sens.oOpen', 'sens', 'เซนเซอร์คอยล์ร้อนขาด'), f('sens.oShort', 'sens', 'เซนเซอร์คอยล์ร้อนช็อต'), f('sens.iOpen', 'sens', 'เซนเซอร์คอยล์เย็นขาด'),
  f('comp.open', 'comp', 'ขดลวด V ขาด'), f('comp.lock', 'comp', 'คอมฯ ล็อก ไม่หมุน'),
  f('fanO.lock', 'fanO', 'ใบพัดติด'), f('fanI.lock', 'fanI', 'ใบพัดติด'), f('link.noise', 'box', 'สัญญาณรบกวนสายสื่อสาร'),
];
export const CODE = {
  0: ['', ''], 1: ['COM', 'สื่อสารกันไม่ได้'], 2: ['SEN', 'เซนเซอร์ขาดหรือช็อต'], 3: ['VDC', 'ไฟบัสต่ำหรือสูงเกิน'], 4: ['FAN', 'พัดลมไม่หมุน'],
  5: ['CMP', 'กระแสคอมฯ ผิดปกติ'], 6: ['HOT', 'อุณหภูมิท่อออกสูงเกิน'],
};
