import { api } from '../lib/api.ts'
import { ago, when } from '../lib/format.ts'
import { useAct } from '../lib/hooks.ts'
import { useLang } from '../lib/i18n.tsx'
import type { Approval } from '../lib/types.ts'
import { Button, Facts, Status } from './kit.tsx'

const text = (v: unknown): string => (Array.isArray(v) ? v.map(text).join(', ') : v !== null && typeof v === 'object' ? Object.entries(v).map(([k, x]) => `${k}: ${text(x)}`).join(' · ') : String(v ?? '–'))
/** Shows exactly what is being approved: the stored, frozen request. */
export function ApprovalCard({ a }: { a: Approval }) {
  const { t, lang } = useLang(), { act, busy } = useAct()
  const decide = (approve: boolean) => act(() => api.post(`/approvals/${a.id}`, { approve }), approve ? t('Approved', 'อนุมัติแล้ว') : t('Rejected', 'ไม่อนุมัติ'))
  return (
    <article className="rounded-lg border border-line-strong p-3.5">
      <p className="font-medium break-words">{a.title[lang]}</p>
      {a.requested_by.startsWith('assistant:') && <p className="mt-0.5 text-[13px] text-dim">{t('Asked by AI assistant', 'ขอโดยผู้ช่วย AI')}: {a.requested_by.slice(10)}</p>}
      <details className="mt-1.5 text-[13px]"><summary className="text-dim hover:text-ink">{t('Exact request', 'รายละเอียดคำขอ')}</summary><div className="mt-2"><Facts items={Object.entries(a.payload).map(([k, v]) => [k.replaceAll('_', ' '), k.endsWith('_at') ? when(String(v), lang) : text(v)])} /></div></details>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[13px] text-dim">{a.status === 'pending' ? t(`Expires ${ago(a.expires_at, lang)}`, `หมดอายุ${ago(a.expires_at, lang)}`) : <Status code={a.status} />}</span>
        {a.status === 'pending' && <div className="flex gap-2"><Button small disabled={busy} onClick={() => decide(false)}>{t('Reject', 'ไม่อนุมัติ')}</Button><Button small tone="primary" busy={busy} onClick={() => decide(true)}>{t('Approve', 'อนุมัติ')}</Button></div>}
      </div>
    </article>
  )
}
