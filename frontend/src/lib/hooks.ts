import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useToast } from '../ui/toast.tsx'
import { api, ApiError, isDemo } from './api.ts'

export const useGet = <T,>(path: string | null, every?: number) =>
  useQuery({
    queryKey: [isDemo() ? 'demo' : 'real', path], queryFn: () => api.get<T>(path!), enabled: path !== null, refetchInterval: every,
    placeholderData: (p) => p, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500),
  })

/** Runs a change, refreshes what is on screen, and reports the result. Returns undefined when it failed. */
export function useAct() {
  const qc = useQueryClient(), toast = useToast()
  const m = useMutation({ mutationFn: (fn: () => Promise<unknown>) => fn(), onSettled: () => qc.invalidateQueries() })
  const act = async <R,>(fn: () => Promise<R>, done?: string): Promise<R | undefined> => {
    try { const r = (await m.mutateAsync(fn)) as R; if (done) toast.ok(done); return r } catch (e) { toast.fail(e); return undefined }
  }
  return { act, busy: m.isPending }
}

/** Live updates. Every message refreshes the queries on screen, at most about three times a second. */
export function useLive() {
  const qc = useQueryClient()
  const [on, setOn] = useState(true)
  useEffect(() => {
    let ws: WebSocket | undefined, timer: ReturnType<typeof setTimeout> | undefined, retry: ReturnType<typeof setTimeout> | undefined, closed = false, wait = 1000
    const refresh = () => { timer ??= setTimeout(() => { timer = undefined; void qc.invalidateQueries() }, 350) }
    const open = () => {
      ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/live`)
      ws.onopen = () => { if (wait > 1000) refresh(); wait = 1000; setOn(true) }
      ws.onmessage = (e) => { if (JSON.parse(e.data).topic !== 'ping') refresh() }
      ws.onclose = () => { if (closed) return; setOn(false); retry = setTimeout(open, wait); wait = Math.min(wait * 2, 15000) }
    }
    open()
    return () => { closed = true; clearTimeout(timer); clearTimeout(retry); ws?.close() }
  }, [qc])
  return on
}
