import { AnimatePresence, motion } from 'motion/react'
import { AlertTriangle, Sparkles, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, isBusy, type Config, type Job, type Options } from '../lib/api'
import OptionsPanel from '../components/OptionsPanel'
import { DEFAULT_OPTIONS } from '../lib/options'
import ShinyText from '../components/ShinyText'
import SourceInput, { type Source } from '../components/SourceInput'
import SpotlightCard from '../components/SpotlightCard'

const badge: Record<string, string> = {
  queued: 'bg-zinc-500/20 text-zinc-300', running: 'bg-accent/20 text-accent', ready: 'bg-emerald-400/15 text-emerald-300',
  cancelled: 'bg-amber-400/15 text-amber-300', finished: 'bg-sky-400/15 text-sky-300', failed: 'bg-red-400/15 text-red-300',
}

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
    <div className="mx-auto max-w-3xl px-4 pb-24 pt-14 sm:pt-20">
      <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="text-center">
        <p className="mx-auto mb-5 inline-flex items-center gap-2 rounded-full border border-line bg-white/5 px-3.5 py-1.5 text-xs text-zinc-300">
          <Sparkles size={14} className="text-accent" /> Free AI clipper · runs on your own computer
        </p>
        <h1 className="text-balance text-4xl font-semibold tracking-tight sm:text-6xl">Turn long videos into <ShinyText>shorts</ShinyText></h1>
        <p className="mx-auto mt-5 max-w-xl text-pretty text-zinc-400">Paste a link or upload a video. It finds the best moments, centres whoever is speaking, adds captions and your watermark.</p>
      </motion.div>

      <motion.div initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }} className="mt-10">
        <SpotlightCard className="p-5 sm:p-7"><div className="space-y-5">
          {config && !config.api_key_set && (
            <div role="alert" className="flex gap-3 rounded-xl border border-amber-400/30 bg-amber-400/10 p-3.5 text-sm text-amber-200">
              <AlertTriangle size={18} className="mt-0.5 shrink-0" />
              <p>The server has no <code className="rounded bg-black/30 px-1">OPENROUTER_API_KEY</code>. Add it to <code className="rounded bg-black/30 px-1">.env</code> and restart the backend.</p>
            </div>
          )}
          <SourceInput onChange={setSource} maxMb={config?.max_upload_mb ?? 4096} />
          <OptionsPanel value={options} onChange={setOptions} />
          {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
          <button type="button" disabled={!source || busy || (config !== null && !config.api_key_set)} onClick={submit}
            className="w-full rounded-xl bg-gradient-to-r from-violet-400 to-fuchsia-400 py-3.5 text-base font-semibold text-ink shadow-lg shadow-violet-500/20 transition hover:brightness-110 active:scale-[.99] disabled:cursor-not-allowed disabled:opacity-40">
            {busy ? 'Starting…' : 'Create clips'}
          </button>
        </div></SpotlightCard>
      </motion.div>

      {jobs.length > 0 && (
        <section className="mt-14" aria-label="Recent projects">
          <h2 className="mb-4 text-sm font-medium text-zinc-400">Recent projects</h2>
          <ul className="space-y-2">
            <AnimatePresence initial={false}>
              {jobs.map((j) => (
                <motion.li key={j.id} layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, height: 0 }}
                  className="flex items-center gap-2 rounded-xl border border-line bg-white/[.03] pr-2 transition hover:bg-white/[.06]">
                  <button type="button" onClick={() => open(j.id)} className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 text-left">
                    <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs ${badge[j.status]}`}>{j.status}</span>
                    <span className="min-w-0 flex-1 truncate text-sm">{j.source}</span>
                    <span className="shrink-0 text-xs text-zinc-500">{j.clips.length} clip{j.clips.length === 1 ? '' : 's'}</span>
                  </button>
                  <button type="button" disabled={isBusy(j.status)} onClick={() => remove(j.id)} aria-label="Delete project"
                    className="rounded-lg p-2 text-zinc-500 transition hover:bg-red-400/10 hover:text-red-300 disabled:opacity-30"><Trash2 size={16} /></button>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </section>
      )}
    </div>
  )
}
