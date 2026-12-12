import { Check, CloudUpload, Download, Play } from 'lucide-react'
import { useRef, useState } from 'react'
import { api, type Clip } from '../lib/api'
import { btn, card } from '../lib/ui'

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
    <div className={`${card} flex h-full flex-col p-2`}>
      <div className="relative aspect-[9/16] w-full overflow-hidden rounded-xl bg-black">
        <video ref={video} src={api.clipUrl(jobId, clip.file)} preload="metadata" playsInline loop
          onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} className="h-full w-full object-cover" controls={playing} />
        {!playing && (
          <button type="button" onClick={toggle} aria-label={`Play ${clip.title}`} className="absolute inset-0 grid place-items-center bg-black/20 transition hover:bg-black/10">
            <span className="grid h-14 w-14 place-items-center rounded-full bg-white/90 text-solid shadow-lg"><Play size={22} fill="currentColor" className="ml-0.5" /></span>
          </button>
        )}
        {clip.score != null && <span className="absolute left-3 top-3 rounded-full bg-black/70 px-2.5 py-1 text-xs font-medium text-white">{clip.score}/10</span>}
      </div>
      <div className="flex flex-1 flex-col gap-2 p-2 pt-3">
        <h3 className="line-clamp-2 text-sm font-semibold leading-snug">{clip.title || clip.file}</h3>
        {clip.reason && <p className="line-clamp-2 text-xs text-muted">{clip.reason}</p>}
        <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-1">
          <span className="text-xs text-muted">{fmt(clip.start)}{length ? ` · ${length}s` : ''} · round {clip.round}</span>
          <a href={api.clipUrl(jobId, clip.file, true)} download={clip.file} className={`${btn.plain} !px-3 !py-1.5 !text-xs`}>
            <Download size={14} /> Download
          </a>
        </div>
        {canSave && (
          <button type="button" onClick={save} disabled={saving || saved} className={`${btn.solid} w-full !px-3 !py-2 !text-xs`}>
            {saved ? <><Check size={14} /> Saved</> : <><CloudUpload size={14} /> {saving ? 'Saving…' : 'Save'}</>}
          </button>
        )}
        {problem && <p role="alert" className="text-xs text-danger">{problem}</p>}
      </div>
    </div>
  )
}
