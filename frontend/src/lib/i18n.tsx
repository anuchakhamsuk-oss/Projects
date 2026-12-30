import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

export type Lang = 'th' | 'en'
export type T = (en: string, th: string) => string
const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: T }>({ lang: 'en', setLang: () => {}, t: (en) => en })

export function I18n({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem('ros.lang') as Lang) || (navigator.language.startsWith('en') ? 'en' : 'th'))
  useEffect(() => { localStorage.setItem('ros.lang', lang); document.documentElement.lang = lang }, [lang])
  const v = useMemo(() => ({ lang, setLang, t: ((en, th) => (lang === 'th' ? th : en)) as T }), [lang])
  return <Ctx.Provider value={v}>{children}</Ctx.Provider>
}
export const useLang = () => useContext(Ctx)
export const useT = () => useContext(Ctx).t

/** Labels for codes that the backend stores in English. */
export const LABELS: Record<string, [string, string]> = {
  // engines
  agency: ['Agency', 'งานบริการ'], affiliate: ['Affiliate', 'แอฟฟิลิเอต'], youtube: ['YouTube', 'YouTube'], social: ['Social media', 'โซเชียลมีเดีย'],
  digital: ['Digital products', 'สินค้าดิจิทัล'], ecommerce: ['Shopee & e-commerce', 'Shopee และอีคอมเมิร์ซ'], radar: ['Opportunity radar', 'เรดาร์โอกาส'], general: ['General', 'ทั่วไป'],
  // statuses
  queued: ['Waiting', 'รอคิว'], running: ['Running', 'กำลังทำ'], succeeded: ['Done', 'สำเร็จ'], failed: ['Failed', 'ล้มเหลว'], cancelled: ['Cancelled', 'ยกเลิก'],
  pending: ['Waiting', 'รออยู่'], approved: ['Approved', 'อนุมัติ'], rejected: ['Rejected', 'ไม่อนุมัติ'], expired: ['Expired', 'หมดอายุ'],
  active: ['Active', 'ใช้งาน'], paused: ['Paused', 'พักไว้'], archived: ['Archived', 'เก็บเข้าคลัง'],
  idea: ['Needs facts', 'รอใส่ข้อมูล'], scripted: ['Script ready', 'มีสคริปต์แล้ว'], rendering: ['Rendering', 'กำลังเรนเดอร์'], ready: ['Video ready', 'วิดีโอพร้อม'],
  awaiting_approval: ['Needs approval', 'รออนุมัติ'], scheduled: ['Scheduled', 'ตั้งเวลาแล้ว'], publishing: ['Publishing', 'กำลังโพสต์'], published: ['Published', 'เผยแพร่แล้ว'],
  assisted_ready: ['Ready to post by hand', 'พร้อมโพสต์เอง'], needs_check: ['Check if it posted', 'ตรวจว่าโพสต์แล้วไหม'],
  new: ['New', 'ใหม่'], qualified: ['Qualified', 'มีแนวโน้ม'], contacted: ['Contacted', 'ติดต่อแล้ว'], proposal: ['Proposal', 'เสนอราคา'], won: ['Won', 'ปิดการขาย'], lost: ['Lost', 'ไม่สำเร็จ'],
  draft: ['Draft', 'ร่าง'], sent: ['Sent', 'ส่งแล้ว'], accepted: ['Accepted', 'ตกลงแล้ว'], declined: ['Declined', 'ปฏิเสธ'], delivered: ['Delivered', 'ส่งมอบแล้ว'],
  candidate: ['Candidate', 'กำลังพิจารณา'], promoted: ['Promoted', 'กำลังโปรโมต'], live: ['On sale', 'วางขาย'], retired: ['Retired', 'เลิกขาย'],
  paid: ['Paid', 'ชำระแล้ว'], prepared: ['Ready to send', 'พร้อมส่ง'], refunded: ['Refunded', 'คืนเงินแล้ว'],
  to_ship: ['To ship', 'รอจัดส่ง'], shipped: ['Shipped', 'ส่งแล้ว'], completed: ['Completed', 'เสร็จสิ้น'], returned: ['Returned', 'คืนสินค้า'],
  open: ['Open', 'เปิดอยู่'], testing: ['Testing', 'กำลังทดสอบ'], adopted: ['Adopted', 'นำไปใช้'], dropped: ['Dropped', 'ตัดออก'],
  concluded: ['Concluded', 'สรุปผลแล้ว'], stopped: ['Stopped', 'หยุดแล้ว'], proposed: ['Proposed', 'เสนอ'], applied: ['Applied, watching', 'ใช้แล้ว กำลังติดตาม'],
  confirmed: ['Kept', 'คงไว้'], rolled_back: ['Undone', 'ย้อนกลับแล้ว'],
  healthy: ['Healthy', 'ปกติ'], attention: ['Needs attention', 'ควรดูแล'], broken: ['Broken', 'มีปัญหา'], unknown: ['Not checked', 'ยังไม่มีข้อมูล'],
  // categories and kinds
  revenue: ['Revenue', 'รายได้'], expense: ['Expense', 'รายจ่าย'], sales: ['Sales', 'ยอดขาย'], project: ['Projects', 'งานโปรเจกต์'], commission: ['Commission', 'คอมมิชชัน'], fees: ['Fees', 'ค่าธรรมเนียม'],
  cogs: ['Cost of goods', 'ต้นทุนสินค้า'], goods: ['Cost of goods', 'ต้นทุนสินค้า'], product: ['Product sales', 'ขายสินค้า'], equipment: ['Equipment', 'อุปกรณ์'], internet: ['Internet', 'อินเทอร์เน็ต'], salary: ['Wages', 'ค่าแรง'], rent: ['Rent', 'ค่าเช่า'], tax: ['Tax', 'ภาษี'], shipping: ['Shipping', 'ค่าส่ง'], refund: ['Refunds', 'คืนเงิน'], tools: ['Tools', 'เครื่องมือ'], ads: ['Advertising', 'โฆษณา'], other: ['Other', 'อื่น ๆ'],
  note: ['Note', 'โน้ต'], call: ['Call', 'โทร'], message: ['Message', 'ข้อความ'], meeting: ['Meeting', 'ประชุม'], research: ['Research', 'ค้นข้อมูล'], stage: ['Stage', 'สถานะ'],
  // script parts
  hook: ['Hook', 'เปิดเรื่อง'], problem: ['Problem', 'ปัญหา'], point: ['Point', 'ประเด็น'], step: ['Step', 'ขั้นตอน'], result: ['Result', 'ผลลัพธ์'], before: ['Before', 'ก่อน'], after: ['After', 'หลัง'],
  caution: ['Caution', 'ข้อควรระวัง'], disclosure: ['Disclosure', 'แจ้งค่าคอมมิชชัน'], cta: ['Call to action', 'ชวนทำต่อ'],
  // quality checks
  no_gaps: ['Every fact is filled in', 'ใส่ข้อเท็จจริงครบ'], no_misleading_claims: ['No misleading claims', 'ไม่มีคำอ้างที่ทำให้เข้าใจผิด'], no_injected_text: ['No machine instructions in the text', 'ไม่มีข้อความสั่งงานแฝง'],
  affiliate_disclosed: ['Commission is disclosed', 'แจ้งว่าได้รับค่าคอมมิชชัน'], original: ['Different from your other videos', 'ไม่ซ้ำกับวิดีโออื่นของคุณ'], readable_pace: ['Readable pace', 'ความเร็วอ่านทัน'], media_rights: ['You have the rights to the video', 'มีสิทธิ์ใช้วิดีโอนี้'],
  // decision rules
  posting_hour: ['Posting time', 'เวลาโพสต์'], topic_weight: ['Topic mix', 'สัดส่วนหัวข้อ'], format_weight: ['Format mix', 'สัดส่วนรูปแบบ'], allocation: ['Work per account', 'การแบ่งงานให้บัญชี'],
  affiliate_status: ['Affiliate product', 'สินค้าแอฟฟิลิเอต'], engine_priority: ['Business focus', 'ลำดับความสำคัญของธุรกิจ'],
  // account health
  no_metrics: ['No statistics yet', 'ยังไม่มีสถิติ'], stale_metrics: ['Statistics are over 14 days old', 'สถิติเก่ากว่า 14 วัน'], never_published: ['Nothing published yet', 'ยังไม่เคยโพสต์'], inactive: ['No post for 21 days', 'ไม่ได้โพสต์มา 21 วัน'], recent_failures: ['Recent posts failed', 'โพสต์ล่าสุดล้มเหลว'],
}
export function useLabel() {
  const { lang } = useContext(Ctx)
  return (code: string | null | undefined) => (code ? (LABELS[code]?.[lang === 'th' ? 1 : 0] ?? code.replaceAll('_', ' ')) : '')
}

/** The backend explains refusals in English. The ones an owner meets often are translated here. */
const ERRORS: [RegExp, string][] = [
  [/^offline$/, 'ติดต่อระบบไม่ได้ ตรวจว่า Revenue OS กำลังทำงานอยู่'],
  [/^wrong password$|current password is wrong/, 'รหัสผ่านไม่ถูกต้อง'],
  [/too many attempts; wait (\d+)/, 'ลองผิดหลายครั้งเกินไป รอ $1 วินาที'],
  [/at least 10 characters/, 'รหัสผ่านต้องยาวอย่างน้อย 10 ตัวอักษร'],
  [/switch to your real data/, 'สลับไปที่ข้อมูลจริงก่อนทำรายการนี้'],
  [/missing facts before rendering/, 'ใส่ข้อเท็จจริงที่ขาดให้ครบก่อนเรนเดอร์'],
  [/quality gate has open issues: (.*)/, 'ยังไม่ผ่านการตรวจคุณภาพ: $1'],
  [/publishing is turned off for (.*)/, 'ปิดสิทธิ์โพสต์ของ $1 อยู่'],
  [/already queued or published on (.*)/, 'อยู่ในคิวหรือโพสต์บน $1 แล้ว'],
  [/render or attach a video first/, 'เรนเดอร์หรือแนบวิดีโอก่อน'],
  [/account is already registered/, 'ลงทะเบียนบัญชีนี้ไว้แล้ว'],
  [/is not a valid (.*)/, 'รูปแบบไม่ถูกต้อง: $1'],
  [/app credentials in Settings first/, 'ใส่ข้อมูลแอปของแพลตฟอร์มในหน้าการตั้งค่าก่อน'],
  [/asked not to be contacted/, 'ลูกค้ารายนี้ขอไม่ให้ติดต่อ'],
  [/marked gaps before sending/, 'เติมช่องว่างที่ทำเครื่องหมายไว้ก่อนส่ง'],
  [/confirm that you own the rights|usage rights/, 'ยืนยันสิทธิ์ในไฟล์นี้ก่อน'],
  [/attach the file customers/, 'แนบไฟล์ที่ลูกค้าจะได้รับก่อนวางขาย'],
  [/already exists|already in the list|already recorded/, 'มีรายการนี้อยู่แล้ว'],
  [/finish every task first/, 'ทำงานย่อยให้ครบก่อน'],
  [/raise the spending limit/, 'ใส่รหัสผ่านเพื่อเพิ่มวงเงิน'],
  [/automatic publishing needs a connected account/, 'การโพสต์อัตโนมัติต้องเชื่อมต่อบัญชีก่อน'],
  [/no local AI server/, 'ไม่พบ AI ในเครื่องที่กำลังทำงาน'],
  [/program not found: (.*)/, 'ไม่พบโปรแกรม $1'],
  [/missing column\(s\): (.*)/, 'ไฟล์ขาดคอลัมน์: $1'],
  [/not found/, 'ไม่พบรายการนี้'],
]
export function errorText(e: unknown, lang: Lang): string {
  const m = e instanceof Error ? e.message : String(e)
  if (lang === 'en') return m === 'offline' ? 'Cannot reach Revenue OS. Check that it is running.' : m.charAt(0).toUpperCase() + m.slice(1)
  for (const [re, th] of ERRORS) { const hit = m.match(re); if (hit) return th.replace(/\$(\d)/g, (_, i) => hit[+i] ?? '') }
  return m
}
