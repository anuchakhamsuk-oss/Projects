import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { lazy, Suspense, useEffect, type ComponentType } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { useGet } from './lib/hooks.ts'
import { I18n } from './lib/i18n.tsx'
import { Load } from './ui/kit.tsx'
import { Shell } from './ui/shell.tsx'
import { SignIn } from './screens/signin.tsx'
import { Toasts } from './ui/toast.tsx'

const page = (f: () => Promise<{ default: ComponentType }>) => { const C = lazy(f); return <C /> }
const ROUTES = {
  '/': page(() => import('./screens/overview.tsx')), '/revenue': page(() => import('./screens/revenue.tsx')), '/finance': page(() => import('./screens/finance.tsx')),
  '/accounts': page(() => import('./screens/accounts.tsx')), '/growth': page(() => import('./screens/growth.tsx')), '/content': page(() => import('./screens/content.tsx')),
  '/research': page(() => import('./screens/research.tsx')), '/radar': page(() => import('./screens/radar.tsx')), '/crm': page(() => import('./screens/crm.tsx')),
  '/products': page(() => import('./screens/products.tsx')), '/automation': page(() => import('./screens/automation.tsx')), '/tasks': page(() => import('./screens/tasks.tsx')),
  '/decisions': page(() => import('./screens/decisions.tsx')), '/experiments': page(() => import('./screens/experiments.tsx')), '/health': page(() => import('./screens/health.tsx')),
  '/settings': page(() => import('./screens/settings.tsx')),
}

function Gate() {
  const q = useGet<{ configured: boolean; signed_in: boolean }>('/auth/state')
  const { refetch } = q
  useEffect(() => { const f = () => void refetch(); window.addEventListener('ros:signed-out', f); return () => window.removeEventListener('ros:signed-out', f) }, [refetch])
  return (
    <Load q={q} height={0}>
      {(s) => s.signed_in ? (
        <BrowserRouter>
          <Shell>
            <Suspense fallback={<div className="p-8"><div className="skeleton h-64" /></div>}>
              <Routes>{Object.entries(ROUTES).map(([p, el]) => <Route key={p} path={p} element={el} />)}<Route path="*" element={<Navigate to="/" replace />} /></Routes>
            </Suspense>
          </Shell>
        </BrowserRouter>
      ) : <SignIn setup={!s.configured} onDone={() => void refetch()} />}
    </Load>
  )
}

const client = new QueryClient({ defaultOptions: { queries: { staleTime: 5000, refetchOnWindowFocus: true } } })
export function App() {
  return <QueryClientProvider client={client}><MotionConfig reducedMotion="user"><I18n><Toasts><Gate /></Toasts></I18n></MotionConfig></QueryClientProvider>
}
