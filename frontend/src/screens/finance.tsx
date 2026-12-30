import { Clock, Plus, Upload } from 'lucide-react'
import { useState } from 'react'
import { api } from '../lib/api.ts'
import { baht, change, day, hours, pct, today } from '../lib/format.ts'
import { useGet } from '../lib/hooks.ts'
import { useLabel, useLang } from '../lib/i18n.tsx'
import type { Account, Finance, TimeRow, Tx } from '../lib/types.ts'
import { useFormDialog, type Field } from '../ui/form.tsx'
import { ImportDialog } from '../ui/import.tsx'
import { Button, Load, Page, Panel, Segmented, Stat, Stats, Table } from '../ui/kit.tsx'
import { MonthlyProfit, RankBars, useRanked } from '../ui/money.tsx'

export const ENGINES = ['agency', 'affiliate', 'youtube', 'social', 'digital', 'ecommerce', 'radar', 'general']
export function useEngineOptions() { const l = useLabel(); return ENGINES.map((value) => ({ value, label: l(value) })) }

export default function FinanceScreen() {
  const { t, lang } = useLang(), label = useLabel(), rank = useRanked(), engines = useEngineOptions()
  const [kind, setKind] = useState(''), [imp, setImp] = useState(false), [form, open] = useFormDialog()
  const f = useGet<Finance>('/finance?days=30'), tx = useGet<Tx[]>(`/transactions?limit=500${kind && `&kind=${kind}`}`), time = useGet<TimeRow[]>('/time'), accs = useGet<Account[]>('/accounts').data ?? []
  const account: Field = { key: 'account_id', label: t('Account', 'บัญชี'), type: 'select', options: accs.map((a) => ({ value: a.id, label: a.name })) }
  const add = (k: 'revenue' | 'expense') => open({
    title: k === 'revenue' ? t('Record revenue', 'บันทึกรายได้') : t('Record an expense', 'บันทึกรายจ่าย'), submit: t('Save', 'บันทึก'), done: t('Saved', 'บันทึกแล้ว'), initial: { day: today(), engine: 'general' },
    fields: [{ key: 'amount', label: t('Amount', 'จำนวนเงิน'), type: 'money', required: true, half: true }, { key: 'day', label: t('Date', 'วันที่'), type: 'date', required: true, half: true },
      { key: 'engine', label: t('Business', 'ธุรกิจ'), type: 'select', required: true, options: engines, half: true },
      { key: 'category', label: t('Type', 'ประเภท'), type: 'select', required: true, half: true, options: (k === 'revenue' ? ['sales', 'project', 'commission', 'ads', 'other'] : ['tools', 'ads', 'cogs', 'shipping', 'fees', 'other']).map((value) => ({ value, label: label(value) })) },
      account, { key: 'description', label: t('Description', 'รายละเอียด') }],
    send: (v) => api.post('/transactions', { ...v, kind: k }),
  })
  const logTime = () => open({
    title: t('Log time worked', 'บันทึกเวลาทำงาน'), submit: t('Save', 'บันทึก'), done: t('Saved', 'บันทึกแล้ว'), initial: { day: today() }, intro: t('Time turns profit into profit per hour, which decides where your next hour should go.', 'เวลาช่วยบอกกำไรต่อชั่วโมง เพื่อตัดสินว่าชั่วโมงต่อไปควรทำอะไร'),
    fields: [{ key: 'minutes', label: t('Minutes', 'นาที'), type: 'number', min: 1, max: 1440, step: 1, required: true, half: true }, { key: 'day', label: t('Date', 'วันที่'), type: 'date', required: true, half: true }, { key: 'engine', label: t('Business', 'ธุรกิจ'), type: 'select', required: true, options: engines }, account, { key: 'note', label: t('Note', 'โน้ต') }],
    send: (v) => api.post('/time', v),
  })
  const voidTx = (r: Tx) => open({
    title: t('Cancel this record?', 'ยกเลิกรายการนี้?'), submit: t('Cancel the record', 'ยกเลิกรายการ'), danger: true, done: t('Record cancelled', 'ยกเลิกรายการแล้ว'), intro: `${label(r.kind)} ${baht(r.amount, { exact: true })} · ${r.description || label(r.category)}. ${t('It stays in the list, crossed out, and no longer counts.', 'รายการจะยังอยู่แบบขีดฆ่า และไม่นับในยอดรวม')}`,
    fields: [{ key: 'reason', label: t('Reason', 'เหตุผล'), required: true }], send: (v) => api.post(`/transactions/${r.id}/void`, v),
  })
  return (
    <Page title={t('Profit & expenses', 'กำไรและรายจ่าย')} lead={t('The ledger behind every other number. Orders, commissions and projects post here on their own.', 'บัญชีรายรับรายจ่ายที่เป็นฐานของทุกตัวเลข คำสั่งซื้อ คอมมิชชัน และโปรเจกต์จะบันทึกที่นี่เอง')}
      actions={<><Button icon={Upload} onClick={() => setImp(true)}>{t('Import', 'นำเข้า')}</Button><Button icon={Clock} onClick={logTime}>{t('Log time', 'บันทึกเวลา')}</Button><Button icon={Plus} onClick={() => add('expense')}>{t('Expense', 'รายจ่าย')}</Button><Button tone="primary" icon={Plus} onClick={() => add('revenue')}>{t('Revenue', 'รายได้')}</Button></>}>
      <Load q={f} height={320}>{(d) => (<>
        <Stats>
          <Stat label={t('Profit, 30 days', 'กำไร 30 วัน')} value={baht(d.current.profit)} delta={change(d.current.profit, d.previous.profit)} />
          <Stat label={t('Expenses, 30 days', 'รายจ่าย 30 วัน')} value={baht(d.current.expense)} delta={change(d.current.expense, d.previous.expense)} goodWhen="down" />
          <Stat label={t('Margin', 'อัตรากำไร')} value={pct(d.current.margin_pct)} hint={t(`was ${pct(d.previous.margin_pct)}`, `เดิม ${pct(d.previous.margin_pct)}`)} />
          <Stat label={t('Hours worked', 'ชั่วโมงทำงาน')} value={hours(d.current.minutes, lang)} hint={d.current.time_cost > 0 ? t(`${baht(d.current.profit_after_time)} after your time`, `เหลือ ${baht(d.current.profit_after_time)} หลังหักค่าแรงคุณ`) : undefined} />
        </Stats>
        <div className="mb-4 grid gap-4 lg:grid-cols-[2fr_1fr]">
          <Panel title={t('Profit by month', 'กำไรรายเดือน')}><MonthlyProfit rows={d.monthly} /></Panel>
          <Panel title={t('Expenses by type, 30 days', 'รายจ่ายตามประเภท 30 วัน')}><RankBars rows={rank(d.by_category, 'expense')} /></Panel>
        </div></>)}</Load>
      <Panel title={t('Records', 'รายการ')} flush className="mb-4" actions={<Segmented label={t('Filter', 'ตัวกรอง')} value={kind} onChange={setKind} items={[{ key: '', label: t('All', 'ทั้งหมด') }, { key: 'revenue', label: label('revenue') }, { key: 'expense', label: label('expense') }]} />}>
        <Load q={tx}>{(rows) => <Table label={t('Ledger', 'บัญชี')} rows={rows} search={(r) => `${r.description} ${label(r.category)} ${label(r.engine)}`} cols={[
          { head: t('Date', 'วันที่'), sort: (r) => r.day, cell: (r) => <span className="whitespace-nowrap">{day(r.day, lang, { day: 'numeric', month: 'short', year: '2-digit' })}</span> },
          { head: t('Description', 'รายละเอียด'), wrap: true, cell: (r) => <span className={r.voided ? 'text-faint line-through' : ''}>{r.description || label(r.category)}</span> },
          { head: t('Business', 'ธุรกิจ'), cell: (r) => <span className="text-dim">{label(r.engine)}</span> }, { head: t('Type', 'ประเภท'), cell: (r) => <span className="text-dim">{label(r.category)}</span> },
          { head: t('Amount', 'จำนวนเงิน'), right: true, sort: (r) => (r.kind === 'revenue' ? r.amount : -r.amount), cell: (r) => <span className={r.voided ? 'text-faint line-through' : r.kind === 'revenue' ? 'text-good' : ''}>{baht(r.kind === 'revenue' ? r.amount : -r.amount, { exact: true, sign: true })}</span> },
          { head: '', right: true, cell: (r) => !r.voided && ['manual', 'import'].includes(r.source) && <Button small tone="quiet" onClick={() => voidTx(r)}>{t('Cancel', 'ยกเลิก')}</Button> },
        ]} />}</Load>
      </Panel>
      {!!time.data?.length && <Panel title={t('Time log', 'บันทึกเวลา')} flush><Table label={t('Time log', 'บันทึกเวลา')} page={10} rows={time.data} cols={[
        { head: t('Date', 'วันที่'), cell: (r) => day(r.day, lang) }, { head: t('Business', 'ธุรกิจ'), cell: (r) => label(r.engine) }, { head: t('Account', 'บัญชี'), cell: (r) => accs.find((a) => a.id === r.account_id)?.name ?? '–' }, { head: t('Note', 'โน้ต'), cell: (r) => r.note || '–' }, { head: t('Time', 'เวลา'), right: true, cell: (r) => hours(r.minutes, lang) }]} /></Panel>}
      {form}<ImportDialog open={imp} onClose={() => setImp(false)} kind="transactions" />
    </Page>
  )
}
