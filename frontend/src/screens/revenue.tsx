import { Download } from 'lucide-react'
import { useState } from 'react'
import { fileUrl } from '../lib/api.ts'
import { baht, change, hours } from '../lib/format.ts'
import { useGet } from '../lib/hooks.ts'
import { useLang } from '../lib/i18n.tsx'
import type { Finance } from '../lib/types.ts'
import { Load, Page, Panel, Segmented, Stat, Stats, Table } from '../ui/kit.tsx'
import { DailyChart, RankBars, useRanked } from '../ui/money.tsx'

export default function Revenue() {
  const { t, lang } = useLang(), rank = useRanked(), [days, setDays] = useState(30), q = useGet<Finance>(`/finance?days=${days}`)
  return (
    <Page title={t('Revenue analytics', 'วิเคราะห์รายได้')} lead={t('Where the money comes from: by day, business, type and account.', 'รายได้มาจากไหน แยกตามวัน ธุรกิจ ประเภท และบัญชี')}
      actions={<><Segmented label={t('Period', 'ช่วงเวลา')} value={days} onChange={setDays} items={[7, 30, 90, 365].map((d) => ({ key: d, label: t(`${d} days`, `${d} วัน`) }))} />
        <a href={fileUrl('/export/transactions')} download className="inline-flex h-9 items-center gap-1.5 rounded-md border border-line-strong bg-raised px-3.5 font-medium hover:bg-hover"><Download size={15} />{t('Export CSV', 'ส่งออก CSV')}</a></>}>
      <Load q={q} height={480}>{(f) => (<>
        <Stats>
          <Stat label={t('Revenue', 'รายได้')} value={baht(f.current.revenue)} delta={change(f.current.revenue, f.previous.revenue)} hint={t(`was ${baht(f.previous.revenue)}`, `เดิม ${baht(f.previous.revenue)}`)} />
          <Stat label={t('Average per day', 'เฉลี่ยต่อวัน')} value={baht(Math.round(f.current.revenue / f.days))} />
          <Stat label={t('Best day', 'วันที่ดีที่สุด')} value={baht(Math.max(0, ...f.daily.map((d) => d.revenue)))} />
          <Stat label={t('Days with revenue', 'จำนวนวันที่มีรายได้')} value={`${f.daily.filter((d) => d.revenue > 0).length} / ${f.days}`} />
        </Stats>
        <Panel title={t('Revenue and expenses', 'รายได้และรายจ่าย')} className="mb-4"><DailyChart rows={f.daily} height={300} /></Panel>
        <div className="mb-4 grid gap-4 md:grid-cols-2">
          <Panel title={t('Revenue by business', 'รายได้แยกตามธุรกิจ')}><RankBars rows={rank(f.by_engine, 'revenue')} /></Panel>
          <Panel title={t('Revenue by type', 'รายได้แยกตามประเภท')}><RankBars rows={rank(f.by_category, 'revenue')} /></Panel>
        </div>
        <Panel title={t('By account', 'แยกตามบัญชี')} note={t('Only records linked to an account count toward it', 'นับเฉพาะรายการที่ผูกกับบัญชี')} flush>
          <Table label={t('Revenue by account', 'รายได้ตามบัญชี')} rows={f.by_account.map((r) => ({ ...r, id: r.key ?? 'none' }))} cols={[
            { head: t('Account', 'บัญชี'), cell: (r) => r.name ?? <span className="text-dim">{t('Not linked to an account', 'ไม่ได้ผูกกับบัญชี')}</span> },
            { head: t('Revenue', 'รายได้'), right: true, sort: (r) => r.revenue, cell: (r) => baht(r.revenue) }, { head: t('Expenses', 'รายจ่าย'), right: true, sort: (r) => r.expense, cell: (r) => baht(r.expense) },
            { head: t('Profit', 'กำไร'), right: true, sort: (r) => r.profit, cell: (r) => baht(r.profit) }, { head: t('Time', 'เวลา'), right: true, sort: (r) => r.minutes, cell: (r) => (r.minutes ? hours(r.minutes, lang) : '–') },
          ]} />
        </Panel>
      </>)}</Load>
    </Page>
  )
}
