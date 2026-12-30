import { BarChart, CustomChart, HeatmapChart, LineChart, ScatterChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useT } from '../lib/i18n.tsx'
import { Button, cx } from './kit.tsx'

echarts.use([BarChart, LineChart, HeatmapChart, ScatterChart, CustomChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, VisualMapComponent, AriaComponent, CanvasRenderer])

/** Validated for colour-blind separation and contrast on the panel surface. Assign in this order; never cycle. */
export const SERIES = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263']
export const INK = { text: '#e9efec', dim: '#a3b1ae', line: '#223036', strong: '#34464d', panel: '#121a1d', raised: '#19242a', accent: '#8fd3b6' }
const FONT = "'Anuphan Variable', system-ui, sans-serif"

export const axis = { axisLine: { lineStyle: { color: INK.strong } }, axisTick: { show: false }, axisLabel: { color: INK.dim, fontFamily: FONT, fontSize: 12, hideOverlap: true }, splitLine: { lineStyle: { color: INK.line } } }
export const tooltip = { backgroundColor: INK.raised, borderColor: INK.strong, textStyle: { color: INK.text, fontFamily: FONT, fontSize: 13 }, extraCssText: 'box-shadow:0 8px 24px #0008;border-radius:6px;' }
export const legend = { top: 0, left: 0, icon: 'roundRect', itemWidth: 12, itemHeight: 4, textStyle: { color: INK.dim, fontFamily: FONT, fontSize: 13 } }
export const esc = (s: unknown) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)
/** Tooltip body with values first. `rows` colours are series marks; text keeps the text colour. */
export const tip = (title: string, rows: [string | null, string, string][]) =>
  `<div style="margin-bottom:4px;color:${INK.dim}">${esc(title)}</div>${rows.map(([c, k, v]) => `<div style="display:flex;gap:8px;align-items:center">${c ? `<i style="width:10px;height:3px;background:${c}"></i>` : ''}<b style="font-variant-numeric:tabular-nums">${esc(v)}</b><span style="color:${INK.dim}">${esc(k)}</span></div>`).join('')}`

/** A chart with an equivalent table one click away. */
export function Chart({ option, height = 260, label, table }: { option: echarts.EChartsCoreOption; height?: number; label: string; table: { head: string[]; rows: ReactNode[][] } }) {
  const t = useT(), el = useRef<HTMLDivElement>(null), inst = useRef<echarts.ECharts | null>(null), [asTable, setTable] = useState(false)
  useEffect(() => {
    if (asTable || !el.current) return
    const c = echarts.init(el.current)
    inst.current = c
    const ro = new ResizeObserver(() => c.resize())
    ro.observe(el.current)
    return () => { ro.disconnect(); c.dispose(); inst.current = null }
  }, [asTable])
  useEffect(() => {
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const apply = () => inst.current?.setOption({ animation: !still, animationDuration: 350, animationDurationUpdate: 250, textStyle: { fontFamily: FONT }, ...option }, { notMerge: true })
    apply()
    void document.fonts?.ready.then(apply) // canvas text is measured again once the font has loaded
  }, [option, asTable])
  return (
    <div className="relative">
      {asTable ? (
        <div className="overflow-auto" style={{ maxHeight: height }}>
          <table className="w-full text-left" aria-label={label}>
            <thead className="sticky top-0 bg-panel text-[13px] text-dim"><tr>{table.head.map((h, i) => <th key={h} className={cx('py-1.5 pr-3 font-medium', i > 0 && 'text-right')}>{h}</th>)}</tr></thead>
            <tbody>{table.rows.map((r, i) => <tr key={i} className="border-t border-line">{r.map((c, j) => <td key={j} className={cx('num py-1.5 pr-3', j > 0 && 'text-right')}>{c}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : <div ref={el} role="img" aria-label={label} style={{ height }} />}
      <div className="mt-1 flex justify-end"><Button small tone="quiet" onClick={() => setTable(!asTable)}>{asTable ? t('Show chart', 'ดูกราฟ') : t('Show table', 'ดูตาราง')}</Button></div>
    </div>
  )
}
