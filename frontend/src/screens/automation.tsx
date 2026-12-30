import { Play } from 'lucide-react'
import { useState } from 'react'
import { api } from '../lib/api.ts'
import { ago } from '../lib/format.ts'
import { useAct, useGet } from '../lib/hooks.ts'
import { useLang } from '../lib/i18n.tsx'
import type { Approval, Bi, Schedule } from '../lib/types.ts'
import { ApprovalCard } from '../ui/approval.tsx'
import { useFormDialog } from '../ui/form.tsx'
import { Button, Empty, Load, Page, Panel, Segmented, Switch, Table } from '../ui/kit.tsx'

/** Plain words for the common shapes; the raw expression stays visible for anything else. */
export function cronText(cron: string, th: boolean): string {
  const [m, h, dom, mon, dow] = cron.split(' '), at = (x: string) => `${x.padStart(2, '0')}:${m.padStart(2, '0')}`
  const days = th ? ['วันจันทร์', 'วันอังคาร', 'วันพุธ', 'วันพฤหัสบดี', 'วันศุกร์', 'วันเสาร์', 'วันอาทิตย์'] : ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'] // the scheduler counts from Monday = 0
  if (dom !== '*' || mon !== '*') return cron
  if (/^\*\/\d+$/.test(m) && h === '*' && dow === '*') return th ? `ทุก ${m.slice(2)} นาที` : `Every ${m.slice(2)} minutes`
  if (/^\*\/\d+$/.test(h) && /^\d+$/.test(m) && dow === '*') return th ? `ทุก ${h.slice(2)} ชั่วโมง` : `Every ${h.slice(2)} hours`
  if (/^[\d,]+$/.test(h) && /^\d+$/.test(m)) {
    const times = h.split(',').map(at).join(', ')
    if (dow === '*') return th ? `ทุกวัน ${times}` : `Every day at ${times}`
    if (/^[0-6]$/.test(dow)) return `${days[+dow]} ${times}`
  }
  return cron
}

export default function Automation() {
  const { t, lang } = useLang(), [status, setStatus] = useState('pending'), ap = useGet<Approval[]>(`/approvals?status=${status}`), sch = useGet<Schedule[]>('/schedules'), kinds = useGet<{ kind: string; title: Bi }[]>('/jobs/kinds').data ?? [], { act, busy } = useAct(), [form, open] = useFormDialog()
  const run = (k: string) => act(() => api.post(`/jobs/run/${k}`), t('Started. Follow it under Live tasks.', 'เริ่มแล้ว ดูความคืบหน้าได้ที่งานที่กำลังทำ'))
  const edit = (s: Schedule) => open({ title: t('Change schedule', 'เปลี่ยนตารางเวลา'), submit: t('Save', 'บันทึก'), done: t('Schedule saved', 'บันทึกแล้ว'), initial: s, intro: lang === 'th' ? s.title_th : s.title_en, fields: [{ key: 'cron', label: t('Schedule', 'ตารางเวลา'), required: true, hint: t('Five parts: minute, hour, day, month, weekday (Monday is 0). “0 7 * * *” is every day at 07:00, Bangkok time.', 'ห้าส่วน: นาที ชั่วโมง วัน เดือน วันในสัปดาห์ (จันทร์คือ 0) “0 7 * * *” คือทุกวัน 07:00 ตามเวลาไทย') }], send: (v) => api.patch(`/schedules/${s.key}`, v) })
  return (<Page title={t('Automation', 'ระบบอัตโนมัติ')} lead={t('What runs by itself, and what waits for your decision.', 'สิ่งที่ทำงานเอง และสิ่งที่รอคุณตัดสินใจ')}>
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_1.4fr]">
      <Panel title={t('Approvals', 'คำขออนุมัติ')} note={t('Posting, spending and larger changes wait here.', 'การโพสต์ การใช้เงิน และการเปลี่ยนแปลงใหญ่จะรอที่นี่')} actions={<Segmented label={t('Show', 'แสดง')} value={status} onChange={setStatus} items={[{ key: 'pending', label: t('Waiting', 'รออยู่') }, { key: 'all', label: t('All', 'ทั้งหมด') }]} />}>
        <Load q={ap}>{(rows) => (rows.length ? <div className="max-h-[720px] space-y-3 overflow-y-auto">{rows.map((a) => <ApprovalCard key={a.id} a={a} />)}</div> : <p className="py-3 text-dim">{t('Nothing is waiting for you.', 'ไม่มีอะไรรอคุณอยู่')}</p>)}</Load></Panel>
      <div className="min-w-0 space-y-4"><Panel flush title={t('Schedules', 'ตารางเวลา')} note={t('Bangkok time. Tasks missed while the computer was off run once when it starts again, where that makes sense.', 'ตามเวลาไทย งานที่พลาดตอนปิดเครื่องจะทำหนึ่งครั้งเมื่อเปิดใหม่ เฉพาะงานที่ควรทำย้อนหลัง')}>
        <Load q={sch}>{(rows) => <Table label={t('Schedules', 'ตารางเวลา')} rows={rows} cols={[{ head: t('Task', 'งาน'), wrap: true, cell: (s) => (lang === 'th' ? s.title_th : s.title_en) }, { head: t('When', 'เวลา'), cell: (s) => <button className="text-left underline decoration-line-strong underline-offset-4 hover:decoration-ink" onClick={() => edit(s)}>{cronText(s.cron, lang === 'th')}</button> }, { head: t('Next', 'ครั้งต่อไป'), cell: (s) => <span className="whitespace-nowrap text-dim">{s.enabled && s.next_run_at ? ago(s.next_run_at, lang) : '–'}</span> },
          { head: t('On', 'เปิด'), cell: (s) => <Switch label={lang === 'th' ? s.title_th : s.title_en} checked={s.enabled} disabled={busy} onChange={(v) => act(() => api.patch(`/schedules/${s.key}`, { enabled: v }))} /> }, { head: '', right: true, cell: (s) => <Button small tone="quiet" icon={Play} busy={busy} onClick={() => run(s.job_kind)}>{t('Run now', 'ทำเลย')}</Button> }]} />}</Load></Panel>
        <Panel title={t('Follow-on work', 'งานต่อเนื่อง')} note={t('Started by an event, without a schedule', 'เริ่มจากเหตุการณ์ ไม่ใช่ตารางเวลา')}><ul className="space-y-2">{[[t('A script is written or edited', 'เขียนหรือแก้สคริปต์'), t('quality is checked', 'ตรวจคุณภาพ')], [t('A digital order is paid', 'คำสั่งซื้อดิจิทัลชำระเงินแล้ว'), t('the delivery package is made', 'สร้างชุดส่งมอบ')], [t('An account is connected', 'เชื่อมต่อบัญชี'), t('its identity and health are checked', 'ตรวจตัวตนและสุขภาพ')], [t('A post goes live', 'โพสต์เผยแพร่แล้ว'), t('its statistics are scheduled', 'ตั้งเวลาเก็บสถิติ')], [t('New statistics arrive', 'มีสถิติใหม่เข้ามา'), t('the decision engine looks for improvements', 'ตัวช่วยตัดสินใจมองหาจุดปรับปรุง')]].map(([a, b]) => <li key={a} className="grid gap-x-3 sm:grid-cols-2"><span>{a}</span><span className="text-dim">→ {b}</span></li>)}</ul></Panel>
        {!sch.data?.length && kinds.length > 0 && <Empty title={t('No schedules', 'ไม่มีตารางเวลา')} />}</div>
    </div>{form}</Page>)
}
