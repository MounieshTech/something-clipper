import { useEffect, useState } from 'react'
import Login from './components/Login'
import Logo from './components/Logo'
import ThemeToggle from './components/ThemeToggle'
import { btn } from './lib/ui'
import { api, type Config } from './lib/api'
import Create from './pages/Create'
import Home from './pages/Home'
import Projects from './pages/Projects'
import JobPage from './pages/JobPage'

const read = () => window.location.hash.replace(/^#\/?/, '') // '', 'login', 'projects' or 'job/<id>'

export default function App() {
  const [route, setRoute] = useState(read)
  const [config, setConfig] = useState<Config | null>(null)
  const [offline, setOffline] = useState(false)
  const [auth, setAuth] = useState<{ required: boolean; ok: boolean } | null>(null)

  useEffect(() => {
    const on = () => { setRoute(read()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  useEffect(() => { api.session().then(setAuth, () => setOffline(true)) }, [])
  useEffect(() => { if (auth?.ok) api.config().then(setConfig, () => setOffline(true)) }, [auth])

  const go = (path: string) => { window.location.hash = `#/${path}` }
  const open = (id: string) => go(`job/${id}`)
  const signedIn = auth?.ok ?? false
  const jobId = /^job\/([\w-]+)$/.exec(route)?.[1]
  const create = () => go('create')
  const needsLogin = !signedIn && (route === 'login' || route === 'projects' || route === 'create' || jobId !== undefined)

  let page = null
  if (needsLogin) page = <Login done={() => { setAuth({ required: true, ok: true }); if (route === 'login') go('') }} />
  else if (auth && jobId) page = <JobPage key={jobId} id={jobId} back={create} canSave={config?.cloud_save ?? false} />
  else if (auth && route === 'projects') page = <Projects open={open} create={create} />
  else if (auth && route === 'create') page = <Create config={config} open={open} />
  else if (auth) page = <Home create={create} />

  return (
    <div className="flex min-h-screen flex-col">
      <header className="fixed inset-x-0 top-0 z-30 px-3 pt-3 sm:px-6 sm:pt-4">
        <nav className="mx-auto flex max-w-6xl items-center justify-between rounded-2xl border border-line bg-surface/95 px-4 py-2.5 backdrop-blur">
          <button type="button" onClick={() => go('')} className="flex items-center gap-2 font-display text-xl font-bold tracking-tight"><Logo /> <span className="max-[520px]:sr-only">clipsome</span></button>
          <div className="flex items-center gap-1 sm:gap-2">
            <ThemeToggle />
            {signedIn && <a href="#/projects" aria-current={route === 'projects' ? 'page' : undefined} className="rounded-xl px-2 py-2 text-sm font-medium text-muted sm:px-3 hover:bg-tint hover:text-fg aria-[current=page]:text-accent">Projects</a>}
            {signedIn && auth?.required && <button type="button" onClick={() => api.logout().then(() => { go(''); window.location.reload() })} className="whitespace-nowrap px-1 text-sm text-muted hover:text-fg sm:px-2">Sign out</button>}
            {auth && !signedIn && <button type="button" className={btn.outline} onClick={() => go('login')}>Sign in</button>}
            {auth && <button type="button" className={`${btn.solid} whitespace-nowrap !px-3 !py-2 sm:!px-4`} onClick={create}>Create<span className="max-sm:sr-only"> clips</span></button>}
          </div>
        </nav>
      </header>
      {offline && <p role="alert" className="relative z-20 mt-24 px-4 py-2 text-center text-sm text-danger">Cannot reach the backend. Start it with <code className="font-mono">python -m backend.app</code>.</p>}
      <main className="flex-1">{page}</main>
      <footer className="bg-solid px-4 py-12 text-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-end justify-between gap-6">
          <p className="flex items-center gap-3 font-display text-4xl font-bold tracking-tight"><Logo size={44} mono /> clipsome</p>
          <p className="max-w-sm text-sm leading-relaxed text-white">Video and audio are processed by your own clipsome server. Transcript text is sent to OpenRouter to pick clips. Clips you save are copied to Supabase. Use footage you have permission to use.</p>
        </div>
      </footer>
    </div>
  )
}
