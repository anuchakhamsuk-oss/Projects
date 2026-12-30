export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

const KEY = 'ros.dataset'
let demo = localStorage.getItem(KEY) === 'demo'
export const isDemo = () => demo
export function setDemo(v: boolean) { demo = v; localStorage.setItem(KEY, v ? 'demo' : 'real') }

/** A same-origin link that keeps the selected dataset, for downloads and media. */
export const fileUrl = (path: string) => `/api${path}${demo ? `${path.includes('?') ? '&' : '?'}dataset=demo` : ''}`

function message(status: number, body: unknown): string {
  const d = (body as { detail?: unknown } | null)?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x: { loc?: unknown[]; msg?: string }) => `${x.loc?.at(-1) ?? ''}: ${x.msg ?? ''}`).join('; ')
  return `HTTP ${status}`
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { 'x-revenue-os': '1' }
  if (demo) headers['x-dataset'] = 'demo'
  let payload: BodyInit | undefined
  if (body instanceof FormData) payload = body
  else if (body !== undefined) { headers['content-type'] = 'application/json'; payload = JSON.stringify(body) }
  let r: Response
  try { r = await fetch(`/api${path}`, { method, headers, body: payload }) } catch { throw new ApiError(0, 'offline') }
  const data = await r.json().catch(() => null)
  if (!r.ok) {
    if (r.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('ros:signed-out'))
    throw new ApiError(r.status, message(r.status, data))
  }
  return data as T
}

export const api = {
  get: <T,>(p: string) => call<T>('GET', p),
  post: <T = unknown,>(p: string, b: unknown = {}) => call<T>('POST', p, b),
  patch: <T = unknown,>(p: string, b: unknown) => call<T>('PATCH', p, b),
  put: <T = unknown,>(p: string, b: unknown) => call<T>('PUT', p, b),
  del: <T = unknown,>(p: string) => call<T>('DELETE', p),
}
