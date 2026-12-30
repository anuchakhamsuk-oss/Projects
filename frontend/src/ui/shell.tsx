import {
  Activity, Bell, BrainCircuit, Clapperboard, FileDown, FlaskConical, HeartPulse, LayoutDashboard, LogOut, Menu, OctagonX, PackageSearch, Pause, Play, Radar, Search, Settings2, ShieldCheck,
  TrendingUp, Users, Wallet, Workflow, Handshake, ChartNoAxesColumn, X, type LucideIcon,
} from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router'
import { api, isDemo, setDemo } from '../lib/api.ts'
import { ago } from '../lib/format.ts'
import { useAct, useGet, useLive } from '../lib/hooks.ts'
import { useLang, type T } from '../lib/i18n.tsx'
import type { Alert, Approval, Jobs } from '../lib/types.ts'
import { ApprovalCard } from './approval.tsx'
import { Button, cx, Dialog, Empty, Segmented } from './kit.tsx'

type Item = { to: string; icon: LucideIcon; label: string }
export const nav = (t: T): { group: string; items: Item[] }[] => [
  { group: t('Money', 'การเงิน'), items: [
    { to: '/', icon: LayoutDashboard, label: t('Overview', 'ภาพรวม') }, { to: '/revenue', icon: TrendingUp, label: t('Revenue analytics', 'วิเคราะห์รายได้') }, { to: '/finance', icon: Wallet, label: t('Profit & expenses', 'กำไรและรายจ่าย') }] },
  { group: t('Audience', 'ผู้ชม'), items: [
    { to: '/accounts', icon: Users, label: t('Accounts', 'บัญชีทั้งหมด') }, { to: '/growth', icon: ChartNoAxesColumn, label: t('Social growth', 'การเติบโตโซเชียล') }, { to: '/content', icon: Clapperboard, label: t('Content factory', 'โรงงานคอนเทนต์') }] },
  { group: t('Selling', 'การขาย'), items: [
    { to: '/research', icon: PackageSearch, label: t('Product research', 'วิจัยสินค้า') }, { to: '/radar', icon: Radar, label: t('Opportunity radar', 'เรดาร์โอกาส') }, { to: '/crm', icon: Handshake, label: t('Sales & CRM', 'งานขายและลูกค้า') }, { to: '/products', icon: FileDown, label: t('Digital products', 'สินค้าดิจิทัล') }] },
  { group: t('System', 'ระบบ'), items: [
    { to: '/automation', icon: Workflow, label: t('Automation', 'ระบบอัตโนมัติ') }, { to: '/tasks', icon: Activity, label: t('Live tasks', 'งานที่กำลังทำ') }, { to: '/decisions', icon: BrainCircuit, label: t('Decisions', 'การตัดสินใจ') },
    { to: '/experiments', icon: FlaskConical, label: t('Experiments', 'ห้องทดลอง') }, { to: '/health', icon: HeartPulse, label: t('System health', 'สุขภาพระบบ') }, { to: '/settings', icon: Settings2, label: t('Security & settings', 'ความปลอดภัยและตั้งค่า') }] },
]

function Sidebar({ onPick }: { onPick?: () => void }) {
  const { t } = useLang()
  return (
    <nav aria-label={t('Main', 'เมนูหลัก')} className="flex flex-col gap-5 px-3 pb-6">
      {nav(t).map((g) => (
        <div key={g.group}>
          <p className="mb-1 px-2.5 text-[13px] text-faint">{g.group}</p>
          {g.items.map(({ to, icon: Icon, label }) => (
            <NavLink key={to} to={to} end={to === '/'} onClick={onPick} className={({ isActive }) => cx('relative flex h-8 items-center gap-2.5 rounded-md px-2.5 transition-colors', isActive ? 'bg-hover font-medium text-ink' : 'text-dim hover:bg-raised hover:text-ink')}>
              {({ isActive }) => <><Icon size={16} aria-hidden className={isActive ? 'text-accent' : ''} />{label}</>}
            </NavLink>
          ))}
        </div>
      ))}
    </nav>
  )
}

function Palette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useLang(), go = useNavigate(), [q, setQ] = useState(''), [at, setAt] = useState(0)
  const items = useMemo(() => nav(t).flatMap((g) => g.items).filter((i) => i.label.toLowerCase().includes(q.toLowerCase()) || i.to.includes(q.toLowerCase())), [t, q])
  useEffect(() => { if (open) { setQ(''); setAt(0) } }, [open])
  const pick = (i?: Item) => { if (i) { go(i.to); onClose() } }
  return (
    <Dialog open={open} onClose={onClose} title={t('Go to a screen', 'ไปยังหน้าจอ')}>
      <input className="field mb-3" value={q} placeholder={t('Type a screen name', 'พิมพ์ชื่อหน้าจอ')} aria-label={t('Screen name', 'ชื่อหน้าจอ')} onChange={(e) => { setQ(e.target.value); setAt(0) }}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') { e.preventDefault(); setAt((x) => Math.min(x + 1, items.length - 1)) }
          if (e.key === 'ArrowUp') { e.preventDefault(); setAt((x) => Math.max(x - 1, 0)) }
          if (e.key === 'Enter') pick(items[at])
        }} />
      <ul className="max-h-80 overflow-y-auto">
        {items.map((i, k) => <li key={i.to}><button onClick={() => pick(i)} onMouseMove={() => setAt(k)} className={cx('flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left', k === at && 'bg-hover')}><i.icon size={16} className="text-dim" />{i.label}</button></li>)}
        {!items.length && <li className="py-3 text-dim">{t('No screen with that name', 'ไม่มีหน้าจอชื่อนี้')}</li>}
      </ul>
    </Dialog>
  )
}

function RunState() {
  const { t } = useLang(), { act, busy } = useAct(), q = useGet<Jobs>('/jobs?limit=1'), [ask, setAsk] = useState(false)
  const s = q.data, send = (action: string, msg: string) => act(() => api.post('/control', { action }), msg)
  if (!s) return null
  const running = s.counts.running ?? 0
  return (
    <div className="flex items-center gap-2">
      <span className="hidden items-center gap-2 text-dim lg:inline-flex">
        <span className={cx('size-2 rounded-full', s.stopped ? 'bg-bad' : s.paused ? 'bg-warn' : 'bg-good')} />
        {s.stopped ? t('Emergency stop is on', 'หยุดฉุกเฉินอยู่') : s.paused ? t('Automation paused', 'พักระบบอัตโนมัติ') : running ? t(`${running} running`, `กำลังทำ ${running} งาน`) : t('Automation on', 'ระบบอัตโนมัติทำงาน')}
      </span>
      {s.stopped ? <Button small busy={busy} icon={Play} onClick={() => send('clear_stop', t('Emergency stop cleared', 'ยกเลิกหยุดฉุกเฉินแล้ว'))}>{t('Clear stop', 'ยกเลิกหยุด')}</Button> : <>
        {s.paused ? <Button small busy={busy} icon={Play} onClick={() => send('resume', t('Automation resumed', 'ทำงานต่อแล้ว'))}>{t('Resume', 'ทำต่อ')}</Button>
          : <Button small busy={busy} icon={Pause} aria-label={t('Pause automation', 'พักระบบอัตโนมัติ')} onClick={() => send('pause', t('Paused. Running tasks will finish.', 'พักแล้ว งานที่กำลังทำจะทำจนเสร็จ'))}><span className="hidden md:inline">{t('Pause', 'พัก')}</span></Button>}
        <Button small tone="danger" icon={OctagonX} aria-label={t('Emergency stop', 'หยุดฉุกเฉิน')} onClick={() => setAsk(true)}><span className="hidden md:inline">{t('Stop', 'หยุด')}</span></Button></>}
      <Dialog open={ask} onClose={() => setAsk(false)} title={t('Stop everything now?', 'หยุดทุกอย่างตอนนี้?')}
        footer={<><Button tone="quiet" onClick={() => setAsk(false)}>{t('Keep running', 'ทำงานต่อ')}</Button><Button tone="danger" busy={busy} onClick={async () => { await send('stop', t('Everything is stopped', 'หยุดทุกอย่างแล้ว')); setAsk(false) }}>{t('Stop everything', 'หยุดทุกอย่าง')}</Button></>}>
        <p>{t('Running tasks are cancelled and nothing new starts, including publishing, until you clear the stop.', 'งานที่กำลังทำจะถูกยกเลิก และจะไม่มีงานใหม่เริ่ม รวมถึงการโพสต์ จนกว่าคุณจะยกเลิกหยุดฉุกเฉิน')}</p>
      </Dialog>
    </div>
  )
}

function Inbox() {
  const { t, lang } = useLang(), [open, setOpen] = useState(false), { act } = useAct()
  const approvals = useGet<Approval[]>('/approvals').data ?? [], alerts = useGet<Alert[]>('/alerts').data ?? []
  const n = approvals.length + alerts.length, urgent = alerts.some((a) => a.severity !== 'info')
  return (
    <>
      <button onClick={() => setOpen(true)} aria-label={t(`Inbox, ${n} items`, `กล่องแจ้งเตือน ${n} รายการ`)} className="relative rounded-md p-2 text-dim hover:bg-hover hover:text-ink">
        <Bell size={17} />{n > 0 && <span className={cx('num absolute -top-0.5 -right-0.5 min-w-4 rounded-full px-1 text-center text-[11px] leading-4 font-semibold text-accent-ink', urgent ? 'bg-warn' : 'bg-accent')}>{n}</span>}
      </button>
      <Dialog side open={open} onClose={() => setOpen(false)} title={t('Waiting for you', 'รอคุณตัดสินใจ')}>
        {!n && <Empty title={t('Nothing is waiting', 'ไม่มีอะไรรออยู่')} />}
        <div className="space-y-3">
          {alerts.map((a) => (
            <div key={a.id} className="rounded-lg border border-line-strong p-3.5">
              <p className="font-medium">{a.title[lang]}</p>
              {a.detail && <p className="mt-1 break-words text-dim">{a.detail}</p>}
              <div className="mt-2.5 flex items-center justify-between text-[13px] text-dim"><span>{ago(a.last_seen_at, lang)}{a.count > 1 && ` · ${a.count}×`}</span><Button small onClick={() => act(() => api.post(`/alerts/${a.id}/resolve`))}>{t('Mark as handled', 'จัดการแล้ว')}</Button></div>
            </div>
          ))}
          {approvals.map((a) => <ApprovalCard key={a.id} a={a} />)}
        </div>
      </Dialog>
    </>
  )
}

export function Shell({ children }: { children: ReactNode }) {
  const { t, lang, setLang } = useLang(), live = useLive(), at = useLocation(), demo = isDemo()
  const [menu, setMenu] = useState(false), [palette, setPalette] = useState(false)
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette(true) } }
    addEventListener('keydown', k)
    return () => removeEventListener('keydown', k)
  }, [])
  useEffect(() => { document.getElementById('main')?.scrollTo(0, 0) }, [at.pathname])
  const switchTo = (v: boolean) => { setDemo(v); location.assign('/') }
  const brand = <div className="flex h-14 shrink-0 items-center gap-2.5 px-5"><img src="/mark.svg" alt="" className="size-7" /><span className="text-[15px] font-semibold tracking-tight">Revenue OS</span></div>
  return (
    <div className="flex h-dvh">
      <a href="#main" className="sr-only z-[80] focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:rounded-md focus:bg-raised focus:px-3 focus:py-2">{t('Skip to content', 'ข้ามไปยังเนื้อหา')}</a>
      <aside className="hidden w-[232px] shrink-0 flex-col overflow-y-auto border-r border-line bg-panel md:flex">{brand}<Sidebar /></aside>
      <AnimatePresence>
        {menu && <motion.div className="fixed inset-0 z-40 bg-black/60 md:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setMenu(false)}>
          <motion.aside className="h-full w-[260px] overflow-y-auto bg-panel" initial={{ x: -40 }} animate={{ x: 0 }} exit={{ x: -40 }} onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between pr-3">{brand}<button aria-label={t('Close menu', 'ปิดเมนู')} onClick={() => setMenu(false)} className="p-2 text-dim"><X size={18} /></button></div><Sidebar onPick={() => setMenu(false)} />
          </motion.aside>
        </motion.div>}
      </AnimatePresence>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b border-line px-3 md:px-6">
          <button className="rounded-md p-2 text-dim hover:bg-hover md:hidden" aria-label={t('Open menu', 'เปิดเมนู')} onClick={() => setMenu(true)}><Menu size={18} /></button>
          <button onClick={() => setPalette(true)} className="hidden h-8 items-center gap-2 rounded-md border border-line bg-panel px-2.5 text-dim hover:border-line-strong hover:text-ink sm:flex"><Search size={14} />{t('Go to', 'ไปยัง')}<kbd className="font-mono text-xs text-faint">Ctrl K</kbd></button>
          <div className="ml-auto flex items-center gap-2 md:gap-3">
            <RunState />
            <Segmented label={t('Dataset', 'ชุดข้อมูล')} value={demo ? 'demo' : 'real'} onChange={(k) => k !== (demo ? 'demo' : 'real') && switchTo(k === 'demo')} items={[{ key: 'real', label: t('Real', 'ข้อมูลจริง') }, { key: 'demo', label: t('Demo', 'ตัวอย่าง') }]} />
            <Inbox />
            <button onClick={() => setLang(lang === 'th' ? 'en' : 'th')} className="hidden h-8 rounded-md px-2 font-medium text-dim hover:bg-hover hover:text-ink sm:block" aria-label={t('เปลี่ยนเป็นภาษาไทย', 'Switch to English')}>{lang === 'th' ? 'EN' : 'ไทย'}</button>
            <button onClick={async () => { await api.post('/auth/logout').catch(() => {}); location.assign('/') }} aria-label={t('Sign out', 'ออกจากระบบ')} className="hidden rounded-md p-2 text-dim hover:bg-hover hover:text-ink sm:block"><LogOut size={16} /></button>
          </div>
        </header>
        {!live && <p role="alert" className="flex items-center gap-2 border-b border-line bg-[#2b2310] px-4 py-2 text-warn md:px-8">{t('Connection to Revenue OS was lost. Figures may be out of date. Reconnecting…', 'ขาดการเชื่อมต่อกับ Revenue OS ตัวเลขอาจไม่เป็นปัจจุบัน กำลังเชื่อมต่อใหม่…')}</p>}
        {demo && <div className="flex items-start gap-x-3 border-b border-[#4a3a58] bg-[#231b2b] px-4 py-2 text-demo md:px-8" data-testid="demo-banner"><ShieldCheck size={15} aria-hidden className="mt-1 shrink-0" /><span>{t('Example data. Every name and number here is made up, and nothing is sent to any platform.', 'ข้อมูลตัวอย่าง ชื่อและตัวเลขทั้งหมดสมมติขึ้น และไม่มีการส่งอะไรไปยังแพลตฟอร์มใด')}</span></div>}
        <main id="main" tabIndex={-1} className="min-h-0 flex-1 overflow-y-auto outline-none">{children}</main>
      </div>
      <Palette open={palette} onClose={() => setPalette(false)} />
    </div>
  )
}
