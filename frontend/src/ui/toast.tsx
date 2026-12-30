import { AlertTriangle, Check, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { errorText, useLang } from '../lib/i18n.tsx'

type Item = { id: number; ok: boolean; text: string }
const Ctx = createContext<{ ok: (t: string) => void; fail: (e: unknown) => void }>({ ok: () => {}, fail: () => {} })
export const useToast = () => useContext(Ctx)
let seq = 0

export function Toasts({ children }: { children: ReactNode }) {
  const { lang, t } = useLang()
  const [items, set] = useState<Item[]>([])
  const drop = useCallback((id: number) => set((x) => x.filter((i) => i.id !== id)), [])
  const v = useMemo(() => {
    const add = (ok: boolean, text: string) => {
      const id = ++seq
      set((x) => [...x.slice(-2), { id, ok, text }])
      setTimeout(() => drop(id), ok ? 3500 : 9000)
    }
    return { ok: (s: string) => add(true, s), fail: (e: unknown) => add(false, errorText(e, lang)) }
  }, [lang, drop])
  return (
    <Ctx.Provider value={v}>
      {children}
      <div className="pointer-events-none fixed inset-x-4 bottom-4 z-[70] flex flex-col items-end gap-2" role="status" aria-live="polite">
        <AnimatePresence>
          {items.map((i) => (
            <motion.div key={i.id} layout initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}
              className="pointer-events-auto flex max-w-md items-start gap-2.5 rounded-lg border border-line-strong bg-raised px-3.5 py-2.5 shadow-xl shadow-black/40">
              {i.ok ? <Check size={16} className="mt-0.5 shrink-0 text-good" /> : <AlertTriangle size={16} className="mt-0.5 shrink-0 text-bad" />}
              <span className="break-words">{i.text}</span>
              <button onClick={() => drop(i.id)} aria-label={t('Dismiss', 'ปิด')} className="mt-0.5 text-faint hover:text-ink"><X size={15} /></button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </Ctx.Provider>
  )
}
