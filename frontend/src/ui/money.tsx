import { useMemo } from 'react'
import { baht, bahtShort, day, month } from '../lib/format.ts'
import { useLabel, useLang } from '../lib/i18n.tsx'
import type { Finance, Money } from '../lib/types.ts'
import { axis, Chart, esc, INK, legend, SERIES, tip, tooltip } from './chart.tsx'
import { cx } from './kit.tsx'

/** The four monthly goals on one track. The scale is logarithmic so the first goal stays visible beside the last. */
export function GoalLadder({ target }: { target: Finance['target'] }) {
  const { t } = useLang()
  const top = target.targets.at(-1)!, floor = target.targets[0] / 10
  const pos = (v: number) => (v <= floor ? 0 : Math.min(100, (Math.log(v / floor) / Math.log(top / floor)) * 100))
  const pace = target.pace_month_end
  return (
    <div>
      <div className="flex flex-wrap items-baseline gap-x-3">
        <span className="num text-[40px] leading-none font-semibold tracking-tight">{baht(target.revenue)}</span>
        <span className="text-dim">{t(`this month, ${target.pct.toFixed(0)}% of the ${baht(target.target)} goal`, `เดือนนี้ คิดเป็น ${target.pct.toFixed(0)}% ของเป้า ${baht(target.target)}`)}</span>
      </div>
      <div className="relative mt-9 mb-8 h-2.5 rounded-full bg-hover" role="meter" aria-valuemin={0} aria-valuemax={top / 100} aria-valuenow={target.revenue / 100} aria-label={t('Revenue against the monthly goals', 'รายได้เทียบกับเป้ารายเดือน')}>
        <div className="absolute inset-y-0 left-0 rounded-full bg-accent transition-[width] duration-700" style={{ width: `${pos(target.revenue)}%` }} />
        {pace != null && pace > target.revenue && <div className="absolute inset-y-0 border-y border-r border-dashed border-accent/70" style={{ left: `${pos(target.revenue)}%`, width: `${pos(pace) - pos(target.revenue)}%` }} />}
        {target.targets.map((g) => {
          const done = target.revenue >= g, end = g === top
          return (
            <div key={g} className="absolute inset-y-0" style={{ left: `${pos(g)}%` }}>
              <span className={cx('absolute -top-1.5 -bottom-1.5 w-0.5 -translate-x-1/2', done ? 'bg-ink' : 'bg-line-strong')} />
              <span className={cx('num absolute top-5 text-[12px] whitespace-nowrap sm:text-[14px]', end ? 'right-0' : '-translate-x-1/2', g === target.target ? 'font-semibold text-ink' : 'text-dim')}>{bahtShort(g)}</span>
            </div>
          )
        })}
      </div>
      <p className="text-dim">
        {target.needed_per_day > 0 && target.days_left === 0 ? t(`${baht(target.target - target.revenue)} more today would reach the goal.`, `ต้องได้อีก ${baht(target.target - target.revenue)} ภายในวันนี้จึงจะถึงเป้า`) : target.needed_per_day > 0 ? t(`${baht(target.needed_per_day)} a day would reach the goal in the ${target.days_left} days left.`, `ต้องได้วันละ ${baht(target.needed_per_day)} ใน ${target.days_left} วันที่เหลือจึงจะถึงเป้า`) : t('The goal for this month is reached.', 'ถึงเป้าเดือนนี้แล้ว')}
        {pace != null && target.days_left > 0 && ` ${t(`At the current pace the month ends near ${baht(pace)}.`, `ตามจังหวะปัจจุบัน สิ้นเดือนจะอยู่ราว ${baht(pace)}`)}`}
      </p>
    </div>
  )
}

export function DailyChart({ rows, height }: { rows: Finance['daily']; height?: number }) {
  const { t, lang } = useLang()
  const names = [t('Revenue', 'รายได้'), t('Expenses', 'รายจ่าย')]
  const option = useMemo(() => ({
    grid: { left: 0, right: 8, top: 34, bottom: 0, containLabel: true }, legend: { ...legend, data: names }, color: [SERIES[0], SERIES[1]],
    tooltip: { ...tooltip, trigger: 'axis', axisPointer: { type: 'line', lineStyle: { color: INK.strong } }, formatter: (p: any) => { const r = rows[p[0].dataIndex]; return tip(day(r.day, lang, { weekday: 'short', day: 'numeric', month: 'short' }), [[SERIES[0], names[0], baht(r.revenue)], [SERIES[1], names[1], baht(r.expense)], [null, t('Profit', 'กำไร'), baht(r.profit)]]) } },
    xAxis: { type: 'category', data: rows.map((r) => day(r.day, lang)), boundaryGap: false, ...axis, splitLine: { show: false } },
    yAxis: { type: 'value', ...axis, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: (v: number) => bahtShort(v) } },
    series: [{ name: names[0], type: 'line', data: rows.map((r) => r.revenue), showSymbol: false, symbolSize: 8, lineStyle: { width: 2 }, areaStyle: { opacity: 0.1 } }, { name: names[1], type: 'line', data: rows.map((r) => r.expense), showSymbol: false, symbolSize: 8, lineStyle: { width: 2 } }],
  }), [rows, lang])
  if (!rows.some((r) => r.revenue || r.expense)) return <p className="py-4 text-dim">{t('Income and spending will show here once you record or import them.', 'กราฟจะขึ้นเมื่อบันทึกหรือนำเข้ารายรับรายจ่ายแล้ว')}</p>
  return <Chart option={option} height={height} label={t('Revenue and expenses by day', 'รายได้และรายจ่ายรายวัน')} table={{ head: [t('Day', 'วัน'), ...names, t('Profit', 'กำไร')], rows: rows.toReversed().map((r) => [day(r.day, lang), baht(r.revenue), baht(r.expense), baht(r.profit)]) }} />
}

export function MonthlyProfit({ rows }: { rows: Finance['monthly'] }) {
  const { t, lang } = useLang(), name = t('Profit', 'กำไร')
  const option = useMemo(() => ({
    grid: { left: 0, right: 8, top: 10, bottom: 0, containLabel: true },
    tooltip: { ...tooltip, trigger: 'axis', axisPointer: { type: 'shadow', shadowStyle: { color: '#ffffff08' } }, formatter: (p: any) => { const r = rows[p[0].dataIndex]; return tip(day(`${r.month}-01`, lang, { month: 'long', year: 'numeric' }), [[SERIES[0], name, baht(r.profit)], [null, t('Revenue', 'รายได้'), baht(r.revenue)], [null, t('Expenses', 'รายจ่าย'), baht(r.expense)]]) } },
    xAxis: { type: 'category', data: rows.map((r) => month(r.month, lang)), ...axis, splitLine: { show: false } },
    yAxis: { type: 'value', ...axis, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: (v: number) => bahtShort(v) } },
    series: [{ type: 'bar', barMaxWidth: 26, data: rows.map((r) => ({ value: r.profit, itemStyle: { color: SERIES[0], borderRadius: r.profit >= 0 ? [4, 4, 0, 0] : [0, 0, 4, 4] } })) }],
  }), [rows, lang])
  return <Chart option={option} height={230} label={t('Profit by month', 'กำไรรายเดือน')} table={{ head: [t('Month', 'เดือน'), t('Revenue', 'รายได้'), t('Expenses', 'รายจ่าย'), name], rows: rows.toReversed().map((r) => [day(`${r.month}-01`, lang, { month: 'short', year: '2-digit' }), baht(r.revenue), baht(r.expense), baht(r.profit)]) }} />
}

/** Ranked bars with the value written beside each one, so no axis or legend is needed. */
export function RankBars({ rows, format = baht, empty }: { rows: { key: string; label: string; value: number; note?: string }[]; format?: (n: number) => string; empty?: string }) {
  const { t } = useLang()
  const max = Math.max(...rows.map((r) => Math.abs(r.value)), 1)
  if (!rows.length) return <p className="py-4 text-dim">{empty ?? t('No records in this period', 'ไม่มีรายการในช่วงนี้')}</p>
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.key} title={esc(r.label)}>
          <div className="flex items-baseline justify-between gap-3"><span className="min-w-0 truncate">{r.label}{r.note && <span className="ml-1.5 text-[13px] text-dim">{r.note}</span>}</span><span className="num font-medium">{format(r.value)}</span></div>
          <div className="mt-1 h-1.5"><div className="h-full rounded-r-[3px]" style={{ width: `${(Math.abs(r.value) / max) * 100}%`, minWidth: 2, background: r.value < 0 ? SERIES[1] : SERIES[0] }} /></div>
        </li>
      ))}
    </ul>
  )
}
export function useRanked() {
  const label = useLabel()
  return (rows: (Money & { key: string })[], field: keyof Money) => rows.filter((r) => r[field] !== 0).sort((a, b) => b[field] - a[field]).map((r) => ({ key: r.key, label: label(r.key), value: r[field] }))
}
