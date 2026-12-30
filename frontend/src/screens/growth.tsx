import { ExternalLink, Plus, Upload } from 'lucide-react'
import { useMemo, useState } from 'react'
import { api } from '../lib/api.ts'
import { day, num, pct, today } from '../lib/format.ts'
import { useGet } from '../lib/hooks.ts'
import { useLang } from '../lib/i18n.tsx'
import type { Growth } from '../lib/types.ts'
import { axis, Chart, INK, legend, SERIES, tip, tooltip } from '../ui/chart.tsx'
import { useFormDialog } from '../ui/form.tsx'
import { ImportDialog } from '../ui/import.tsx'
import { Button, Empty, Load, Page, Panel, Segmented, Stat, Stats, Table } from '../ui/kit.tsx'
import { PLATFORM } from './accounts.tsx'

const compact = (n: number) => (Math.abs(n) >= 1000 ? `${+(n / 1000).toFixed(1)}k` : String(Math.round(n)))
type Acc = Growth['accounts'][number]

function FollowerChart({ accounts }: { accounts: Acc[] }) {
  const { t, lang } = useLang()
  // Change since the first reading, so small and large accounts share one axis. At most six lines; the table has the rest.
  const lines = useMemo(() => accounts.map((a, order) => ({ a, color: SERIES[order], pts: a.series.filter((p) => p.followers != null) })).filter((x) => x.pts.length > 1)
    .map((x) => ({ ...x, base: x.pts[0].followers! })).slice(0, 6), [accounts])
  const days = useMemo(() => [...new Set(lines.flatMap((l) => l.pts.map((p) => p.day)))].sort(), [lines])
  const option = useMemo(() => ({
    grid: { left: 0, right: 26, top: 58, bottom: 0, containLabel: true }, legend: { ...legend, type: 'plain' },
    tooltip: { ...tooltip, trigger: 'axis', axisPointer: { type: 'line', lineStyle: { color: INK.strong } }, formatter: (p: any) => tip(day(days[p[0].dataIndex], lang), p.filter((x: any) => x.value != null).map((x: any) => [x.color, x.seriesName, `${x.value > 0 ? '+' : ''}${num(x.value)}`])) },
    xAxis: { type: 'category', data: days.map((d) => day(d, lang)), boundaryGap: false, ...axis, splitLine: { show: false } }, yAxis: { type: 'value', ...axis, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: (v: number) => (v > 0 ? '+' : '') + compact(v) } },
    series: lines.map((l) => { const m = new Map(l.pts.map((p) => [p.day, p.followers! - l.base])); return { name: l.a.name, type: 'line', color: l.color, showSymbol: false, symbolSize: 8, lineStyle: { width: 2 }, connectNulls: true, data: days.map((d) => m.get(d) ?? null) } }),
  }), [lines, days, lang])
  if (!lines.length) return <p className="py-6 text-dim">{t('Needs two follower readings for an account.', 'ต้องมีสถิติผู้ติดตามอย่างน้อยสองครั้งต่อบัญชี')}</p>
  return <Chart option={option} height={290} label={t('Followers gained by account', 'ผู้ติดตามที่เพิ่มขึ้นแต่ละบัญชี')} table={{ head: [t('Account', 'บัญชี'), t('Start', 'เริ่ม'), t('Now', 'ตอนนี้'), t('Gained', 'เพิ่ม')], rows: lines.map((l) => { const n = l.pts.at(-1)!.followers!; return [l.a.name, num(l.base), num(n), num(n - l.base)] }) }} />
}

function Heat({ slots }: { slots: Growth['slots'] }) {
  const { t, lang } = useLang()
  const names = lang === 'th' ? ['จ', 'อ', 'พ', 'พฤ', 'ศ', 'ส', 'อา'] : ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  const hrs = useMemo(() => [...new Set(slots.map((s) => s.hour))].sort((a, b) => a - b), [slots])
  const option = useMemo(() => {
    const hi = Math.max(...slots.map((s) => s.avg_views), 1)
    return {
      grid: { left: 0, right: 8, top: 6, bottom: 0, containLabel: true }, visualMap: { show: false, min: 0, max: hi, inRange: { color: ['#17303b', '#1d5a86', '#338ced', '#a9d0fb'] } },
      tooltip: { ...tooltip, formatter: (p: any) => { const s = slots[p.dataIndex]; return tip(`${names[s.weekday]} ${String(s.hour).padStart(2, '0')}:00`, [[p.color, t('average views', 'ยอดวิวเฉลี่ย'), num(s.avg_views)], [null, t('posts', 'โพสต์'), String(s.posts)]]) } },
      xAxis: { type: 'category', data: hrs.map((h) => `${String(h).padStart(2, '0')}:00`), ...axis, splitLine: { show: false } }, yAxis: { type: 'category', data: names, inverse: true, ...axis, axisLine: { show: false }, splitLine: { show: false } },
      series: [{ type: 'heatmap', data: slots.map((s) => [hrs.indexOf(s.hour), s.weekday, s.avg_views]), itemStyle: { borderColor: INK.panel, borderWidth: 2, borderRadius: 4 } }],
    }
  }, [slots, lang])
  if (!slots.length) return <p className="py-6 text-dim">{t('Appears once posts have statistics from day 3 onward.', 'จะแสดงเมื่อโพสต์มีสถิติตั้งแต่วันที่ 3 เป็นต้นไป')}</p>
  return <Chart option={option} height={290} label={t('Average views by posting time', 'ยอดวิวเฉลี่ยตามเวลาโพสต์')} table={{ head: [t('Time', 'เวลา'), t('Posts', 'โพสต์'), t('Average views', 'ยอดวิวเฉลี่ย')], rows: [...slots].sort((a, b) => b.avg_views - a.avg_views).map((s) => [`${names[s.weekday]} ${s.hour}:00`, s.posts, num(s.avg_views)]) }} />
}

export default function GrowthScreen() {
  const { t, lang } = useLang(), [days, setDays] = useState(90), [acc, setAcc] = useState(0), q = useGet<Growth>(`/growth?days=${days}`), [imp, setImp] = useState(false), [form, open] = useFormDialog()
  const add = (p: Growth['posts'][number]) => open({
    title: t('Add post statistics', 'กรอกสถิติโพสต์'), intro: p.title, submit: t('Save', 'บันทึก'), done: t('Statistics saved', 'บันทึกสถิติแล้ว'), initial: { day: today() },
    fields: [{ key: 'views', label: t('Total views', 'ยอดวิวรวม'), type: 'number', min: 0, required: true, half: true }, { key: 'day', label: t('As of', 'ณ วันที่'), type: 'date', required: true, half: true },
      ...([['likes', t('Likes', 'ไลก์')], ['comments', t('Comments', 'คอมเมนต์')], ['shares', t('Shares', 'แชร์')], ['clicks', t('Link clicks', 'คลิกลิงก์')], ['ctr_pct', t('Click rate %', 'อัตราคลิก %')], ['avg_view_pct', t('Average watched %', 'ดูเฉลี่ย %')]] as const).map(([key, label]) => ({ key, label, type: 'number' as const, min: 0, half: true }))],
    send: (v) => api.post(`/publications/${p.id}/metrics`, v),
  })
  return (
    <Page title={t('Social growth', 'การเติบโตโซเชียล')} lead={t('What gains followers and views, and when to post it.', 'อะไรที่เพิ่มผู้ติดตามและยอดวิว และควรโพสต์เวลาไหน')} actions={<><Segmented label={t('Period', 'ช่วงเวลา')} value={days} onChange={setDays} items={[30, 90, 180].map((d) => ({ key: d, label: t(`${d} days`, `${d} วัน`) }))} /><Button icon={Upload} onClick={() => setImp(true)}>{t('Import statistics', 'นำเข้าสถิติ')}</Button></>}>
      <Load q={q} height={480}>{(g) => {
        if (!g.accounts.length) return <Panel flush><Empty title={t('No accounts yet', 'ยังไม่มีบัญชี')}>{t('Add your accounts first. Growth appears here once they have statistics.', 'เพิ่มบัญชีก่อน แล้วการเติบโตจะแสดงที่นี่เมื่อมีสถิติ')}</Empty></Panel>
        const posts = g.posts.filter((p) => !acc || p.account_id === acc), seen = posts.filter((p) => p.views != null), views = seen.map((p) => p.views!).sort((a, b) => a - b)
        const eng = seen.reduce((n, p) => n + (p.likes ?? 0) + (p.comments ?? 0) + (p.shares ?? 0), 0), total = views.reduce((a, b) => a + b, 0)
        const gained = g.accounts.filter((a) => !acc || a.id === acc).reduce((n, a) => { const f = a.series.filter((p) => p.followers != null); return n + (f.length > 1 ? f.at(-1)!.followers! - f[0].followers! : 0) }, 0)
        return (<>
          <div className="mb-4 max-w-xs"><select aria-label={t('Account', 'บัญชี')} className="field" value={acc} onChange={(e) => setAcc(Number(e.target.value))}><option value={0}>{t('All accounts', 'ทุกบัญชี')}</option>{g.accounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({PLATFORM[a.platform]})</option>)}</select></div>
          <Stats>
            <Stat label={t('Followers gained', 'ผู้ติดตามที่เพิ่ม')} value={(gained > 0 ? '+' : '') + num(gained)} /><Stat label={t('Views on posts', 'ยอดวิวจากโพสต์')} value={num(total)} hint={t(`${seen.length} of ${posts.length} posts measured`, `มีสถิติ ${seen.length} จาก ${posts.length} โพสต์`)} />
            <Stat label={t('Typical post', 'โพสต์ทั่วไป')} value={views.length ? num(views[views.length >> 1]) : '–'} hint={t('median views', 'ค่ากลางของยอดวิว')} /><Stat label={t('Engagement', 'การมีส่วนร่วม')} value={total ? pct((eng / total) * 100) : '–'} hint={t('likes, comments, shares per view', 'ไลก์ คอมเมนต์ แชร์ ต่อวิว')} />
          </Stats>
          <div className="mb-4 grid gap-4 xl:grid-cols-[1.5fr_1fr]">
            <Panel title={t('Followers gained', 'ผู้ติดตามที่เพิ่มขึ้น')} note={t('Since the first reading in this period', 'นับจากสถิติแรกในช่วงนี้')}><FollowerChart accounts={g.accounts.filter((a) => !acc || a.id === acc)} /></Panel>
            <Panel title={t('Best posting times', 'เวลาโพสต์ที่ดี')} note={t('Average views one week after posting, all accounts', 'ยอดวิวเฉลี่ยหลังโพสต์หนึ่งสัปดาห์ ทุกบัญชี')}><Heat slots={g.slots} /></Panel>
          </div>
          <Panel title={t('Posts', 'โพสต์')} flush><Table label={t('Posts', 'โพสต์')} rows={posts} page={15} search={(p) => `${p.title} ${p.topic} ${p.account}`} empty={<Empty title={t('Nothing published in this period', 'ไม่มีโพสต์ในช่วงนี้')} />} cols={[
            { head: t('Post', 'โพสต์'), wrap: true, cell: (p) => <><span className="block">{p.title}{p.url && <a href={p.url} target="_blank" rel="noopener noreferrer" className="ml-1.5 inline-block align-middle text-faint hover:text-ink" aria-label={t('Open post', 'เปิดโพสต์')}><ExternalLink size={13} /></a>}</span><span className="text-[13px] text-dim">{p.account} · {PLATFORM[p.platform]}</span></> },
            { head: t('Topic', 'หัวข้อ'), sort: (p) => p.topic, cell: (p) => <span className="text-dim">{p.topic}</span> }, { head: t('Published', 'เผยแพร่'), sort: (p) => p.published_at, cell: (p) => day(p.published_at, lang) },
            { head: t('Views', 'ยอดวิว'), right: true, sort: (p) => p.views, cell: (p) => num(p.views) }, { head: t('Likes', 'ไลก์'), right: true, sort: (p) => p.likes, cell: (p) => num(p.likes) }, { head: t('Click rate', 'อัตราคลิก'), right: true, sort: (p) => p.ctr_pct, cell: (p) => pct(p.ctr_pct) }, { head: t('Watched', 'ดูเฉลี่ย'), right: true, sort: (p) => p.avg_view_pct, cell: (p) => pct(p.avg_view_pct) },
            { head: '', right: true, cell: (p) => <Button small tone="quiet" icon={Plus} onClick={() => add(p)}>{t('Statistics', 'สถิติ')}</Button> }]} /></Panel>
        </>)
      }}</Load>
      {form}<ImportDialog open={imp} onClose={() => setImp(false)} kind="content_metrics" />
    </Page>
  )
}
