import { useState } from 'react'
import { api, fileUrl } from '../lib/api.ts'
import { useAct, useGet } from '../lib/hooks.ts'
import { useLang } from '../lib/i18n.tsx'
import { Button, Dialog, Load, Status } from './kit.tsx'

type Result = { kind: string; preview: boolean; added: number; unchanged: number; errors: { line: number; error: string }[]; error_count: number }
const NAMES: Record<string, [string, string]> = {
  accounts: ['Accounts', 'บัญชีโซเชียลและร้านค้า'], account_metrics: ['Account statistics', 'สถิติบัญชี'], content_metrics: ['Post statistics', 'สถิติโพสต์'], transactions: ['Revenue and expenses', 'รายรับรายจ่าย'],
  leads: ['Leads', 'ลูกค้าเป้าหมาย'], affiliate_products: ['Affiliate products', 'สินค้าแอฟฟิลิเอต'], affiliate_stats: ['Affiliate report', 'รายงานแอฟฟิลิเอต'], shop_products: ['Shop products', 'สินค้าในร้าน'],
  shop_orders: ['Shop orders', 'คำสั่งซื้อในร้าน'], digital_orders: ['Digital orders', 'คำสั่งซื้อสินค้าดิจิทัล'],
}
/** CSV import. The file is always checked first; nothing is saved until the owner confirms. */
export function ImportDialog({ open, onClose, kind: fixed }: { open: boolean; onClose: () => void; kind?: string }) {
  const { t, lang } = useLang(), q = useGet<{ kind: string; required: string[]; optional: string[] }[]>(open ? '/imports' : null), { act, busy } = useAct()
  const [kind, setKind] = useState(fixed ?? 'accounts'), [file, setFile] = useState<File | null>(null), [r, setR] = useState<Result | null>(null)
  const name = (k: string) => NAMES[k]?.[lang === 'th' ? 1 : 0] ?? k
  const send = async (f: File, k: string, preview: boolean) => { const d = new FormData(); d.append('file', f); return api.post<Result>(`/imports/${k}?preview=${preview}`, d) }
  const check = async (f: File | null, k: string) => { setR(null); if (f) setR((await act(() => send(f, k, true))) ?? null) }
  const done = () => { setFile(null); setR(null); onClose() }
  return (
    <Dialog open={open} onClose={done} title={t('Import from a CSV file', 'นำเข้าจากไฟล์ CSV')} footer={<><Button tone="quiet" onClick={done}>{t('Cancel', 'ยกเลิก')}</Button>
      <Button tone="primary" busy={busy} disabled={!r?.added} onClick={async () => { const x = await act(() => send(file!, kind, false)); if (x) { setR(x); done() } }}>{r?.added ? t(`Import ${r.added} rows`, `นำเข้า ${r.added} แถว`) : t('Import', 'นำเข้า')}</Button></>}>
      <Load q={q}>{(kinds) => {
        const k = kinds.find((x) => x.kind === kind)
        return (
          <div className="space-y-4">
            {!fixed && <div><label htmlFor="imp-kind" className="mb-1 block font-medium">{t('What is in the file?', 'ในไฟล์คือข้อมูลอะไร')}</label>
              <select id="imp-kind" className="field" value={kind} onChange={(e) => { setKind(e.target.value); void check(file, e.target.value) }}>{kinds.map((x) => <option key={x.kind} value={x.kind}>{name(x.kind)}</option>)}</select></div>}
            <p className="text-dim">{t('Required columns: ', 'คอลัมน์ที่ต้องมี: ')}<span className="font-mono text-[13px] text-ink">{k?.required.join(', ')}</span>. <a className="text-accent underline" href={fileUrl(`/imports/${kind}/template`)} download>{t('Download an empty template', 'ดาวน์โหลดแบบฟอร์มเปล่า')}</a></p>
            <div><label htmlFor="imp-file" className="mb-1 block font-medium">{t('CSV file', 'ไฟล์ CSV')}</label>
              <input id="imp-file" type="file" accept=".csv,text/csv" className="field file:mr-3 file:rounded-sm file:border-0 file:bg-hover file:px-2.5 file:py-1 file:text-ink" onChange={(e) => { const f = e.target.files?.[0] ?? null; setFile(f); void check(f, kind) }} /></div>
            {r && <div className="rounded-lg border border-line-strong p-3.5" aria-live="polite">
              <p className="font-medium">{t(`${r.added} new rows, ${r.unchanged} already recorded or updated, ${r.error_count} with problems`, `แถวใหม่ ${r.added} · มีอยู่แล้วหรืออัปเดต ${r.unchanged} · มีปัญหา ${r.error_count}`)}</p>
              <p className="mt-0.5 text-dim">{t('Nothing is saved yet. Rows with problems are skipped.', 'ยังไม่ได้บันทึก แถวที่มีปัญหาจะถูกข้าม')}</p>
              {r.errors.length > 0 && <ul className="mt-2.5 max-h-40 space-y-1 overflow-y-auto text-[13px]">{r.errors.map((e) => <li key={e.line}><Status tone="bad">{t(`Line ${e.line}`, `บรรทัด ${e.line}`)}</Status> <span className="text-dim">{e.error}</span></li>)}</ul>}
            </div>}
          </div>)
      }}</Load>
    </Dialog>
  )
}
