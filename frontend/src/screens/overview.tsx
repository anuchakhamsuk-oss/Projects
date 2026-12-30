import { ArrowRight, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { setDemo, api } from '../lib/api.ts'
import { baht, change, hours, num, pct } from '../lib/format.ts'
import { useAct, useGet } from '../lib/hooks.ts'
import { useLabel, useLang } from '../lib/i18n.tsx'
import type { Overview } from '../lib/types.ts'
import { ImportDialog } from '../ui/import.tsx'
import { Button, Empty, Load, Page, Panel, Stat, Stats } from '../ui/kit.tsx'
import { DailyChart, GoalLadder, RankBars, useRanked } from '../ui/money.tsx'

export default function OverviewScreen() {
  const { t, lang } = useLang(), label = useLabel(), rank = useRanked(), q = useGet<Overview>('/overview'), { act, busy } = useAct(), [imp, setImp] = useState(false)
  const demo = async () => { if (await act(() => api.post('/demo/seed'))) { setDemo(true); location.assign('/') } }
  return (
    <Page title={t('Overview', 'ภาพรวม')} lead={t('Money recorded so far and the work most likely to earn more.', 'เงินที่บันทึกไว้ และงานที่น่าจะสร้างรายได้เพิ่มมากที่สุด')}>
      <Load q={q} height={480}>{({ finance: f, actions, pipeline, accounts, published, has_data }) => (
        <>
          <div className="mb-4 grid items-start gap-4 lg:grid-cols-[1.5fr_1fr]">
            <div className="min-w-0 space-y-4">
            <Panel>
              <GoalLadder target={f.target} />
              {!has_data && <div className="mt-6 border-t border-line pt-4">
                <p className="font-medium">{t('No money is recorded yet', 'ยังไม่มีการบันทึกรายรับรายจ่าย')}</p>
                <p className="mt-1 max-w-[62ch] text-dim">{t('Import your existing accounts and sales, or look around with example data first. The two never mix.', 'นำเข้าบัญชีและยอดขายที่มีอยู่ หรือลองดูด้วยข้อมูลตัวอย่างก่อน ข้อมูลสองชุดนี้แยกกันเสมอ')}</p>
                <div className="mt-3 flex flex-wrap gap-2"><Button tone="primary" icon={Upload} onClick={() => setImp(true)}>{t('Import from CSV', 'นำเข้าจาก CSV')}</Button><Button busy={busy} onClick={demo}>{t('Try with example data', 'ลองด้วยข้อมูลตัวอย่าง')}</Button></div>
              </div>}
            </Panel>
              <Panel title={t('Last 30 days', '30 วันล่าสุด')}><DailyChart rows={f.daily} height={250} /></Panel>
          {pipeline.stages.some((x) => x.count) && <Panel title={t('Sales pipeline', 'ดีลในมือ')} actions={<Link className="text-dim underline hover:text-ink" to="/crm">{t('Open CRM', 'เปิดงานขาย')}</Link>}>
            <ol className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:grid-cols-6">{pipeline.stages.map((x) => <li key={x.stage}><p className="text-dim">{label(x.stage)}</p><p className="num text-lg font-semibold">{x.count}</p><p className="num text-[13px] text-dim">{baht(x.value)}</p></li>)}</ol>
          </Panel>}
            </div>
            <div className="min-w-0 space-y-4">
            <Panel title={t('Do next', 'ควรทำต่อไป')} note={t('Ranked by value, urgency and minutes needed', 'เรียงตามมูลค่า ความเร่งด่วน และเวลาที่ใช้')} flush>
              {!actions.length ? <Empty title={t('You are up to date', 'ไม่มีงานค้าง')}>{t('New work appears here when a deal, order, post or approval needs you.', 'งานใหม่จะขึ้นที่นี่เมื่อมีลูกค้า คำสั่งซื้อ โพสต์ หรือคำขออนุมัติที่ต้องจัดการ')}</Empty>
                : <ol className="max-h-[320px] overflow-y-auto border-t border-line">{actions.map((a, i) => (
                  <li key={a.code + i} className="border-b border-line last:border-0"><Link to={a.link} className="group flex items-center gap-3 px-4 py-2.5 hover:bg-hover">
                    <span className="min-w-0 flex-1"><span className="block">{a[lang]}</span><span className="num text-[13px] text-dim">{hours(a.minutes, lang)}{a.value > 0 && ` · ${t(`worth about ${baht(a.value)}`, `มูลค่าราว ${baht(a.value)}`)}`}</span></span>
                    <ArrowRight size={15} className="shrink-0 text-faint transition-transform group-hover:translate-x-0.5 group-hover:text-ink" />
                  </Link></li>))}</ol>}
            </Panel>
              <Panel title={t('Profit by business', 'กำไรแยกตามธุรกิจ')}><RankBars rows={rank(f.by_engine, 'profit')} /></Panel>
            </div>
          </div>
          <Stats>
            <Stat label={t('Revenue, 30 days', 'รายได้ 30 วัน')} value={baht(f.current.revenue)} delta={change(f.current.revenue, f.previous.revenue)} hint={t('vs previous 30', 'เทียบ 30 วันก่อน')} />
            <Stat label={t('Profit, 30 days', 'กำไร 30 วัน')} value={baht(f.current.profit)} delta={change(f.current.profit, f.previous.profit)} hint={f.current.margin_pct != null && t(`${pct(f.current.margin_pct)} margin`, `อัตรากำไร ${pct(f.current.margin_pct)}`)} />
            <Stat label={t('Profit per hour worked', 'กำไรต่อชั่วโมงทำงาน')} value={baht(f.current.profit_per_hour)} hint={f.current.minutes ? t(`${hours(f.current.minutes, lang)} logged`, `บันทึก ${hours(f.current.minutes, lang)}`) : t('No time logged', 'ยังไม่บันทึกเวลา')} />
            <Stat label={t('Expected from open deals', 'คาดการณ์จากดีลที่เปิดอยู่')} value={baht(pipeline.open_weighted)} hint={t('weighted by stage', 'ถ่วงน้ำหนักตามสถานะ')} />
            <Stat label={t('Posts, 30 days', 'โพสต์ 30 วัน')} value={num(published)} hint={t(`${accounts} active accounts`, `${accounts} บัญชีที่ใช้งาน`)} />
          </Stats>
        </>
      )}</Load>
      <ImportDialog open={imp} onClose={() => setImp(false)} />
    </Page>
  )
}
