import { Clapperboard } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import Aurora from './components/Aurora'
import { api, type Config } from './lib/api'
import { initAuth, useSession } from './lib/auth'
import Login from './pages/Login'
import Home from './pages/Home'
import JobPage from './pages/JobPage'

const read = () => /^#\/job\/([\w-]+)$/.exec(window.location.hash)?.[1] ?? null

export default function App() {
  const [jobId, setJobId] = useState<string | null>(read)
  const [config, setConfig] = useState<Config | null>(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    const on = () => setJobId(read())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  useEffect(() => { api.config().then(setConfig).catch(() => setOffline(true)) }, [])
  const supabase = useMemo(() => (config ? initAuth(config) : null), [config])
  const { session, ready } = useSession(supabase)
  const needLogin = Boolean(config?.auth) && ready && !session
  useEffect(() => {
    const out = () => { void supabase?.auth.signOut() }
    window.addEventListener('clipsome:signed-out', out)
    return () => window.removeEventListener('clipsome:signed-out', out)
  }, [supabase])

  const go = (id: string | null) => { window.location.hash = id ? `#/job/${id}` : '#/' }

  return (
    <>
      <Aurora />
      <header className="sticky top-0 z-20 border-b border-line bg-ink/60 backdrop-blur-xl">
        <nav className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <button type="button" onClick={() => go(null)} className="flex items-center gap-2.5 font-semibold">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-violet-400 to-fuchsia-400 text-ink"><Clapperboard size={17} /></span>
            clipsome
          </button>
          {session && supabase ? (
            <button type="button" onClick={() => void supabase.auth.signOut()} className="rounded-full border border-line bg-white/5 px-3 py-1 text-xs text-zinc-300 transition hover:bg-white/10">Sign out</button>
          ) : (
            <span className="rounded-full border border-line bg-white/5 px-3 py-1 text-xs text-zinc-400">100% free · CPU only</span>
          )}
        </nav>
      </header>
      {offline && <p role="alert" className="bg-red-500/15 px-4 py-2 text-center text-sm text-red-200">Cannot reach the backend. Start it with <code>python -m backend.app</code>.</p>}
      <main>{!config || (config.auth && !ready) ? null : needLogin && supabase ? <Login supabase={supabase} /> : jobId ? <JobPage key={jobId} id={jobId} back={() => go(null)} /> : <Home config={config} open={go} />}</main>
    </>
  )
}
