import type { UseQueryResult } from '@tanstack/react-query'
import { AlertTriangle, ArrowDown, ArrowUp, Check, CircleDashed, CircleX, Clock, Loader2, Search, X, type LucideIcon } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useId, useMemo, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { errorText, useLabel, useLang, useT } from '../lib/i18n.tsx'

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ')

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { tone?: 'primary' | 'plain' | 'quiet' | 'danger'; icon?: LucideIcon; busy?: boolean; small?: boolean }
export function Button({ tone = 'plain', icon: Icon, busy, small, className, children, disabled, ...p }: BtnProps) {
  return (
    <button type="button" {...p} disabled={disabled || busy}
      className={cx('inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md font-medium whitespace-nowrap transition-colors active:translate-y-px disabled:cursor-not-allowed disabled:opacity-50',
        small ? 'h-7 px-2.5 text-[13px]' : 'h-9 px-3.5',
        tone === 'primary' && 'bg-accent text-accent-ink hover:bg-[#a9e2c9]',
        tone === 'plain' && 'border border-line-strong bg-raised hover:bg-hover',
        tone === 'quiet' && 'text-dim hover:bg-hover hover:text-ink',
        tone === 'danger' && 'border border-[#6b3535] bg-[#2a1719] text-bad hover:bg-[#3a1d1f]', className)}>
      {busy ? <Loader2 size={15} className="animate-spin" /> : Icon ? <Icon size={15} aria-hidden /> : null}
      {children}
    </button>
  )
}

export function Page({ title, lead, actions, children }: { title: string; lead?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  useEffect(() => { document.title = `${title} · Revenue OS` }, [title])
  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.22, ease: 'easeOut' }} className="mx-auto max-w-[1440px] px-4 pt-6 pb-16 md:px-8">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 className="text-[26px] leading-tight font-semibold tracking-tight">{title}</h1>
          {lead && <p className="mt-1 max-w-[68ch] text-dim">{lead}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </header>
      {children}
    </motion.div>
  )
}

export function Panel({ title, note, actions, children, className, flush }: { title?: ReactNode; note?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <section className={cx('min-w-0 rounded-lg border border-line bg-panel', className)}>
      {(title || actions) && (
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-4 pt-3.5">
          <div className="min-w-0">
            {title && <h2 className="text-[15px] font-semibold">{title}</h2>}
            {note && <p className="text-[13px] text-dim">{note}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={flush ? 'pt-3' : 'p-4'}>{children}</div>
    </section>
  )
}

/** Figures side by side in one ruled strip. */
export function Stats({ children }: { children: ReactNode }) {
  return <dl className="mb-4 flex flex-wrap gap-px overflow-hidden rounded-lg border border-line bg-line">{children}</dl>
}
export function Stat({ label, value, delta, goodWhen = 'up', hint }: { label: string; value: ReactNode; delta?: number | null; goodWhen?: 'up' | 'down'; hint?: ReactNode }) {
  const t = useT()
  const up = (delta ?? 0) >= 0, good = up === (goodWhen === 'up')
  return (
    <div className="min-w-0 flex-1 basis-[calc(50%-1px)] bg-panel px-4 py-3.5 md:basis-[170px]">
      <dt className="text-[13px] text-dim">{label}</dt>
      <dd className="num mt-0.5 text-[22px] leading-tight font-semibold">{value}</dd>
      {(delta != null || hint) && (
        <dd className="mt-1 flex flex-wrap items-center gap-x-1.5 text-[13px] text-dim">
          {delta != null && (
            <span className={cx('num inline-flex items-center gap-0.5', Math.abs(delta) < 0.5 ? 'text-dim' : good ? 'text-good' : 'text-bad')}>
              {up ? <ArrowUp size={13} aria-label={t('up', 'เพิ่มขึ้น')} /> : <ArrowDown size={13} aria-label={t('down', 'ลดลง')} />}{Math.abs(delta) > 999 ? '>999' : Math.abs(delta).toFixed(0)}%
            </span>
          )}
          {hint}
        </dd>
      )}
    </div>
  )
}

type Tone = 'good' | 'warn' | 'bad' | 'info' | 'plain'
const TONES: Record<string, Tone> = {
  succeeded: 'good', approved: 'good', active: 'good', ready: 'good', published: 'good', won: 'good', accepted: 'good', delivered: 'good', completed: 'good', live: 'good', promoted: 'good', confirmed: 'good', healthy: 'good', adopted: 'good', paid: 'good',
  running: 'info', rendering: 'info', publishing: 'info', scheduled: 'info', applied: 'info', testing: 'info', contacted: 'info', proposal: 'info', sent: 'info', shipped: 'info', concluded: 'info',
  attention: 'warn', awaiting_approval: 'warn', needs_check: 'warn', assisted_ready: 'warn', prepared: 'warn', to_ship: 'warn', pending: 'warn', proposed: 'warn', idea: 'warn', rolled_back: 'warn',
  failed: 'bad', broken: 'bad', rejected: 'bad',
}
const TONE: Record<Tone, [string, LucideIcon]> = {
  good: ['text-good', Check], warn: ['text-warn', AlertTriangle], bad: ['text-bad', CircleX], info: ['text-accent', Clock], plain: ['text-faint', CircleDashed],
}
export function Status({ code, tone, children }: { code?: string; tone?: Tone; children?: ReactNode }) {
  const label = useLabel()
  const [color, Icon] = TONE[tone ?? TONES[code ?? ''] ?? 'plain']
  return <span className="inline-flex items-center gap-1.5 align-middle text-[13px] whitespace-nowrap"><Icon size={14} className={color} aria-hidden />{children ?? label(code)}</span>
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-1 px-4 py-8">
      <p className="font-medium">{title}</p>
      {children && <p className="max-w-[60ch] text-dim">{children}</p>}
      {action && <div className="mt-3 flex flex-wrap gap-2">{action}</div>}
    </div>
  )
}

/** Loading, error and data states for one query. Old data stays visible while it refreshes. */
export function Load<D>({ q, children, height = 160 }: { q: UseQueryResult<D>; children: (d: D) => ReactNode; height?: number }) {
  const { lang, t } = useLang()
  if (q.data !== undefined) return <>{children(q.data)}</>
  if (q.isError) return <Empty title={t('This could not be loaded', 'โหลดข้อมูลไม่สำเร็จ')} action={<Button onClick={() => q.refetch()}>{t('Try again', 'ลองอีกครั้ง')}</Button>}>{errorText(q.error, lang)}</Empty>
  return <div className="skeleton" style={{ height }} aria-busy="true" aria-label={t('Loading', 'กำลังโหลด')} />
}

export type Col<R> = { head: string; cell: (r: R) => ReactNode; sort?: (r: R) => number | string | null; right?: boolean; hide?: boolean; wrap?: boolean }
export function Table<R extends { id?: number | string }>({ rows, cols, onRow, empty, page = 25, search, label }: {
  rows: R[]; cols: Col<R>[]; onRow?: (r: R) => void; empty?: ReactNode; page?: number; search?: (r: R) => string; label: string
}) {
  const t = useT()
  const [by, setBy] = useState<{ i: number; desc: boolean } | null>(null)
  const [n, setN] = useState(page), [q, setQ] = useState('')
  const shown = useMemo(() => {
    let r = q && search ? rows.filter((x) => search(x).toLowerCase().includes(q.toLowerCase())) : rows
    const key = by && cols[by.i]?.sort
    if (key) r = [...r].sort((a, b) => {
      const x = key(a), y = key(b)
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1 // missing values always last
      return (x < y ? -1 : x > y ? 1 : 0) * (by.desc ? -1 : 1)
    })
    return r
  }, [rows, q, by, cols, search])
  if (!rows.length) return <>{empty ?? <Empty title={t('Nothing here yet', 'ยังไม่มีรายการ')} />}</>
  const vis = cols.map((c, i) => ({ c, i })).filter((x) => !x.c.hide)
  return (
    <>
      {search && rows.length > 8 && (
        <div className="relative mx-4 mb-3 max-w-xs">
          <Search size={15} className="absolute top-2.5 left-2.5 text-faint" aria-hidden />
          <input className="field !pl-8" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('Search', 'ค้นหา')} aria-label={`${t('Search', 'ค้นหา')} ${label}`} />
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left" aria-label={label}>
          <thead>
            <tr className="border-b border-line text-[13px] text-dim">
              {vis.map(({ c, i }) => (
                <th key={i} scope="col" className={cx('px-3 py-2 font-medium whitespace-nowrap first:pl-4 last:pr-4', c.right && 'text-right')} aria-sort={by?.i === i ? (by.desc ? 'descending' : 'ascending') : undefined}>
                  {c.sort ? (
                    <button className="inline-flex items-center gap-1 hover:text-ink" onClick={() => setBy(by?.i === i ? (by.desc ? { i, desc: false } : null) : { i, desc: true })}>
                      {c.head}{by?.i === i && (by.desc ? <ArrowDown size={12} /> : <ArrowUp size={12} />)}
                    </button>
                  ) : c.head}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.slice(0, n).map((r, k) => (
              <tr key={r.id ?? k} className={cx('border-b border-line last:border-0', onRow && 'cursor-pointer hover:bg-hover')} onClick={onRow && ((e) => { if (!(e.target as HTMLElement).closest('button,a,input,select,label')) onRow(r) })}>
                {vis.map(({ c, i }, pos) => (
                  <td key={i} className={cx('min-w-[88px] px-3 py-2.5 align-middle first:min-w-[150px] first:pl-4 last:pr-4', c.right && 'num text-right whitespace-nowrap', c.wrap ? 'min-w-[200px]' : '')}>
                    {pos === 0 && onRow ? <button className="text-left hover:underline" onClick={() => onRow(r)}>{c.cell(r)}</button> : c.cell(r)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!shown.length && <p className="px-4 py-6 text-dim">{t('No matches', 'ไม่พบรายการที่ตรงกัน')}</p>}
      {shown.length > n && <div className="p-3"><Button small tone="quiet" onClick={() => setN(n + page * 2)}>{t(`Show more (${shown.length - n} left)`, `แสดงเพิ่ม (เหลือ ${shown.length - n})`)}</Button></div>}
    </>
  )
}

export function Tabs<K extends string>({ value, onChange, items, label }: { value: K; onChange: (k: K) => void; items: { key: K; label: string; count?: number }[]; label: string }) {
  const id = useId()
  return (
    <div role="tablist" aria-label={label} className="mb-4 flex gap-1 overflow-x-auto border-b border-line"
      onKeyDown={(e) => {
        const i = items.findIndex((x) => x.key === value), d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
        if (!d) return
        const next = items[(i + d + items.length) % items.length].key
        onChange(next); (e.currentTarget.querySelector(`[data-k="${next}"]`) as HTMLElement | null)?.focus()
      }}>
      {items.map((x) => (
        <button key={x.key} data-k={x.key} role="tab" aria-selected={x.key === value} tabIndex={x.key === value ? 0 : -1} onClick={() => onChange(x.key)}
          className={cx('relative px-3 py-2 font-medium whitespace-nowrap -outline-offset-2', x.key === value ? 'text-ink' : 'text-dim hover:text-ink')}>
          {x.label}{x.count ? <span className="num ml-1.5 text-[13px] text-faint">{x.count}</span> : null}
          {x.key === value && <motion.span layoutId={id} className="absolute inset-x-2 -bottom-px h-0.5 bg-accent" transition={{ duration: 0.2 }} />}
        </button>
      ))}
    </div>
  )
}

export function Segmented<K extends string | number>({ value, onChange, items, label }: { value: K; onChange: (k: K) => void; items: { key: K; label: string }[]; label: string }) {
  return (
    <div role="group" aria-label={label} className="inline-flex max-w-full overflow-x-auto rounded-md border border-line-strong bg-ground p-0.5">
      {items.map((x) => (
        <button key={x.key} aria-pressed={x.key === value} onClick={() => onChange(x.key)} className={cx('h-7 shrink-0 rounded-sm px-2.5 text-[13px] font-medium whitespace-nowrap', x.key === value ? 'bg-hover text-ink' : 'text-dim hover:text-ink')}>{x.label}</button>
      ))}
    </div>
  )
}

/** A modal dialog. `side` docks it to the right for reading and editing one record. */
export function Dialog({ open, onClose, title, children, footer, side, wide }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode; side?: boolean; wide?: boolean }) {
  const t = useT(), id = useId(), box = useRef<HTMLDivElement>(null), close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    if (!open) return
    const back = document.activeElement as HTMLElement | null
    const el = box.current!
    const items = () => [...el.querySelectorAll<HTMLElement>('button,[href],input,select,textarea,[tabindex="0"]')].filter((x) => !x.hasAttribute('disabled') && x.offsetParent !== null)
    ;(el.querySelector<HTMLElement>('input:not([type=hidden]),select,textarea') ?? el).focus()
    const key = (e: KeyboardEvent) => {
      if ([...document.querySelectorAll('[role=dialog]')].at(-1) !== el) return // only the topmost dialog reacts
      if (e.key === 'Escape') { e.preventDefault(); close.current() }
      if (e.key === 'Tab') {
        const f = items(), first = f[0], last = f.at(-1)
        if (e.shiftKey && (document.activeElement === first || document.activeElement === el)) { e.preventDefault(); last?.focus() }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus() }
      }
    }
    document.addEventListener('keydown', key)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', key); document.body.style.overflow = prev; back?.focus?.() }
  }, [open])
  return (
    <AnimatePresence>
      {open && (
        <motion.div className={cx('fixed inset-0 z-50 flex bg-black/60', side ? 'justify-end' : 'items-center justify-center p-4')} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}
          onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
          <motion.div ref={box} role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1}
            initial={side ? { x: 40 } : { y: 10 }} animate={{ x: 0, y: 0 }} exit={side ? { x: 40 } : { y: 10 }} transition={{ duration: 0.2, ease: 'easeOut' }}
            className={cx('flex flex-col border-line-strong bg-panel outline-none', side ? 'h-full w-full max-w-[640px] border-l' : cx('max-h-[90dvh] w-full rounded-lg border shadow-2xl shadow-black/50', wide ? 'max-w-3xl' : 'max-w-lg'))}>
            <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-3.5">
              <h2 id={id} className="min-w-0 text-[17px] font-semibold break-words">{title}</h2>
              <button onClick={onClose} aria-label={t('Close', 'ปิด')} className="-mr-1.5 rounded-md p-1.5 text-dim hover:bg-hover hover:text-ink"><X size={18} /></button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
            {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-3">{footer}</div>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function Meter({ value, max = 100, label, tone = 'accent' }: { value: number; max?: number; label: string; tone?: 'accent' | 'warn' | 'bad' }) {
  const p = Math.max(0, Math.min(100, (value / max) * 100))
  return (
    <div role="meter" aria-label={label} aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={max} className="h-1.5 overflow-hidden rounded-full bg-hover">
      <div className={cx('h-full rounded-full transition-[width] duration-500', tone === 'bad' ? 'bg-bad' : tone === 'warn' ? 'bg-warn' : 'bg-accent')} style={{ width: `${p}%` }} />
    </div>
  )
}

export function Switch({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled} onClick={() => onChange(!checked)}
      className={cx('relative h-5 w-9 shrink-0 rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-40', checked ? 'bg-accent' : 'bg-line-strong')}>
      <span className={cx('absolute top-0.5 left-0.5 size-4 rounded-full bg-ground transition-transform', checked && 'translate-x-4')} />
    </button>
  )
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(110px,auto)_1fr] gap-x-5 gap-y-1.5">
      {items.filter(([, v]) => v !== '' && v != null).map(([k, v]) => <div key={k} className="contents"><dt className="text-dim">{k}</dt><dd className="min-w-0 break-words [&_.whitespace-nowrap]:whitespace-normal">{v}</dd></div>)}
    </dl>
  )
}

export function CopyButton({ text, label }: { text: string; label?: string }) {
  const t = useT(), [done, setDone] = useState(false)
  return <Button small onClick={async () => { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 1500) }}>{done ? t('Copied', 'คัดลอกแล้ว') : label ?? t('Copy', 'คัดลอก')}</Button>
}
