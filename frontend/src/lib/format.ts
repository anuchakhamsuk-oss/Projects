import type { Lang } from './i18n.tsx'

const TZ = 'Asia/Bangkok'
const loc = (l: Lang) => (l === 'th' ? 'th-TH' : 'en-GB')

/** Satang to baht text. Whole baht from ฿100 upwards, satang below that when present. */
export function baht(satang: number | null | undefined, opts: { exact?: boolean; sign?: boolean } = {}): string {
  if (satang == null) return '–'
  const v = satang / 100, abs = Math.abs(v)
  const digits = opts.exact || (abs < 100 && abs % 1 !== 0) ? 2 : 0
  const s = abs.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
  return `${v < 0 ? '−' : opts.sign && v > 0 ? '+' : ''}฿${s}`
}
export function bahtShort(satang: number): string {
  const v = satang / 100, a = Math.abs(v), sign = v < 0 ? '−' : ''
  if (a >= 1e6) return `${sign}฿${+(a / 1e6).toFixed(1)}M`
  if (a >= 1000) return `${sign}฿${+(a / 1000).toFixed(a >= 1e5 ? 0 : 1)}k`
  return `${sign}฿${Math.round(a)}`
}
/** "1,234.50" to 123450 satang. Returns null when it is not an amount. */
export function toSatang(text: string): number | null {
  const s = text.replace(/[฿,\s]/g, '')
  return /^\d+(\.\d{1,2})?$/.test(s) ? Math.round(parseFloat(s) * 100) : null
}
export const num = (n: number | null | undefined) => (n == null ? '–' : n.toLocaleString('en-US'))
export const pct = (n: number | null | undefined) => (n == null ? '–' : `${+n.toFixed(1)}%`)
export const hours = (min: number, l: Lang) => (min < 60 ? `${min} ${l === 'th' ? 'นาที' : 'min'}` : `${+(min / 60).toFixed(1)} ${l === 'th' ? 'ชม.' : 'h'}`)

/** Plain dates have no time zone; do not shift them. */
export const day = (iso: string | null | undefined, l: Lang, opts: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short' }) =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString(loc(l), { ...opts, timeZone: 'UTC' }) : '–'
export const month = (ym: string, l: Lang) => day(`${ym}-01`, l, { month: 'short' })
export const when = (iso: string | null | undefined, l: Lang) =>
  iso ? new Date(iso).toLocaleString(loc(l), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: TZ }) : '–'
export function ago(iso: string | null | undefined, l: Lang, now = Date.now()): string {
  if (!iso) return '–'
  const s = Math.round((new Date(iso).getTime() - now) / 1000), f = new Intl.RelativeTimeFormat(l, { numeric: 'auto' })
  const a = Math.abs(s)
  return a < 60 ? f.format(s, 'second') : a < 3600 ? f.format(Math.round(s / 60), 'minute') : a < 86400 ? f.format(Math.round(s / 3600), 'hour') : f.format(Math.round(s / 86400), 'day')
}
export const today = () => new Date().toLocaleDateString('en-CA', { timeZone: TZ })
/** Percent change, or null when there is no meaningful base. */
export const change = (cur: number, prev: number) => (prev > 0 ? ((cur - prev) / prev) * 100 : null)
