import { AlertTriangle, ArrowLeft, Film, Loader2 } from 'lucide-react'
import { useState } from 'react'
import { api, type Config, type Options, type VideoInfo } from '../lib/api'
import { DEFAULT_OPTIONS } from '../lib/options'
import { btn, card } from '../lib/ui'
import OptionsPanel from '../components/OptionsPanel'
import SourceInput, { type Source } from '../components/SourceInput'
import Wizard from '../components/Wizard'

const length = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`

export default function Create({ config, open }: { config: Config | null; open: (id: string) => void }) {
  const [step, setStep] = useState<0 | 1>(0)
  const [source, setSource] = useState<Source | null>(null)
  const [info, setInfo] = useState<VideoInfo | null>(null)
  const [options, setOptions] = useState<Options>(DEFAULT_OPTIONS)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [unread, setUnread] = useState(false) // the link lookup failed: the user may still continue

  const pick = (s: Source | null) => { setSource(s); setInfo(null); setError(''); setUnread(false) }

  const next = async () => {
    if (!source) return
    if (source.kind === 'file') return setStep(1)
    setBusy(true); setError('')
    try { setInfo(await api.probe(source.url)); setStep(1) }
    catch (e) { setError((e as Error).message); setUnread(true) }
    finally { setBusy(false) }
  }

  const create = async () => {
    if (!source) return
    setBusy(true); setError('')
    try {
      // "" means no watermark; undefined means the server default
      const body = { ...options, watermark_text: options.watermark_text === '' ? '' : options.watermark_text?.trim() || undefined }
      const job = source.kind === 'url'
        ? await api.createFromUrl(source.url, body, info?.title)
        : await api.createFromFile(source.file, body)
      open(job.id)
    } catch (e) { setError((e as Error).message); setBusy(false) }
  }

  return (
    <div className="min-h-screen bg-grey px-4 pb-24 pt-28">
      <div className="mx-auto max-w-3xl">
        <h1 className="mb-6 text-center text-4xl sm:text-5xl">Create clips</h1>
        <Wizard current={step} />
        {config && !config.api_key_set && (
          <div role="alert" className="mb-4 flex gap-3 rounded-xl border border-danger/30 bg-danger/5 p-3.5 text-sm text-danger">
            <AlertTriangle size={18} className="mt-0.5 shrink-0" />
            <p>The server has no <code className="font-mono">OPENROUTER_API_KEY</code>. Add it to <code className="font-mono">.env</code> and restart the backend.</p>
          </div>
        )}

        {/* step 1 stays mounted so the link or file is still there after Back */}
        <form hidden={step !== 0} className={`${card} space-y-5 p-5 sm:p-7`} onSubmit={(e) => { e.preventDefault(); void next() }}>
          <h2 className="text-2xl">Which video?</h2>
          <SourceInput onChange={pick} maxMb={config?.max_upload_mb ?? 4096} />
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <div className="flex flex-wrap justify-end gap-3">
            {unread && <button type="button" className={btn.plain} onClick={() => { setError(''); setStep(1) }}>Continue anyway</button>}
            <button type="submit" className={btn.solid} disabled={!source || busy}>
              {busy && <Loader2 size={16} className="animate-spin" />}
              {source?.kind === 'file' ? 'Continue' : busy ? 'Fetching video…' : 'Fetch video'}
            </button>
          </div>
        </form>

        {step === 1 && source && (
          <div className="space-y-4">
            <div className={`${card} flex items-center gap-4 p-4`}>
              {info?.thumbnail
                ? <img src={info.thumbnail} alt="" referrerPolicy="no-referrer" className="aspect-video w-32 shrink-0 rounded-lg object-cover sm:w-44" />
                : <span className="grid aspect-video w-24 shrink-0 place-items-center rounded-lg bg-tint text-accent"><Film size={24} /></span>}
              <div className="min-w-0">
                <p className="line-clamp-2 break-all text-sm font-medium">{source.kind === 'file' ? source.file.name : info?.title ?? source.url}</p>
                <p className="mt-1 text-xs text-muted">
                  {source.kind === 'file' ? `${(source.file.size / 1024 / 1024).toFixed(1)} MB` : [info?.uploader, info?.duration ? length(info.duration) : ''].filter(Boolean).join(', ')}
                </p>
              </div>
            </div>
            <div className={`${card} space-y-5 p-4 sm:p-6`}>
              <h2 className="text-2xl">How should the clips look?</h2>
              <OptionsPanel value={options} onChange={setOptions} />
              {error && <p role="alert" className="text-sm text-danger">{error}</p>}
              <div className="flex flex-wrap justify-between gap-3">
                <button type="button" className={btn.plain} onClick={() => { setStep(0); setError('') }} disabled={busy}><ArrowLeft size={16} /> Back</button>
                <button type="button" className={btn.solid} onClick={create} disabled={busy || (config !== null && !config.api_key_set)}>
                  {busy && <Loader2 size={16} className="animate-spin" />}{busy ? (source.kind === 'file' ? 'Uploading…' : 'Starting…') : 'Create clips'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
