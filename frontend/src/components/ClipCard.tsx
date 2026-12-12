import { Check, CloudUpload, Download, Play } from 'lucide-react'
import { useRef, useState } from 'react'
import { api, type Clip } from '../lib/api'
import SpotlightCard from './SpotlightCard'

const fmt = (s: number | null) => (s == null ? '' : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`)

export default function ClipCard({ jobId, clip, canSave }: { jobId: string; clip: Clip; canSave: boolean }) {
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(clip.saved ?? false)
  const [problem, setProblem] = useState('')
  const save = () => {
    setSaving(true); setProblem('')
    api.saveClip(jobId, clip.file).then(() => setSaved(true), (e: Error) => setProblem(e.message)).finally(() => setSaving(false))
  }
  const video = useRef<HTMLVideoElement>(null)
  const [playing, setPlaying] = useState(false)
  const toggle = () => {
    const v = video.current
    if (!v) return
    if (v.paused) { void v.play() } else v.pause()
  }
  const length = clip.start != null && clip.end != null ? Math.round(clip.end - clip.start) : null
  return (
    <SpotlightCard className="flex flex-col">
      <div className="relative aspect-[9/16] w-full overflow-hidden bg-black">
        <video ref={video} src={api.clipUrl(jobId, clip.file)} preload="metadata" playsInline loop
          onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} className="h-full w-full object-cover" controls={playing} />
        {!playing && (
          <button type="button" onClick={toggle} aria-label={`Play ${clip.title}`} className="absolute inset-0 grid place-items-center bg-black/20 transition hover:bg-black/10">
            <span className="grid h-14 w-14 place-items-center rounded-full bg-white/90 text-ink shadow-lg transition group-hover:scale-110"><Play size={22} fill="currentColor" className="ml-0.5" /></span>
          </button>
        )}
        {clip.score != null && <span className="absolute left-3 top-3 rounded-full bg-black/60 px-2.5 py-1 text-xs font-medium backdrop-blur">{clip.score}/10</span>}
      </div>
      <div className="space-y-2 p-4">
        <h3 className="line-clamp-2 text-sm font-semibold leading-snug">{clip.title || clip.file}</h3>
        {clip.reason && <p className="line-clamp-2 text-xs text-zinc-400">{clip.reason}</p>}
        <div className="flex items-center justify-between pt-1">
          <span className="text-xs text-zinc-500">{fmt(clip.start)}{length ? ` · ${length}s` : ''} · round {clip.round}</span>
          <a href={api.clipUrl(jobId, clip.file, true)} download className="inline-flex items-center gap-1.5 rounded-lg bg-white/10 px-3 py-1.5 text-xs font-medium transition hover:bg-white/20">
            <Download size={14} /> Download
          </a>
        </div>
        {canSave && (
          <button type="button" onClick={save} disabled={saving || saved} className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-accent/20 px-3 py-1.5 text-xs font-medium text-accent transition hover:bg-accent/30 disabled:opacity-60">
            {saved ? <><Check size={14} /> Saved</> : <><CloudUpload size={14} /> {saving ? 'Saving…' : 'Save'}</>}
          </button>
        )}
        {problem && <p role="alert" className="text-xs text-red-300">{problem}</p>}
      </div>
    </SpotlightCard>
  )
}
