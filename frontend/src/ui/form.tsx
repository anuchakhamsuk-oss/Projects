import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { toSatang } from '../lib/format.ts'
import { useAct } from '../lib/hooks.ts'
import { useT } from '../lib/i18n.tsx'
import { Button, Dialog } from './kit.tsx'

type Option = { value: string | number; label: string }
export type Field = {
  key: string; label: string; hint?: ReactNode; required?: boolean; placeholder?: string; half?: boolean; show?: (v: Values) => boolean
  /** money: typed in baht, sent as satang. lines: one item per line, sent as a list. datetime: local time, sent with its offset. */
  type?: 'text' | 'textarea' | 'number' | 'money' | 'date' | 'datetime' | 'select' | 'check' | 'lines' | 'multi' | 'password' | 'email' | 'url'
  options?: Option[]; min?: number; max?: number; step?: number; rows?: number
}
export type Values = Record<string, any>

const show = (f: Field, v: unknown): any => {
  if (f.type === 'check') return Boolean(v)
  if (f.type === 'multi') return v ?? []
  if (v == null) return f.type === 'select' && f.required ? (f.options?.[0]?.value ?? '') : ''
  if (f.type === 'money') return String((v as number) / 100)
  if (f.type === 'lines') return (v as string[]).join('\n')
  return String(v)
}

/** Reads what was typed. Returns the value to send, or the problem to show. */
export function parse(f: Field, raw: any, t: (en: string, th: string) => string): { value?: unknown; error?: string } {
  if (f.type === 'check') return { value: Boolean(raw) }
  if (f.type === 'multi') return f.required && !raw.length ? { error: t('Choose at least one', 'เลือกอย่างน้อยหนึ่งรายการ') } : { value: raw }
  const s = String(raw ?? '').trim()
  if (f.type === 'lines') {
    const v = s.split('\n').map((x) => x.trim()).filter(Boolean)
    return f.required && !v.length ? { error: t('Add at least one line', 'ใส่อย่างน้อยหนึ่งบรรทัด') } : { value: v }
  }
  if (!s) return f.required ? { error: t('Required', 'จำเป็นต้องกรอก') } : { value: undefined }
  if (f.type === 'money') { const v = toSatang(s); return v == null ? { error: t('Enter an amount such as 1,250.50', 'ใส่จำนวนเงิน เช่น 1,250.50') } : { value: v } }
  if (f.type === 'number') {
    const v = Number(s)
    if (!Number.isFinite(v)) return { error: t('Enter a number', 'ใส่ตัวเลข') }
    if ((f.min != null && v < f.min) || (f.max != null && v > f.max)) return { error: t(`Must be ${f.min ?? '…'} to ${f.max ?? '…'}`, `ต้องอยู่ระหว่าง ${f.min ?? '…'} ถึง ${f.max ?? '…'}`) }
    return { value: v }
  }
  if (f.type === 'datetime') return { value: new Date(s).toISOString() }
  if (f.type === 'select' && typeof f.options?.[0]?.value === 'number') return { value: Number(s) }
  return { value: s }
}

export function useForm(fields: Field[], initial: Values = {}) {
  const t = useT()
  const [v, setV] = useState<Values>(() => Object.fromEntries(fields.map((f) => [f.key, show(f, initial[f.key])])))
  const [err, setErr] = useState<Record<string, string>>({})
  const set = (k: string, x: unknown) => { setV((o) => ({ ...o, [k]: x })); setErr((o) => ({ ...o, [k]: '' })) }
  const read = (): Values | null => {
    const out: Values = {}, bad: Record<string, string> = {}
    for (const f of fields) {
      if (f.show && !f.show(v)) continue
      const r = parse(f, v[f.key], t)
      if (r.error) bad[f.key] = r.error
      else if (r.value !== undefined) out[f.key] = r.value
      else if (initial[f.key] && typeof initial[f.key] === 'string') out[f.key] = '' // clearing a filled text field
    }
    setErr(bad)
    return Object.keys(bad).length ? null : out
  }
  return { v, set, err, read }
}

export function Fields({ fields, form }: { fields: Field[]; form: ReturnType<typeof useForm> }) {
  const base = useId()
  return (
    <div className="grid grid-cols-2 gap-x-4 gap-y-3.5">
      {fields.filter((f) => !f.show || f.show(form.v)).map((f) => {
        const id = `${base}-${f.key}`, e = form.err[f.key], v = form.v[f.key]
        const common = { id, className: 'field', 'aria-invalid': !!e, 'aria-describedby': e || f.hint ? `${id}-d` : undefined, placeholder: f.placeholder }
        const onText = (x: { target: { value: string } }) => form.set(f.key, x.target.value)
        return (
          <div key={f.key} className={f.half ? 'col-span-2 sm:col-span-1' : 'col-span-2'}>
            {f.type === 'check' ? (
              <label className="flex cursor-pointer items-start gap-2.5"><input id={id} type="checkbox" checked={v} onChange={(x) => form.set(f.key, x.target.checked)} className="mt-1 size-4 accent-accent" /><span>{f.label}</span></label>
            ) : f.type === 'multi' ? (
              <fieldset><legend className="mb-1 font-medium">{f.label}</legend>
                <div className="max-h-56 space-y-1 overflow-y-auto rounded-md border border-line-strong bg-ground p-2">
                  {f.options!.map((o) => <label key={o.value} className="flex cursor-pointer items-center gap-2.5 rounded-sm px-1.5 py-1 hover:bg-hover"><input type="checkbox" className="size-4 accent-accent" checked={v.includes(o.value)} onChange={(x) => form.set(f.key, x.target.checked ? [...v, o.value] : v.filter((y: unknown) => y !== o.value))} />{o.label}</label>)}
                </div>
              </fieldset>
            ) : (
              <>
                <label htmlFor={id} className="mb-1 block font-medium">{f.label}{!f.required && <OptionalMark />}</label>
                {f.type === 'textarea' || f.type === 'lines' ? <textarea {...common} rows={f.rows ?? 4} value={v} onChange={onText} />
                  : f.type === 'select' ? <select {...common} value={v} onChange={onText}>{!f.required && <option value="">–</option>}{f.options!.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
                    : f.type === 'money' ? <div className="relative"><span className="absolute top-[7px] left-3 text-dim">฿</span><input {...common} className="field num !pl-7" inputMode="decimal" value={v} onChange={onText} /></div>
                      : <input {...common} type={f.type === 'datetime' ? 'datetime-local' : f.type ?? 'text'} min={f.min} max={f.max} step={f.type === 'number' ? (f.step ?? 'any') : undefined} autoComplete={f.type === 'password' ? 'current-password' : 'off'} value={v} onChange={onText} />}
              </>
            )}
            {(e || f.hint) && <p id={`${id}-d`} className={e ? 'mt-1 text-[13px] text-bad' : 'mt-1 text-[13px] text-dim'}>{e || f.hint}</p>}
          </div>
        )
      })}
    </div>
  )
}
function OptionalMark() { const t = useT(); return <span className="ml-1.5 text-[13px] font-normal text-faint">{t('optional', 'ไม่บังคับ')}</span> }

export type FormSpec = { title: string; intro?: ReactNode; fields: Field[]; initial?: Values; submit: string; done?: string; danger?: boolean; send: (v: Values) => Promise<unknown>; then?: (r: any) => void }

export function FormDialog({ spec, onClose }: { spec: FormSpec | null; onClose: () => void }) {
  return spec ? <OpenForm key={spec.title} spec={spec} onClose={onClose} /> : null
}
function OpenForm({ spec, onClose }: { spec: FormSpec; onClose: () => void }) {
  const t = useT(), { act, busy } = useAct(), form = useForm(spec.fields, spec.initial), id = useId()
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const v = form.read()
    if (!v) return
    let result: unknown
    const ok = await act(async () => { result = await spec.send(v); return true }, spec.done)
    if (ok) { onClose(); spec.then?.(result) }
  }
  return (
    <Dialog open onClose={onClose} title={spec.title} footer={<><Button tone="quiet" onClick={onClose}>{t('Cancel', 'ยกเลิก')}</Button><Button tone={spec.danger ? 'danger' : 'primary'} type="submit" form={id} busy={busy}>{spec.submit}</Button></>}>
      <form id={id} onSubmit={submit} noValidate>
        {spec.intro && <div className="mb-4 text-dim">{spec.intro}</div>}
        <Fields fields={spec.fields} form={form} />
      </form>
    </Dialog>
  )
}
/** `const [form, open] = useFormDialog()`: render `form` once, call `open(spec)` from any button. */
export function useFormDialog(): [ReactNode, (s: FormSpec) => void] {
  const [spec, set] = useState<FormSpec | null>(null)
  return [<FormDialog key="form" spec={spec} onClose={() => set(null)} />, set]
}
