import { useEffect, useState } from 'react'
import Login from './components/Login'
import Logo from './components/Logo'
import ThemeToggle from './components/ThemeToggle'
import { btn } from './lib/ui'
import { api, type Config } from './lib/api'
import Home from './pages/Home'
import JobPage from './pages/JobPage'

const read = () => /^#\/job\/([\w-]+)$/.exec(window.location.hash)?.[1] ?? null

export default function App() {
  const [jobId, setJobId] = useState<string | null>(read)
  const [config, setConfig] = useState<Config | null>(null)
  const [offline, setOffline] = useState(false)
  const [auth, setAuth] = useState<{ required: boolean; ok: boolean } | null>(null)

  useEffect(() => {
    const on = () => setJobId(read())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  useEffect(() => { api.session().then(setAuth, () => setOffline(true)) }, [])
  useEffect(() => { if (auth?.ok) api.config().then(setConfig, () => setOffline(true)) }, [auth])

  const go = (id: string | null) => { window.location.hash = id ? `#/job/${id}` : '#/' }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="fixed inset-x-0 top-0 z-30 px-3 pt-3 sm:px-6 sm:pt-4">
        <nav className="mx-auto flex max-w-6xl items-center justify-between rounded-2xl border border-line bg-surface/95 px-4 py-2.5 backdrop-blur">
          <button type="button" onClick={() => go(null)} className="flex items-center gap-2 font-display text-xl font-bold tracking-tight"><Logo /> clipsome</button>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            {auth?.required && auth.ok && <button type="button" onClick={() => api.logout().then(() => window.location.reload())} className="px-2 text-sm text-muted hover:text-fg">Sign out</button>}
            {auth?.ok && <button type="button" className={btn.outline} onClick={() => { go(null); setTimeout(() => document.getElementById('create')?.scrollIntoView({ behavior: 'smooth' }), 50) }}>New project</button>}
          </div>
        </nav>
      </header>
      {offline && <p role="alert" className="relative z-20 mt-24 px-4 py-2 text-center text-sm text-danger">Cannot reach the backend. Start it with <code className="font-mono">python -m backend.app</code>.</p>}
      <main className="flex-1">{!auth ? null : !auth.ok ? <Login done={() => setAuth({ ...auth, ok: true })} /> : jobId ? <JobPage key={jobId} id={jobId} back={() => go(null)} canSave={config?.cloud_save ?? false} /> : <Home config={config} open={go} />}</main>
      <footer className="bg-solid px-4 py-12 text-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-end justify-between gap-6">
          <p className="flex items-center gap-3 font-display text-4xl font-bold tracking-tight"><Logo size={44} mono /> clipsome</p>
          <p className="max-w-sm text-sm leading-relaxed text-white">Video and audio are processed by your own clipsome server. Transcript text is sent to OpenRouter to pick clips. Clips you save are copied to Supabase. Use footage you have permission to use.</p>
        </div>
      </footer>
    </div>
  )
}
