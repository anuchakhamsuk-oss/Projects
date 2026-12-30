import { Link2, Plus, RefreshCw, Unlink, Upload } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { api, isDemo } from '../lib/api.ts'
import { ago, baht, hours, num, today } from '../lib/format.ts'
import { useAct, useGet } from '../lib/hooks.ts'
import { useLabel, useLang } from '../lib/i18n.tsx'
import type { Account, ContentOptions, Platform } from '../lib/types.ts'
import { Fields, useForm, useFormDialog, type Field } from '../ui/form.tsx'
import { ImportDialog } from '../ui/import.tsx'
import { Button, Dialog, Empty, Facts, Load, Page, Panel, Segmented, Stat, Stats, Status, Switch, Table } from '../ui/kit.tsx'

export const PLATFORM: Record<string, string> = { youtube: 'YouTube', facebook: 'Facebook', instagram: 'Instagram', pinterest: 'Pinterest', tiktok: 'TikTok', linkedin: 'LinkedIn', shopee: 'Shopee' }

export default function Accounts() {
  const { t, lang } = useLang(), label = useLabel(), q = useGet<Account[]>('/accounts?days=30'), platforms = useGet<Platform[]>('/platforms').data ?? []
  const [filter, setFilter] = useState(''), [imp, setImp] = useState(false), [form, open] = useFormDialog(), [params, setParams] = useSearchParams(), { act, busy } = useAct()
  const picked = q.data?.find((a) => String(a.id) === params.get('id'))
  const add = () => open({
    title: t('Add an account', 'เพิ่มบัญชี'), submit: t('Add account', 'เพิ่มบัญชี'), done: t('Account added', 'เพิ่มบัญชีแล้ว'),
    intro: t('Accounts are told apart by the ID the platform gives them, so ten channels under one email stay separate.', 'ระบบแยกบัญชีด้วยรหัสที่แพลตฟอร์มออกให้ จึงมีสิบช่องในอีเมลเดียวได้โดยไม่ปนกัน'),
    fields: [
      { key: 'platform', label: t('Platform', 'แพลตฟอร์ม'), type: 'select', required: true, options: platforms.map((p) => ({ value: p.key, label: p.name })) },
      { key: 'platform_account_id', label: t('Platform ID', 'รหัสบัญชีบนแพลตฟอร์ม'), required: true, hint: t('YouTube: the Channel ID starting with UC. Facebook: the Page ID. TikTok: the username. Shopee: the shop ID.', 'YouTube: Channel ID ที่ขึ้นต้นด้วย UC · Facebook: Page ID · TikTok: ชื่อผู้ใช้ · Shopee: รหัสร้าน') },
      { key: 'name', label: t('Name', 'ชื่อ'), required: true }, { key: 'niche', label: t('Niche', 'หมวดเนื้อหา'), half: true },
      { key: 'language', label: t('Language', 'ภาษา'), type: 'select', required: true, half: true, options: [{ value: 'th', label: 'ไทย' }, { value: 'en', label: 'English' }] }, { key: 'owner_email', label: t('Login email', 'อีเมลที่ใช้เข้าสู่ระบบ'), type: 'email', hint: t('A note for you. Never sent anywhere.', 'เป็นโน้ตสำหรับคุณเท่านั้น ไม่ส่งออกไปไหน') },
    ], send: (v) => api.post<Account>('/accounts', v), then: (a) => setParams({ id: String(a.id) }),
  })
  return (
    <Page title={t('Accounts', 'บัญชีทั้งหมด')} lead={t('Every channel, page and shop, with its health, permissions and what it earns.', 'ทุกช่อง เพจ และร้านค้า พร้อมสุขภาพ สิทธิ์ และรายได้')}
      actions={<><Button icon={RefreshCw} busy={busy} onClick={() => act(() => api.post('/jobs/run/accounts.health'), t('Health check started', 'เริ่มตรวจสุขภาพแล้ว'))}>{t('Check health', 'ตรวจสุขภาพ')}</Button><Button icon={Upload} onClick={() => setImp(true)}>{t('Import', 'นำเข้า')}</Button><Button tone="primary" icon={Plus} onClick={add}>{t('Add account', 'เพิ่มบัญชี')}</Button></>}>
      <Load q={q} height={360}>{(rows) => {
        const used = [...new Set(rows.map((r) => r.platform))]
        return !rows.length ? (
          <Panel flush><Empty title={t('Bring in the accounts you already have', 'นำบัญชีที่มีอยู่แล้วเข้ามา')} action={<><Button tone="primary" icon={Upload} onClick={() => setImp(true)}>{t('Import from CSV', 'นำเข้าจาก CSV')}</Button><Button icon={Plus} onClick={add}>{t('Add one by hand', 'เพิ่มทีละบัญชี')}</Button></>}>
            {t('List your channels, pages and shops in one file with their platform IDs. You can connect them for automatic posting later, or post by hand with prepared files.', 'รวมช่อง เพจ และร้านค้าพร้อมรหัสไว้ในไฟล์เดียว แล้วค่อยเชื่อมต่อเพื่อโพสต์อัตโนมัติภายหลัง หรือโพสต์เองจากไฟล์ที่ระบบเตรียมให้')}</Empty></Panel>
        ) : (<>
          <Stats>
            <Stat label={t('Accounts', 'บัญชี')} value={rows.length} hint={t(`${rows.filter((r) => r.mode === 'api').length} connected`, `เชื่อมต่อแล้ว ${rows.filter((r) => r.mode === 'api').length}`)} />
            <Stat label={t('Need attention', 'ควรดูแล')} value={rows.filter((r) => ['attention', 'broken'].includes(r.health)).length} />
            <Stat label={t('Followers', 'ผู้ติดตาม')} value={num(rows.reduce((n, r) => n + (r.followers ?? 0), 0))} />
            <Stat label={t('Posts, 30 days', 'โพสต์ 30 วัน')} value={num(rows.reduce((n, r) => n + r.published, 0))} />
          </Stats>
          <Panel flush title={t('All accounts', 'บัญชีทั้งหมด')} actions={used.length > 1 && <Segmented label={t('Platform', 'แพลตฟอร์ม')} value={filter} onChange={setFilter} items={[{ key: '', label: t('All', 'ทั้งหมด') }, ...used.map((p) => ({ key: p, label: PLATFORM[p] }))]} />}>
            <Table label={t('Accounts', 'บัญชี')} rows={rows.filter((r) => !filter || r.platform === filter)} search={(r) => `${r.name} ${r.niche} ${r.platform}`} onRow={(r) => setParams({ id: String(r.id) })} cols={[
              { head: t('Account', 'บัญชี'), sort: (r) => r.name, cell: (r) => <><span className="block font-medium">{r.name}</span><span className="text-[13px] text-dim">{PLATFORM[r.platform]}{r.niche && ` · ${r.niche}`}</span></> },
              { head: t('Health', 'สุขภาพ'), sort: (r) => r.health, cell: (r) => <Status code={r.status === 'paused' ? 'paused' : r.health} /> },
              { head: t('Posting', 'การโพสต์'), cell: (r) => <span className="text-dim">{!r.can_publish ? t('Off', 'ปิด') : r.mode !== 'api' ? t('By hand', 'โพสต์เอง') : r.auto_publish ? t('Automatic', 'อัตโนมัติ') : t('With approval', 'รออนุมัติก่อน')}</span> },
              { head: t('Followers', 'ผู้ติดตาม'), right: true, sort: (r) => r.followers, cell: (r) => <>{num(r.followers)}{r.follower_change != null && r.follower_change !== 0 && <span className={`block text-[13px] ${r.follower_change > 0 ? 'text-good' : 'text-bad'}`}>{r.follower_change > 0 ? '+' : ''}{num(r.follower_change)}</span>}</> },
              { head: t('Views', 'ยอดวิว'), right: true, sort: (r) => r.views, cell: (r) => num(r.views) }, { head: t('Posts', 'โพสต์'), right: true, sort: (r) => r.published, cell: (r) => r.published },
              { head: t('Profit', 'กำไร'), right: true, sort: (r) => r.profit, cell: (r) => baht(r.profit) },
              { head: t('Profit per hour', 'กำไรต่อชั่วโมง'), right: true, sort: (r) => r.profit_per_hour, cell: (r) => (r.profit_per_hour == null ? '–' : <>{baht(r.profit_per_hour)}<span className="block text-[13px] text-dim">{t(`rank ${r.rank}`, `อันดับ ${r.rank}`)}</span></>) },
            ]} />
          </Panel></>)
      }}</Load>
      <Dialog side open={!!picked} onClose={() => setParams({})} title={picked?.name ?? ''}>{picked && <Detail key={picked.id} a={picked} label={label} lang={lang} />}</Dialog>
      {form}<ImportDialog open={imp} onClose={() => setImp(false)} kind="accounts" />
    </Page>
  )
}

function Detail({ a, label, lang }: { a: Account; label: (c: string) => string; lang: 'th' | 'en' }) {
  const { t } = useLang(), { act, busy } = useAct(), opts = useGet<ContentOptions>('/content/options').data, [form, open] = useFormDialog()
  const patch = (v: object, msg?: string) => act(() => api.patch(`/accounts/${a.id}`, v), msg)
  const connect = async () => { const r = await act(() => api.post<{ url: string }>(`/accounts/${a.id}/connect`)); if (r) window.open(r.url, '_blank', 'noopener') }
  const metric = () => open({
    title: t(`Add statistics for ${a.name}`, `กรอกสถิติของ ${a.name}`), submit: t('Save', 'บันทึก'), done: t('Statistics saved', 'บันทึกสถิติแล้ว'), initial: { day: today() }, intro: t('Copy these from the platform’s own statistics page. Views are for that day only.', 'คัดลอกจากหน้าสถิติของแพลตฟอร์ม ยอดวิวนับเฉพาะวันนั้น'),
    fields: [{ key: 'day', label: t('Date', 'วันที่'), type: 'date', required: true }, ...([['followers', t('Followers', 'ผู้ติดตาม')], ['views', t('Views that day', 'ยอดวิววันนั้น')], ['engagements', t('Likes, comments, shares', 'ไลก์ คอมเมนต์ แชร์')], ['ctr_pct', t('Click rate %', 'อัตราคลิก %')], ['avg_view_pct', t('Average watched %', 'ดูเฉลี่ย %')], ['watch_minutes', t('Watch minutes', 'นาทีที่รับชม')]] as const).map(([key, l]) => ({ key, label: l, type: 'number' as const, min: 0, half: true }))],
    send: (v) => api.post(`/accounts/${a.id}/metrics`, v),
  })
  const remove = () => open({ title: t(`Archive ${a.name}?`, `เก็บ ${a.name} เข้าคลัง?`), submit: t('Archive account', 'เก็บเข้าคลัง'), danger: true, fields: [], intro: t('It disappears from lists and nothing more is planned or posted for it. Its history is kept.', 'บัญชีจะไม่แสดงในรายการ และจะไม่มีการวางแผนหรือโพสต์อีก ประวัติเดิมยังอยู่'), send: () => api.patch(`/accounts/${a.id}`, { status: 'archived' }), done: t('Archived', 'เก็บเข้าคลังแล้ว') })
  return (
    <div className="space-y-6">
      <Facts items={[[t('Platform', 'แพลตฟอร์ม'), PLATFORM[a.platform]], [t('Platform ID', 'รหัสบัญชี'), <span className="font-mono text-[13px]">{a.platform_account_id}</span>], [t('Login email', 'อีเมล'), a.owner_email], [t('Identity checked', 'ยืนยันตัวตนล่าสุด'), a.verified_at ? ago(a.verified_at, lang) : t('Never', 'ยังไม่เคย')],
        [t('30 days', '30 วัน'), `${baht(a.profit)} · ${hours(a.minutes, lang)}`], [t('Share of work', 'สัดส่วนงาน'), `${a.allocation}×`]]} />
      <section><h3 className="mb-2 font-semibold">{t('Health', 'สุขภาพ')}</h3><Status code={a.health} />
        {a.health_detail.connection && a.health_detail.connection !== 'ok' && <p className="mt-1.5 text-bad">{a.health_detail.connection}</p>}
        {!!a.health_detail.issues?.length && <ul className="mt-1.5 list-disc pl-5 text-dim">{a.health_detail.issues.map((i) => <li key={i}>{label(i)}</li>)}</ul>}
        <div className="mt-3"><Button small icon={Plus} onClick={metric}>{t('Add statistics', 'กรอกสถิติ')}</Button></div>
      </section>
      <section><h3 className="mb-2 font-semibold">{t('Connection', 'การเชื่อมต่อ')}</h3>
        {a.mode === 'api' ? <div className="flex flex-wrap items-center gap-3"><Status tone="good">{t('Connected', 'เชื่อมต่อแล้ว')}</Status><Button small icon={Unlink} busy={busy} onClick={() => act(() => api.post(`/accounts/${a.id}/disconnect`), t('Disconnected. The saved login was deleted.', 'ยกเลิกการเชื่อมต่อและลบข้อมูลเข้าสู่ระบบแล้ว'))}>{t('Disconnect', 'ยกเลิกการเชื่อมต่อ')}</Button></div>
          : a.can_connect ? <><p className="text-dim">{a.can_api_publish ? t('Connect to post and read statistics through the platform’s official API. You sign in on their page; the password is never seen here.', 'เชื่อมต่อเพื่อโพสต์และอ่านสถิติผ่าน API ทางการ คุณเข้าสู่ระบบบนหน้าของแพลตฟอร์มเอง ระบบนี้ไม่เห็นรหัสผ่าน') : t('Connect to read statistics. Posts are prepared for you to publish by hand.', 'เชื่อมต่อเพื่ออ่านสถิติ ส่วนโพสต์ระบบจะเตรียมไฟล์ให้คุณโพสต์เอง')}</p>
            <div className="mt-2.5"><Button icon={Link2} busy={busy} disabled={isDemo()} onClick={connect}>{t('Connect', 'เชื่อมต่อ')}</Button></div></>
            : <p className="text-dim">{t('This platform does not offer open posting access to small apps, so Revenue OS prepares the file and caption, and you publish them yourself.', 'แพลตฟอร์มนี้ไม่เปิดให้แอปขนาดเล็กโพสต์ได้เสรี ระบบจึงเตรียมไฟล์และแคปชันให้ แล้วคุณโพสต์เอง')}</p>}
      </section>
      <section><h3 className="mb-2 font-semibold">{t('Permissions', 'สิทธิ์')}</h3>
        <ul className="divide-y divide-line rounded-lg border border-line">
          {([['can_read', t('Read statistics', 'อ่านสถิติ'), '', false], ['can_publish', t('Allow posts to be queued', 'อนุญาตให้ตั้งคิวโพสต์'), t('Each post still waits for your approval.', 'ทุกโพสต์ยังรอคุณอนุมัติ'), false],
            ['auto_publish', t('Post without asking', 'โพสต์โดยไม่ต้องถาม'), a.mode === 'api' ? t('Approved content goes out at its scheduled time.', 'คอนเทนต์ที่ผ่านการตรวจจะโพสต์ตามเวลาที่ตั้งไว้') : t('Needs a connected account.', 'ต้องเชื่อมต่อบัญชีก่อน'), a.mode !== 'api']] as const).map(([k, name, note, off]) => (
            <li key={k} className="flex items-center justify-between gap-4 px-3.5 py-2.5"><span>{name}{note && <span className="block text-[13px] text-dim">{note}</span>}</span><Switch label={name} checked={a[k]} disabled={off || busy} onChange={(v) => patch({ [k]: v })} /></li>))}
        </ul>
      </section>
      {opts && <StrategyForm a={a} opts={opts} lang={lang} save={(v) => patch({ strategy: v }, t('Strategy saved', 'บันทึกกลยุทธ์แล้ว'))} busy={busy} />}
      <section className="flex flex-wrap gap-2 border-t border-line pt-4">
        <Button small onClick={() => patch({ status: a.status === 'paused' ? 'active' : 'paused' })}>{a.status === 'paused' ? t('Use again', 'กลับมาใช้งาน') : t('Pause account', 'พักบัญชี')}</Button><Button small tone="danger" onClick={remove}>{t('Archive', 'เก็บเข้าคลัง')}</Button>
      </section>
      {form}
    </div>
  )
}

function StrategyForm({ a, opts, lang, save, busy }: { a: Account; opts: ContentOptions; lang: 'th' | 'en'; save: (v: object) => void; busy: boolean }) {
  const { t } = useLang(), s = a.strategy
  const fields: Field[] = [
    { key: 'topics', label: t('Topics, one per line', 'หัวข้อ บรรทัดละหนึ่งหัวข้อ'), type: 'lines', rows: 3 }, { key: 'formats', label: t('Formats', 'รูปแบบ'), type: 'multi', options: opts.formats.map((f) => ({ value: f.key, label: f[lang] })) },
    { key: 'hours', label: t('Posting hours', 'เวลาโพสต์'), half: true, required: true, hint: t('24-hour, separated by commas: 12, 19', 'แบบ 24 ชม. คั่นด้วยจุลภาค เช่น 12, 19') }, { key: 'weekly_target', label: t('Posts per week', 'โพสต์ต่อสัปดาห์'), type: 'number', min: 0, max: 50, step: 1, half: true, required: true },
    { key: 'audience', label: t('Audience', 'กลุ่มผู้ชม') }, ...(a.platform === 'pinterest' ? [{ key: 'board_id', label: 'Pinterest board ID' }] : []),
  ]
  const form = useForm(fields, { ...s, hours: s.posting_hours.join(', ') })
  const submit = () => { const v = form.read(); if (!v) return; const { hours: h, ...rest } = v; save({ ...rest, posting_hours: String(h).split(/[,\s]+/).map(Number).filter((x) => Number.isInteger(x) && x >= 0 && x < 24) }) }
  const weights = Object.entries({ ...s.topic_weights, ...s.format_weights }).filter(([, w]) => w !== 1)
  return (
    <section><h3 className="mb-2 font-semibold">{t('Content strategy', 'กลยุทธ์คอนเทนต์')}</h3><p className="mb-3 text-dim">{t('The weekly planner follows this. The decision engine may adjust hours and topic mix within limits, and logs each change.', 'ระบบวางแผนรายสัปดาห์จะทำตามนี้ ตัวช่วยตัดสินใจอาจปรับเวลาและสัดส่วนหัวข้อในขอบเขตที่กำหนด และบันทึกทุกครั้ง')}</p>
      <Fields fields={fields} form={form} />
      {weights.length > 0 && <p className="mt-3 text-[13px] text-dim">{t('Learned weights: ', 'น้ำหนักที่เรียนรู้: ')}{weights.map(([k, w]) => `${opts.formats.find((f) => f.key === k)?.[lang] ?? k} ${w}×`).join(' · ')}</p>}
      <div className="mt-3"><Button busy={busy} onClick={submit}>{t('Save strategy', 'บันทึกกลยุทธ์')}</Button></div></section>
  )
}
