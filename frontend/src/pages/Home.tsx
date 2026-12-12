import { AlertTriangle, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, isBusy, type Config, type Job, type Options } from '../lib/api'
import OptionsPanel from '../components/OptionsPanel'
import { DEFAULT_OPTIONS } from '../lib/options'
import Hero from '../components/Hero'
import Audience from '../components/Audience'
import SourceInput, { type Source } from '../components/SourceInput'
import { btn, card } from '../lib/ui'

const badge: Record<string, string> = {
  queued: 'bg-grey text-muted', running: 'bg-tint text-accent', ready: 'bg-ok/10 text-ok',
  cancelled: 'bg-grey text-muted', finished: 'bg-tint text-accent', failed: 'bg-danger/10 text-danger',
}

const STEPS = [
  { title: 'Add your video', text: 'Paste a link or upload a file from your computer.' },
  { title: 'Set the style', text: 'Choose length, number of clips, language, captions and watermark.' },
  { title: 'Watch and keep', text: 'Preview every clip, then save or download the ones you like.' },
]

export default function Home({ config, open }: { config: Config | null; open: (id: string) => void }) {
  const [source, setSource] = useState<Source | null>(null)
  const [options, setOptions] = useState<Options>(DEFAULT_OPTIONS)
  const [jobs, setJobs] = useState<Job[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { api.jobs().then(setJobs).catch(() => {}) }, [])

  const submit = async () => {
    if (!source) return
    setBusy(true); setError('')
    try {
      const watermark = options.watermark_text?.trim()
      // "" means no watermark; undefined means the server default
      const body = { ...options, watermark_text: options.watermark_text === '' ? '' : watermark || undefined }
      const job = source.kind === 'url' ? await api.createFromUrl(source.url, body) : await api.createFromFile(source.file, body)
      open(job.id)
    } catch (e) { setError((e as Error).message); setBusy(false) }
  }

  const remove = async (id: string) => {
    try { await api.remove(id); setJobs((j) => j.filter((x) => x.id !== id)) } catch (e) { setError((e as Error).message) }
  }

  return (
    <>
      <Hero />

      <section id="create" className="scroll-mt-24 px-4 py-24">
        <h2 className="text-center text-4xl leading-tight sm:text-6xl">Your first clips<br /><span className="text-accent">in three steps</span></h2>
        <div className="mx-auto mt-14 grid max-w-6xl gap-10 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="self-start rounded-3xl border border-accent/20 bg-tint-2 p-2 shadow-soft sm:p-3">
            <p className="flex items-center gap-1.5 px-2 pb-3 pt-1 text-sm text-muted">
              {[0, 1, 2].map((i) => <span key={i} aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-accent/40" />)}
              <span className="ml-1.5">New project</span>
            </p>
            <div className="space-y-5 rounded-2xl bg-surface p-4 sm:p-7">
              {config && !config.api_key_set && (
                <div role="alert" className="flex gap-3 rounded-xl border border-danger/30 bg-danger/5 p-3.5 text-sm text-danger">
                  <AlertTriangle size={18} className="mt-0.5 shrink-0" />
                  <p>The server has no <code className="font-mono">OPENROUTER_API_KEY</code>. Add it to <code className="font-mono">.env</code> and restart the backend.</p>
                </div>
              )}
              <SourceInput onChange={setSource} maxMb={config?.max_upload_mb ?? 4096} />
              <OptionsPanel value={options} onChange={setOptions} />
              {error && <p role="alert" className="text-sm text-danger">{error}</p>}
              <button type="button" disabled={!source || busy || (config !== null && !config.api_key_set)} onClick={submit} className={`${btn.solid} w-full !py-4 !text-base`}>
                {busy ? 'Starting…' : 'Create clips'}
              </button>
            </div>
          </div>
          <ol className="divide-y divide-line">
            {STEPS.map((x, i) => (
              <li key={x.title} className="py-7 first:pt-0">
                <p className="font-mono text-xs tracking-widest text-accent">STEP {i + 1}</p>
                <h3 className="mt-3 text-3xl">{x.title}</h3>
                <p className="mt-2 leading-relaxed text-muted">{x.text}</p>
              </li>
            ))}
          </ol>
        </div>

        {jobs.length > 0 && (
          <div className="mx-auto mt-20 max-w-6xl" aria-label="Recent projects">
            <h2 className="mb-5 text-3xl">Recent projects</h2>
            <ul className="grid gap-3 md:grid-cols-2">
              {jobs.map((j) => (
                <li key={j.id} className={`${card} flex items-center gap-2 pr-2`}>
                  <button type="button" onClick={() => open(j.id)} className="flex min-w-0 flex-1 items-center gap-3 px-4 py-4 text-left">
                    <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${badge[j.status]}`}>{j.status}</span>
                    <span className="min-w-0 flex-1 truncate text-sm">{j.source}</span>
                    <span className="shrink-0 text-xs text-muted">{j.clips.length} clip{j.clips.length === 1 ? '' : 's'}</span>
                  </button>
                  <button type="button" disabled={isBusy(j.status)} onClick={() => remove(j.id)} aria-label="Delete project"
                    className="rounded-lg p-2 text-muted transition hover:bg-danger/10 hover:text-danger disabled:opacity-30"><Trash2 size={16} /></button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <Audience />

      <section className="bg-gradient-to-b from-grey to-wash px-4 py-28 text-center">
        <h2 className="mx-auto max-w-3xl text-4xl leading-tight sm:text-6xl">Your next post is already<br /><span className="text-accent">inside your last video</span></h2>
        <button type="button" onClick={() => document.getElementById('create')?.scrollIntoView({ behavior: 'smooth' })} className={`${btn.solid} mt-9 !px-8 !py-4 !text-base`}>Find my best moments</button>
      </section>
    </>
  )
}
