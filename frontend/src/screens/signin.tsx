import { useState, type FormEvent } from 'react'
import { api } from '../lib/api.ts'
import { errorText, useLang } from '../lib/i18n.tsx'
import { Button, Segmented } from '../ui/kit.tsx'

export function SignIn({ setup, onDone }: { setup: boolean; onDone: () => void }) {
  const { t, lang, setLang } = useLang()
  const [pw, setPw] = useState(''), [again, setAgain] = useState(''), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (setup && pw.length < 10) return setErr(t('Use at least 10 characters', 'ใช้อย่างน้อย 10 ตัวอักษร'))
    if (setup && pw !== again) return setErr(t('The passwords are different', 'รหัสผ่านไม่ตรงกัน'))
    setBusy(true); setErr('')
    try { await api.post(setup ? '/auth/setup' : '/auth/login', { password: pw }); onDone() } catch (x) { setErr(errorText(x, lang)) } finally { setBusy(false) }
  }
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-6 py-12">
      <img src="/mark.svg" alt="" className="mb-6 size-12" />
      <h1 className="text-2xl font-semibold tracking-tight">Revenue OS</h1>
      <p className="mt-1.5 mb-6 text-dim">{setup
        ? t('Choose a password for this computer. It protects your accounts, money records and customers.', 'ตั้งรหัสผ่านสำหรับเครื่องนี้ เพื่อป้องกันบัญชี ข้อมูลการเงิน และข้อมูลลูกค้า')
        : t('Enter your password to continue.', 'ใส่รหัสผ่านเพื่อเข้าใช้งาน')}</p>
      <form onSubmit={submit} className="space-y-3.5">
        <div><label htmlFor="pw" className="mb-1 block font-medium">{t('Password', 'รหัสผ่าน')}</label>
          <input id="pw" type="password" className="field" autoFocus autoComplete={setup ? 'new-password' : 'current-password'} value={pw} onChange={(e) => setPw(e.target.value)} aria-invalid={!!err} aria-describedby="pw-err" /></div>
        {setup && <div><label htmlFor="pw2" className="mb-1 block font-medium">{t('Repeat password', 'ใส่รหัสผ่านอีกครั้ง')}</label>
          <input id="pw2" type="password" className="field" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} /></div>}
        <p id="pw-err" role="alert" className="min-h-5 text-bad">{err}</p>
        <Button tone="primary" type="submit" busy={busy} className="w-full" disabled={!pw}>{setup ? t('Set password and start', 'ตั้งรหัสผ่านและเริ่มใช้งาน') : t('Sign in', 'เข้าสู่ระบบ')}</Button>
      </form>
      {setup && <p className="mt-4 text-[13px] text-dim">{t('If you forget it, run “revenue-os reset-password” on this computer.', 'หากลืม ให้รันคำสั่ง “revenue-os reset-password” บนเครื่องนี้')}</p>}
      <div className="mt-8"><Segmented label={t('Language', 'ภาษา')} value={lang} onChange={setLang} items={[{ key: 'th', label: 'ไทย' }, { key: 'en', label: 'English' }]} /></div>
    </main>
  )
}
