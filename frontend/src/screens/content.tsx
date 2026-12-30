import { Bot, CalendarPlus, CalendarRange, Clapperboard, Copy, FolderOpen, Plus, Save, Send, Upload, Wrench } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { api, fileUrl, isDemo } from '../lib/api.ts'
import { ago, day, when } from '../lib/format.ts'
import { useAct, useGet } from '../lib/hooks.ts'
import { useLabel, useLang } from '../lib/i18n.tsx'
import type { Account, AffProduct, Asset, Content, ContentOptions, Pub } from '../lib/types.ts'
import { useFormDialog, type Field } from '../ui/form.tsx'
import { Button, CopyButton, cx, Dialog, Empty, Load, Page, Panel, Segmented, Status, Table, Tabs } from '../ui/kit.tsx'
import { PLATFORM } from './accounts.tsx'

type Tab = 'work' | 'queue' | 'files'
const GAP = /(【[^】]*】)/
/** Shows script text with the places that still need a real fact standing out. */
const Marked = ({ text }: { text: string }) => <>{text.split(GAP).map((p, i) => (GAP.test(p) ? <mark key={i} className="rounded-sm bg-[#4a3706] px-1 text-warn">{p}</mark> : p))}</>

export default function ContentScreen() {
  const { t } = useLang(), [params, setParams] = useSearchParams(), tab = (params.get('tab') as Tab) || 'work', id = params.get('id')
  const [form, open] = useFormDialog(), opts = useGet<ContentOptions>('/content/options').data, aff = useGet<AffProduct[]>('/affiliate/products').data ?? [], { act, busy } = useAct(), { lang } = useLang()
  const pubs = useGet<Pub[]>('/publications?limit=300'), todo = pubs.data?.filter((p) => ['assisted_ready', 'needs_check', 'awaiting_approval'].includes(p.status)).length
  const go = (v: Record<string, string>) => setParams(v)
  const create = () => opts && open({
    title: t('New video', 'วิดีโอใหม่'), submit: t('Write the script', 'เขียนสคริปต์'), done: t('Script written', 'เขียนสคริปต์แล้ว'), initial: { target_seconds: 45, format: 'problem-solution', aspect: '9:16', language: 'th' },
    intro: t('The script uses only the facts you give. Anything missing is marked so nothing is invented.', 'สคริปต์ใช้เฉพาะข้อเท็จจริงที่คุณใส่ ส่วนที่ขาดจะถูกทำเครื่องหมายไว้ ระบบไม่แต่งข้อมูลเอง'),
    fields: [{ key: 'topic', label: t('Topic', 'หัวข้อ'), required: true }, { key: 'format', label: t('Format', 'รูปแบบ'), type: 'select', required: true, half: true, options: opts.formats.map((f) => ({ value: f.key, label: f[lang] })) }, { key: 'aspect', label: t('Shape', 'สัดส่วนภาพ'), type: 'select', required: true, half: true, options: opts.aspects.map((a) => ({ value: a, label: a })) },
      { key: 'points', label: t('Facts, one per line', 'ข้อเท็จจริง บรรทัดละหนึ่งข้อ'), type: 'lines', hint: t('Real things you know: steps, prices, numbers, your own experience.', 'สิ่งที่คุณรู้จริง เช่น ขั้นตอน ราคา ตัวเลข ประสบการณ์ตรง') }, ...briefFields(t),
      { key: 'target_seconds', label: t('Length in seconds', 'ความยาว (วินาที)'), type: 'number', min: 10, max: 900, step: 1, required: true, half: true }, { key: 'language', label: t('Language', 'ภาษา'), type: 'select', required: true, half: true, options: [{ value: 'th', label: 'ไทย' }, { value: 'en', label: 'English' }] },
      { key: 'affiliate_product_id', label: t('Affiliate product', 'สินค้าแอฟฟิลิเอต'), type: 'select', options: aff.map((p) => ({ value: p.id, label: p.name })), hint: t('Adds a commission disclosure to the script.', 'ระบบจะเพิ่มข้อความแจ้งค่าคอมมิชชันในสคริปต์') }],
    send: ({ topic, format, aspect, target_seconds, language, affiliate_product_id, ...brief }) => api.post<Content>('/content', { topic, format, aspect, target_seconds, language, affiliate_product_id, engine: affiliate_product_id ? 'affiliate' : aspect === '9:16' ? 'social' : 'youtube', brief }),
    then: (c: Content) => go({ id: String(c.id) }),
  })
  return (
    <Page title={t('Content factory', 'โรงงานคอนเทนต์')} lead={t('From idea to script, video, quality check and post.', 'จากไอเดียสู่สคริปต์ วิดีโอ การตรวจคุณภาพ และโพสต์')}
      actions={<><Button icon={CalendarRange} busy={busy} onClick={() => act(() => api.post('/jobs/run/planner.week'), t('Planning the week', 'กำลังวางแผนสัปดาห์'))}>{t('Plan the week', 'วางแผนสัปดาห์')}</Button><Button tone="primary" icon={Plus} onClick={create}>{t('New video', 'วิดีโอใหม่')}</Button></>}>
      <Tabs label={t('Content', 'คอนเทนต์')} value={tab} onChange={(k) => go(k === 'work' ? {} : { tab: k })} items={[{ key: 'work', label: t('Videos', 'วิดีโอ') }, { key: 'queue', label: t('Posting queue', 'คิวโพสต์'), count: todo }, { key: 'files', label: t('Media files', 'ไฟล์สื่อ') }]} />
      {tab === 'work' ? <Videos onOpen={(c) => go({ id: String(c) })} create={create} /> : tab === 'queue' ? <Queue pubs={pubs} /> : <Files />}
      <Dialog side open={!!id} onClose={() => go({})} title={t('Video', 'วิดีโอ')}>{id && opts && <Editor key={id} id={Number(id)} opts={opts} openOther={(n) => go({ id: String(n) })} />}</Dialog>
      {form}
    </Page>
  )
}

const briefFields = (t: (e: string, h: string) => string): Field[] => [
  { key: 'problem', label: t('Problem it solves', 'ปัญหาที่ช่วยแก้'), show: (v) => ['problem-solution', 'before-after'].includes(v.format) }, { key: 'result', label: t('Result', 'ผลลัพธ์'), show: (v) => ['tutorial', 'before-after'].includes(v.format) },
  { key: 'caution', label: t('Honest drawback', 'ข้อเสียที่ควรรู้'), show: (v) => v.format === 'review' }, { key: 'audience', label: t('Who it is for', 'เหมาะกับใคร'), half: true }, { key: 'cta', label: t('What viewers should do', 'อยากให้ผู้ชมทำอะไร'), half: true },
]

function Videos({ onOpen, create }: { onOpen: (id: number) => void; create: () => void }) {
  const { t, lang } = useLang(), [status, setStatus] = useState(''), q = useGet<{ items: Content[]; counts: Record<string, number> }>(`/content?limit=300${status && `&status=${status}`}`), opts = useGet<ContentOptions>('/content/options').data
  const label = useLabel()
  return (
    <Panel flush><div className="px-4 pb-3"><Segmented label={t('Status', 'สถานะ')} value={status} onChange={setStatus} items={['', 'idea', 'scripted', 'rendering', 'ready'].map((k) => ({ key: k, label: `${k ? label(k) : t('All', 'ทั้งหมด')}${k && q.data?.counts[k] ? ` ${q.data.counts[k]}` : ''}` }))} /></div>
      <Load q={q}>{(d) => <Table label={t('Videos', 'วิดีโอ')} rows={d.items} search={(c) => `${c.title} ${c.topic}`} onRow={(c) => onOpen(c.id)} empty={status ? undefined : <Empty title={t('No videos yet', 'ยังไม่มีวิดีโอ')} action={<Button tone="primary" icon={Plus} onClick={create}>{t('New video', 'วิดีโอใหม่')}</Button>}>{t('Start with a topic and a few facts. The planner can also fill the week from each account’s strategy.', 'เริ่มจากหัวข้อและข้อเท็จจริงไม่กี่ข้อ หรือให้ระบบวางแผนทั้งสัปดาห์จากกลยุทธ์ของแต่ละบัญชี')}</Empty>} cols={[
        { head: t('Title', 'ชื่อเรื่อง'), wrap: true, cell: (c) => c.title }, { head: t('Topic', 'หัวข้อ'), sort: (c) => c.topic, cell: (c) => <span className="text-dim">{c.topic}</span> }, { head: t('Format', 'รูปแบบ'), cell: (c) => <span className="whitespace-nowrap text-dim">{opts?.formats.find((f) => f.key === c.format)?.[lang]} · {c.aspect}</span> },
        { head: t('Status', 'สถานะ'), sort: (c) => c.status, cell: (c) => <Status code={c.status} /> }, { head: t('Quality', 'คุณภาพ'), cell: (c) => (c.quality.passed == null ? '–' : c.quality.passed ? <Status tone="good">{t('Passed', 'ผ่าน')}</Status> : <Status tone="warn">{t('Open issues', 'มีจุดต้องแก้')}</Status>) },
        { head: t('Planned for', 'วางแผนไว้'), sort: (c) => c.meta.plan?.slot ?? null, cell: (c) => (c.meta.plan ? when(c.meta.plan.slot, lang) : '–') }, { head: t('Created', 'สร้างเมื่อ'), sort: (c) => c.created_at, cell: (c) => day(c.created_at, lang) }]} />}</Load></Panel>
  )
}

function Editor({ id, opts, openOther }: { id: number; opts: ContentOptions; openOther: (id: number) => void }) {
  const { t } = useLang(), q = useGet<Content>(`/content/${id}`)
  return <Load q={q} height={400}>{(c) => c.id === id ? <EditorBody c={c} opts={opts} openOther={openOther} /> : <div className="skeleton h-96" aria-label={t('Loading', 'กำลังโหลด')} />}</Load>
}

function EditorBody({ c, opts, openOther }: { c: Content; opts: ContentOptions; openOther: (id: number) => void }) {
  const { t, lang } = useLang(), label = useLabel(), { act, busy } = useAct(), [form, open] = useFormDialog(), accs = useGet<Account[]>('/accounts').data ?? []
  const [title, setTitle] = useState(c.title), [lines, setLines] = useState(c.script), [dirty, setDirty] = useState(false)
  const sig = JSON.stringify([c.title, c.script])
  useEffect(() => { setTitle(c.title); setLines(c.script); setDirty(false) }, [sig]) // a rewrite on the server replaces the text here
  const secs = Math.round(c.script.reduce((n, x) => n + x.seconds, 0)), problems = c.quality.checks?.filter((x) => !x.ok) ?? [], locked = c.status === 'rendering'
  const save = () => act(() => api.patch(`/content/${c.id}`, { title, script: lines.map(({ kind, text }) => ({ kind, text })) }), t('Script saved', 'บันทึกสคริปต์แล้ว'))
  const facts = () => open({ title: t('Facts for this script', 'ข้อเท็จจริงของสคริปต์นี้'), submit: t('Rewrite with these facts', 'เขียนใหม่ด้วยข้อมูลนี้'), done: t('Script rewritten', 'เขียนสคริปต์ใหม่แล้ว'), intro: t('Your edits to the current script are replaced.', 'การแก้ไขในสคริปต์ปัจจุบันจะถูกแทนที่'), initial: { ...c.brief, format: c.format }, fields: [{ key: 'points', label: t('Facts, one per line', 'ข้อเท็จจริง บรรทัดละหนึ่งข้อ'), type: 'lines', required: true, rows: 6 }, ...briefFields(t).map((f) => ({ ...f, show: f.show && (() => f.show!({ format: c.format })) }))], send: (brief) => api.patch(`/content/${c.id}`, { brief }) })
  const render = async () => {
    const assets = (await api.get<Asset[]>('/assets').catch(() => [])).filter((a) => a.rights_confirmed && ['image', 'video'].includes(a.kind) && a.origin !== 'rendered')
    open({ title: t('Render video', 'เรนเดอร์วิดีโอ'), submit: t('Start rendering', 'เริ่มเรนเดอร์'), done: t('Rendering in the background', 'กำลังเรนเดอร์เบื้องหลัง'), initial: { theme: 'ink', voice: true },
      fields: [{ key: 'theme', label: t('Colours', 'ชุดสี'), type: 'select', required: true, options: opts.themes.map((x) => ({ value: x.key, label: ({ ink: t('Ink', 'หมึกเข้ม'), paper: t('Paper', 'กระดาษ'), indigo: t('Indigo', 'คราม'), clay: t('Clay', 'ดินเผา') } as Record<string, string>)[x.key] ?? x.key })) }, { key: 'background_id', label: t('Background', 'พื้นหลัง'), type: 'select', options: assets.map((a) => ({ value: a.id, label: a.filename })), hint: t('Only files whose rights you confirmed are listed.', 'แสดงเฉพาะไฟล์ที่ยืนยันสิทธิ์แล้ว') }, { key: 'voice', label: t('Read aloud with the Windows voice when one is installed', 'อ่านออกเสียงด้วยเสียงของ Windows ถ้ามีติดตั้งไว้'), type: 'check' }], send: (v) => api.post(`/content/${c.id}/render`, v) })
  }
  const publish = () => open({ title: t('Queue posts', 'ตั้งคิวโพสต์'), submit: t('Add to queue', 'เพิ่มเข้าคิว'), done: t('Added to the posting queue', 'เพิ่มเข้าคิวโพสต์แล้ว'), intro: accs.some((x) => x.can_publish && x.status === 'active') ? t('Each post waits for your approval unless the account is set to post without asking.', 'แต่ละโพสต์จะรอคุณอนุมัติ ยกเว้นบัญชีที่ตั้งให้โพสต์โดยไม่ต้องถาม') : <>{t('No account allows posting yet. Open an account and turn on “Allow posts to be queued” first.', 'ยังไม่มีบัญชีที่อนุญาตให้โพสต์ เปิดหน้าบัญชีแล้วเปิด “อนุญาตให้ตั้งคิวโพสต์” ก่อน')} <a className="text-accent underline" href="/accounts">{t('Go to accounts', 'ไปที่บัญชี')}</a></>,
    fields: [{ key: 'account_ids', label: t('Accounts', 'บัญชี'), type: 'multi', required: true, options: accs.filter((a) => a.can_publish && a.status === 'active').map((a) => ({ value: a.id, label: `${a.name} (${PLATFORM[a.platform]})` })) }, { key: 'scheduled_at', label: t('When', 'เวลา'), type: 'datetime', hint: t('Leave empty to post as soon as it is approved.', 'เว้นว่างเพื่อโพสต์ทันทีที่อนุมัติ') }], send: (v) => api.post(`/content/${c.id}/publish`, v) })
  const repurpose = () => open({ title: t('Make another version', 'ทำอีกเวอร์ชัน'), submit: t('Create version', 'สร้างเวอร์ชัน'), done: t('New version created', 'สร้างเวอร์ชันใหม่แล้ว'), initial: { aspect: c.aspect === '9:16' ? '1:1' : '9:16', target_seconds: 30 }, fields: [{ key: 'aspect', label: t('Shape', 'สัดส่วนภาพ'), type: 'select', required: true, half: true, options: opts.aspects.map((a) => ({ value: a, label: a })) }, { key: 'target_seconds', label: t('Length in seconds', 'ความยาว (วินาที)'), type: 'number', min: 10, max: 900, required: true, half: true }], send: (v) => api.post<Content>(`/content/${c.id}/repurpose`, v), then: (n: Content) => openOther(n.id) })
  const ai = async () => {
    const b = await act(() => api.get<{ prompt: string; local_ai: boolean }>(`/content/${c.id}/ai-brief`))
    if (b) open({ title: t('Draft with an AI chat', 'ร่างด้วย AI แชต'), submit: t('Use this answer', 'ใช้คำตอบนี้'), done: t('Script replaced', 'เปลี่ยนสคริปต์แล้ว'), fields: [{ key: 'text', label: t('Paste the answer here', 'วางคำตอบที่นี่'), type: 'textarea', required: true, rows: 7 }], send: (v) => api.post(`/content/${c.id}/ai-reply`, v),
      intro: <><p>{t('Optional. Copy the request into any AI chat you already use, then paste its answer back. Nothing is sent automatically.', 'ไม่บังคับ คัดลอกคำขอไปวางใน AI แชตที่คุณใช้อยู่ แล้วนำคำตอบกลับมาวาง ระบบไม่ส่งอะไรออกไปเอง')}</p><pre className="my-3 max-h-40 overflow-auto rounded-md border border-line-strong bg-ground p-3 font-mono text-[12px] whitespace-pre-wrap text-ink">{b.prompt}</pre><div className="flex gap-2"><CopyButton text={b.prompt} label={t('Copy request', 'คัดลอกคำขอ')} />{b.local_ai && <Button small icon={Bot} onClick={() => act(() => api.post(`/content/${c.id}/local-ai`), t('Drafting on this computer', 'กำลังร่างบนเครื่องนี้'))}>{t('Use the AI on this computer', 'ใช้ AI ในเครื่องนี้')}</Button>}</div></> })
  }
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3"><Status code={c.status} /><div className="flex flex-wrap gap-2">
        {opts.commands.length > 0 && !isDemo() && opts.commands.map((n) => <Button key={n} small icon={Wrench} busy={busy} onClick={() => act(() => api.post(`/content/${c.id}/tool`, { name: n }), t(`Started ${n}`, `เริ่ม ${n} แล้ว`))}>{n}</Button>)}
        <Button small icon={Bot} onClick={ai}>{t('AI draft', 'ร่างด้วย AI')}</Button><Button small icon={Copy} onClick={repurpose}>{t('Another version', 'อีกเวอร์ชัน')}</Button>
        <Button small icon={Clapperboard} disabled={locked || dirty || problems.some((p) => p.code === 'no_gaps')} onClick={render}>{t('Render', 'เรนเดอร์')}</Button><Button small tone="primary" icon={CalendarPlus} disabled={c.status !== 'ready' || !c.quality.passed} onClick={publish}>{t('Post', 'โพสต์')}</Button></div></div>
      {c.video_asset_id && <video key={c.video_asset_id} controls preload="metadata" className="max-h-80 rounded-lg border border-line bg-black" src={fileUrl(`/assets/${c.video_asset_id}/file`)} />}
      <section>
        <div className="mb-3 flex items-end gap-2"><div className="flex-1"><label htmlFor="c-title" className="mb-1 block font-medium">{t('Title', 'ชื่อเรื่อง')}</label><input id="c-title" className="field" maxLength={100} value={title} disabled={locked} onChange={(e) => { setTitle(e.target.value); setDirty(true) }} /></div></div>
        <div className="mb-2 flex items-center justify-between"><h3 className="font-semibold">{t('Script', 'สคริปต์')}</h3><span className="num text-[13px] text-dim">{t(`about ${secs} seconds`, `ราว ${secs} วินาที`)}</span></div>
        <ol className="space-y-2">{lines.map((x, i) => (
          <li key={i} className="grid gap-x-3 gap-y-1 sm:grid-cols-[104px_1fr]"><label htmlFor={`l${i}`} className="pt-2 text-[13px] text-dim">{label(x.kind)}</label>
            <div><textarea id={`l${i}`} className={cx('field resize-y', GAP.test(x.text) && '!border-warn')} rows={2} maxLength={400} value={x.text} disabled={locked} onChange={(e) => { setLines(lines.map((y, j) => (j === i ? { ...y, text: e.target.value } : y))); setDirty(true) }} />{GAP.test(x.text) && <p className="mt-1 text-[13px]"><Marked text={x.text} /></p>}</div></li>))}</ol>
        <div className="mt-3 flex flex-wrap gap-2"><Button icon={Save} busy={busy} disabled={!dirty} onClick={save}>{t('Save script', 'บันทึกสคริปต์')}</Button><Button tone="quiet" disabled={locked} onClick={facts}>{t('Change the facts', 'แก้ข้อเท็จจริง')}</Button></div>
      </section>
      <section><h3 className="mb-2 font-semibold">{t('Quality check', 'ตรวจคุณภาพ')}</h3>
        <ul className="space-y-1.5">{c.quality.checks?.map((x) => <li key={x.code}><Status tone={x.ok ? 'good' : x.blocking ? 'bad' : 'warn'}><span className="whitespace-normal">{label(x.code)}</span></Status>{x.detail && !x.ok && <p className="pl-5.5 text-[13px] text-dim">{x.detail}</p>}</li>)}</ul>
        {problems.some((p) => p.code === 'media_rights') && c.video_asset_id && <Button small className="mt-2.5" onClick={() => act(() => api.post(`/assets/${c.video_asset_id}/rights`, { confirmed: true, note: 'confirmed by owner' }), t('Rights confirmed', 'ยืนยันสิทธิ์แล้ว'))}>{t('I own or licensed everything in this video', 'ฉันเป็นเจ้าของหรือได้รับอนุญาตใช้ทุกอย่างในวิดีโอนี้')}</Button>}
      </section>
      {!!c.publications?.length && <section><h3 className="mb-2 font-semibold">{t('Posts', 'โพสต์')}</h3><ul className="divide-y divide-line rounded-lg border border-line">{c.publications.map((p) => <li key={p.id} className="flex items-center justify-between gap-3 px-3.5 py-2"><span>{p.account_name}<span className="block text-[13px] text-dim">{when(p.scheduled_at, lang)}</span></span><Status code={p.status} /></li>)}</ul></section>}
      {c.meta.platforms && <section><h3 className="mb-2 font-semibold">{t('Captions', 'แคปชัน')}</h3>{Object.entries(c.meta.platforms).map(([k, v]) => <details key={k} className="border-b border-line py-2 last:border-0"><summary className="font-medium">{PLATFORM[k]}</summary><p className="my-2 whitespace-pre-wrap text-dim">{v.caption}</p><CopyButton text={v.caption} /></details>)}</section>}
      <section className="border-t border-line pt-4"><Button small tone="danger" disabled={locked} onClick={() => open({ title: t('Archive this video?', 'เก็บวิดีโอนี้เข้าคลัง?'), submit: t('Archive', 'เก็บเข้าคลัง'), danger: true, fields: [], intro: t('It leaves the list. Posts already published are not affected.', 'วิดีโอจะหายจากรายการ โพสต์ที่เผยแพร่แล้วไม่ได้รับผลกระทบ'), send: () => api.patch(`/content/${c.id}`, { status: 'archived' }), done: t('Archived', 'เก็บเข้าคลังแล้ว') })}>{t('Archive', 'เก็บเข้าคลัง')}</Button></section>
      {form}
    </div>
  )
}

function Queue({ pubs }: { pubs: ReturnType<typeof useGet<Pub[]>> }) {
  const { t, lang } = useLang(), { act, busy } = useAct(), [form, open] = useFormDialog(), [view, setView] = useState<Pub | null>(null)
  const done = (p: Pub) => open({ title: t('Mark as published', 'บันทึกว่าโพสต์แล้ว'), submit: t('Mark as published', 'บันทึกว่าโพสต์แล้ว'), done: t('Marked as published', 'บันทึกแล้ว'), intro: `${p.content_title} → ${p.account_name}`, fields: [{ key: 'url', label: t('Link to the post', 'ลิงก์โพสต์'), type: 'url', hint: t('Lets statistics be matched to it later.', 'ช่วยให้จับคู่สถิติได้ภายหลัง') }], send: (v) => api.post(`/publications/${p.id}/published`, v) })
  return (
    <Panel flush><Load q={pubs}>{(rows) => <Table label={t('Posting queue', 'คิวโพสต์')} rows={rows} page={20} search={(p) => `${p.content_title} ${p.account_name}`} empty={<Empty title={t('Nothing is queued', 'ยังไม่มีโพสต์ในคิว')}>{t('Open a finished video and choose Post.', 'เปิดวิดีโอที่เสร็จแล้วและเลือกโพสต์')}</Empty>} cols={[
      { head: t('Post', 'โพสต์'), wrap: true, cell: (p) => <>{p.content_title}{p.error && <span className="block text-[13px] text-bad">{p.error}</span>}</> }, { head: t('Account', 'บัญชี'), sort: (p) => p.account_name, cell: (p) => <>{p.account_name}<span className="block text-[13px] text-dim">{PLATFORM[p.platform]}</span></> },
      { head: t('Status', 'สถานะ'), sort: (p) => p.status, cell: (p) => <Status code={p.status} /> }, { head: t('When', 'เวลา'), sort: (p) => p.scheduled_at, cell: (p) => <span className="whitespace-nowrap">{when(p.published_at ?? p.scheduled_at, lang)}</span> },
      { head: '', right: true, cell: (p) => <span className="inline-flex gap-1.5">{p.status === 'assisted_ready' && <Button small onClick={() => setView(p)}>{t('Open package', 'ดูไฟล์ที่เตรียมไว้')}</Button>}{['assisted_ready', 'needs_check'].includes(p.status) && <Button small icon={Send} onClick={() => done(p)}>{t('It is posted', 'โพสต์แล้ว')}</Button>}
        {['awaiting_approval', 'scheduled', 'assisted_ready', 'needs_check'].includes(p.status) && <Button small tone="quiet" busy={busy} onClick={() => act(() => api.post(`/publications/${p.id}/cancel`), t('Cancelled', 'ยกเลิกแล้ว'))}>{t('Cancel', 'ยกเลิก')}</Button>}</span> }]} />}</Load>
      <Dialog open={!!view} onClose={() => setView(null)} title={t('Ready to post by hand', 'พร้อมโพสต์เอง')}>{view && <div className="space-y-4">
        <p>{t(`Post to ${view.account_name} on ${PLATFORM[view.platform]}. Check the account name before you publish.`, `โพสต์ไปที่ ${view.account_name} บน ${PLATFORM[view.platform]} ตรวจชื่อบัญชีก่อนกดเผยแพร่`)}</p>
        <div><p className="mb-1 flex items-center gap-2 font-medium"><FolderOpen size={15} />{t('Folder with the video and caption', 'โฟลเดอร์ที่มีวิดีโอและแคปชัน')}</p><code className="block rounded-md border border-line-strong bg-ground p-2.5 font-mono text-[13px] break-all">{view.package_path}</code><div className="mt-2"><CopyButton text={view.package_path} label={t('Copy folder path', 'คัดลอกที่อยู่โฟลเดอร์')} /></div></div>
        <div><p className="mb-1 font-medium">{t('Caption', 'แคปชัน')}</p><p className="rounded-md border border-line-strong bg-ground p-2.5 whitespace-pre-wrap">{view.caption}</p><div className="mt-2"><CopyButton text={view.caption} /></div></div></div>}</Dialog>{form}</Panel>
  )
}

function Files() {
  const { t, lang } = useLang(), q = useGet<Asset[]>('/assets'), { act, busy } = useAct(), pick = useRef<HTMLInputElement>(null), kinds: Record<string, string> = { video: t('Video', 'วิดีโอ'), image: t('Image', 'รูปภาพ'), audio: t('Audio', 'เสียง'), file: t('File', 'ไฟล์') }
  const up = async (fs: FileList | null) => { for (const f of fs ?? []) { const d = new FormData(); d.append('file', f); await act(() => api.post('/assets', d), t(`${f.name} added`, `เพิ่ม ${f.name} แล้ว`)) } if (pick.current) pick.current.value = '' }
  return (
    <Panel flush title={t('Media files', 'ไฟล์สื่อ')} note={t('Videos dropped into the inbox folder also appear here within five minutes.', 'วิดีโอที่วางในโฟลเดอร์ inbox จะขึ้นที่นี่ภายในห้านาทีเช่นกัน')} actions={<><input ref={pick} type="file" multiple hidden onChange={(e) => up(e.target.files)} /><Button icon={Upload} busy={busy} onClick={() => pick.current?.click()}>{t('Add files', 'เพิ่มไฟล์')}</Button></>}>
      <Load q={q}>{(rows) => <Table label={t('Media files', 'ไฟล์สื่อ')} rows={rows} search={(a) => a.filename} empty={<Empty title={t('No files yet', 'ยังไม่มีไฟล์')} />} cols={[
        { head: t('File', 'ไฟล์'), wrap: true, cell: (a) => <a className="hover:underline" href={fileUrl(`/assets/${a.id}/file`)} target="_blank" rel="noopener">{a.filename}</a> }, { head: t('Kind', 'ชนิด'), cell: (a) => <span className="text-dim">{kinds[a.kind]}{a.width ? ` ${a.width}×${a.height}` : ''}</span> },
        { head: t('Size', 'ขนาด'), right: true, sort: (a) => a.bytes, cell: (a) => `${(a.bytes / 1e6).toFixed(1)} MB` }, { head: t('Added', 'เพิ่มเมื่อ'), sort: (a) => a.created_at, cell: (a) => ago(a.created_at, lang) },
        { head: t('Rights', 'สิทธิ์'), cell: (a) => (a.rights_confirmed ? <Status tone="good">{t('Confirmed', 'ยืนยันแล้ว')}</Status> : <Button small busy={busy} onClick={() => act(() => api.post(`/assets/${a.id}/rights`, { confirmed: true, note: 'confirmed by owner' }), t('Rights confirmed', 'ยืนยันสิทธิ์แล้ว'))}>{t('I have the rights', 'ฉันมีสิทธิ์ใช้')}</Button>) }]} />}</Load>
    </Panel>
  )
}
