import { describe, expect, it } from 'vitest'
import { cronText } from '../screens/automation.tsx'
import { esc } from '../ui/chart.tsx'
import { parse, type Field } from '../ui/form.tsx'
import { startCommand } from './assistants.ts'
import { ago, baht, bahtShort, change, day, toSatang } from './format.ts'
import { errorText } from './i18n.tsx'

const en = (e: string) => e
const f = (x: Partial<Field>): Field => ({ key: 'k', label: 'K', ...x })

describe('money', () => {
  it('reads typed amounts exactly', () => {
    expect(toSatang('1,234.50')).toBe(123450)
    expect(toSatang('฿ 0.29')).toBe(29) // 0.29 * 100 is 28.999… in floating point
    expect(toSatang('1.005')).toBeNull()
    expect(toSatang('-5')).toBeNull()
    expect(toSatang('12abc')).toBeNull()
  })
  it('writes amounts', () => {
    expect(baht(123450)).toBe('฿1,235')
    expect(baht(1750)).toBe('฿17.50')
    expect(baht(-45000, { exact: true })).toBe('−฿450.00')
    expect(baht(null)).toBe('–')
    expect(bahtShort(30_000_000)).toBe('฿300k')
    expect(bahtShort(-150_000)).toBe('−฿1.5k')
  })
  it('has no percent change without a base', () => { expect(change(100, 0)).toBeNull(); expect(change(150, 100)).toBe(50) })
})

describe('dates', () => {
  it('does not shift plain dates', () => { expect(day('2026-12-01', 'en')).toBe('1 Dec') })
  it('says how long ago', () => { expect(ago('2026-12-30T10:00:00Z', 'en', Date.parse('2026-12-30T12:00:00Z'))).toBe('2 hours ago') })
})

describe('form values', () => {
  it('requires what is required', () => {
    expect(parse(f({ required: true }), '  ', en).error).toBe('Required')
    expect(parse(f({}), '', en)).toEqual({ value: undefined })
    expect(parse(f({ type: 'multi', required: true }), [], en).error).toBeTruthy()
  })
  it('converts by type', () => {
    expect(parse(f({ type: 'money' }), '1,250.50', en).value).toBe(125050)
    expect(parse(f({ type: 'lines' }), ' a \n\n b', en).value).toEqual(['a', 'b'])
    expect(parse(f({ type: 'number', min: 1, max: 5 }), '9', en).error).toBe('Must be 1 to 5')
    expect(parse(f({ type: 'select', options: [{ value: 3, label: 'x' }] }), '3', en).value).toBe(3)
  })
})

describe('schedules', () => {
  it('describes the common forms and leaves the rest as written', () => {
    expect(cronText('17 3 * * *', false)).toBe('Every day at 03:17')
    expect(cronText('52 4 * * 0', false)).toBe('Monday 04:52')
    expect(cronText('38 6,18 * * *', false)).toBe('Every day at 06:38, 18:38')
    expect(cronText('*/5 * * * *', true)).toBe('ทุก 5 นาที')
    expect(cronText('0 9 1 * *', false)).toBe('0 9 1 * *')
  })
})

describe('messages', () => {
  it('translates known errors and keeps their details', () => {
    expect(errorText(new Error('too many attempts; wait 30 seconds'), 'th')).toBe('ลองผิดหลายครั้งเกินไป รอ 30 วินาที')
    expect(errorText(new Error('lead not found'), 'en')).toBe('Lead not found')
  })
  it('escapes names shown in chart tooltips', () => { expect(esc('<img onerror=x>')).not.toContain('<') })
})

describe('assistant start commands', () => {
  const argv = ['C:\\Users\\A B\\python.exe', '-m', 'revenue_os', 'mcp', 'NAME']
  it('quotes paths with spaces and the separator', () => {
    expect(startCommand('codex', { argv, env: {} })).toBe(`codex mcp add revenue-os '--' "C:\\Users\\A B\\python.exe" -m revenue_os mcp codex`)
    expect(startCommand('claude-code', { argv, env: { REVENUE_OS_PORT: '9' } })).toContain("revenue-os -e REVENUE_OS_PORT=9 '--'")
  })
})
