import { Plus } from 'lucide-react'
import { api, isDemo } from '../lib/api.ts'
import { useAct, useGet } from '../lib/hooks.ts'
import { useT } from '../lib/i18n.tsx'
import { startCommand, type Start } from '../lib/assistants.ts'
import { useFormDialog } from '../ui/form.tsx'
import { Button, CopyButton, Load, Panel, Status, Table } from '../ui/kit.tsx'

type Data = Start & { items: { name: string; level: 'read' | 'work'; added: string }[] }

/** AI assistants on this computer that may use Revenue OS through MCP. */
export function Assistants() {
  const t = useT(), q = useGet<Data>('/settings/assistants'), [form, open] = useFormDialog(), { act, busy } = useAct()
  const add = () => open({
    title: t('Connect an AI assistant', 'เชื่อมต่อผู้ช่วย AI'), submit: t('Connect', 'เชื่อมต่อ'), done: t('Connected. Run the command shown to finish.', 'เพิ่มแล้ว รันคำสั่งที่แสดงเพื่อเริ่มใช้'), initial: { name: 'claude-code', level: 'work' },
    fields: [
      { key: 'name', label: t('Assistant', 'ผู้ช่วย'), type: 'select', required: true, options: [{ value: 'claude-code', label: 'Claude Code' }, { value: 'codex', label: 'ChatGPT / Codex' }, { value: 'grok', label: 'Grok Build' }, { value: 'other', label: t('Another MCP app', 'แอป MCP อื่น') }] },
      { key: 'level', label: t('What it may do', 'สิ่งที่ทำได้'), type: 'select', required: true, options: [{ value: 'work', label: t('Read, draft, render and ask you to approve posts', 'อ่าน ร่างงาน เรนเดอร์ และขออนุมัติโพสต์') }, { value: 'read', label: t('Read only', 'อ่านอย่างเดียว') }],
        hint: t('What it reads, including income, customer business names and scripts, is sent to the company that runs it. Phone numbers and emails are never included.', 'ข้อมูลที่ผู้ช่วยอ่าน เช่น รายได้ ชื่อธุรกิจลูกค้า และสคริปต์ จะถูกส่งไปยังบริษัทเจ้าของ AI นั้น โดยไม่มีเบอร์โทรและอีเมล') },
      { key: 'password', label: t('Your password', 'รหัสผ่านของคุณ'), type: 'password', required: true },
    ], send: (v) => api.put('/settings/assistants', v),
  })
  return (<Panel flush title={t('AI assistants', 'ผู้ช่วย AI')} note={t('Let Claude Code, ChatGPT or Grok on this computer help with the work. They cannot approve, post, spend money or change settings.', 'ให้ Claude Code, ChatGPT หรือ Grok ในเครื่องนี้ช่วยงานได้ โดยอนุมัติ โพสต์ ใช้เงิน หรือเปลี่ยนการตั้งค่าเองไม่ได้')} actions={<Button icon={Plus} disabled={isDemo()} onClick={add}>{t('Connect assistant', 'เชื่อมต่อผู้ช่วย')}</Button>}>
    <Load q={q}>{(d) => <Table label={t('AI assistants', 'ผู้ช่วย AI')} rows={d.items.map((x) => ({ ...x, id: x.name }))} empty={<p className="px-4 pb-4 text-dim">{t('No assistant is connected.', 'ยังไม่มีผู้ช่วยที่เชื่อมต่อ')}</p>} cols={[
      { head: t('Assistant', 'ผู้ช่วย'), cell: (x) => x.name },
      { head: t('Access', 'สิทธิ์'), cell: (x) => <Status tone="plain">{x.level === 'work' ? t('Can draft and ask', 'ร่างงานและขออนุมัติ') : t('Read only', 'อ่านอย่างเดียว')}</Status> },
      { head: t('Run once in PowerShell', 'รันครั้งเดียวใน PowerShell'), wrap: true, cell: (x) => <span className="flex flex-wrap items-center gap-2"><code className="font-mono text-[12px] break-all">{startCommand(x.name, d)}</code><CopyButton text={startCommand(x.name, d)} /></span> },
      { head: '', right: true, cell: (x) => <Button small tone="quiet" busy={busy} onClick={() => void act(() => api.del(`/settings/assistants/${x.name}`), t('Assistant removed', 'ลบผู้ช่วยแล้ว'))}>{t('Remove', 'ลบ')}</Button> },
    ]} />}</Load>{form}</Panel>)
}
