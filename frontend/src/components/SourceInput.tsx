import { Link2, Upload, X } from 'lucide-react'
import { useRef, useState } from 'react'
import clsx from 'clsx'
import { Segmented, inputClass } from './controls'

export type Source = { kind: 'url'; url: string } | { kind: 'file'; file: File }

export default function SourceInput({ onChange, maxMb }: { onChange: (s: Source | null) => void; maxMb: number }) {
  const [mode, setMode] = useState<'url' | 'file'>('url')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [over, setOver] = useState(false)
  const [problem, setProblem] = useState('')
  const input = useRef<HTMLInputElement>(null)

  const pick = (f: File | undefined) => {
    if (!f) return
    if (!f.type.startsWith('video/') && !/\.(mp4|mov|mkv|webm|avi|m4v)$/i.test(f.name)) return setProblem('That does not look like a video file.')
    if (f.size > maxMb * 1024 * 1024) return setProblem(`Files over ${maxMb} MB are not accepted.`)
    setProblem(''); setFile(f); onChange({ kind: 'file', file: f })
  }

  return (
    <div className="space-y-4">
      <Segmented label="Source" value={mode} onChange={(m) => { setMode(m); setProblem(''); onChange(m === 'url' ? (url ? { kind: 'url', url } : null) : file ? { kind: 'file', file } : null) }}
        options={[{ value: 'url', label: 'Video link' }, { value: 'file', label: 'Upload file' }]} />
      {mode === 'url' ? (
        <div className="relative">
          <Link2 size={18} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
          <input className={clsx(inputClass, 'py-3.5 pl-11 text-base')} placeholder="Paste a YouTube or any video link" value={url} inputMode="url" aria-label="Video link"
            onChange={(e) => { setUrl(e.target.value); onChange(e.target.value.trim() ? { kind: 'url', url: e.target.value.trim() } : null) }} />
        </div>
      ) : file ? (
        <div className="flex items-center justify-between rounded-xl border border-line bg-grey px-4 py-3.5">
          <div className="min-w-0"><p className="truncate text-sm">{file.name}</p><p className="text-xs text-muted">{(file.size / 1024 / 1024).toFixed(1)} MB</p></div>
          <button type="button" aria-label="Remove file" className="rounded-lg p-1.5 text-muted hover:bg-tint hover:text-fg" onClick={() => { setFile(null); onChange(null) }}><X size={18} /></button>
        </div>
      ) : (
        <button type="button" onClick={() => input.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]) }}
          className={clsx('flex w-full flex-col items-center gap-2 rounded-xl border border-dashed px-4 py-9 text-muted transition', over ? 'border-accent bg-accent/10 text-white' : 'border-line hover:border-accent hover:text-fg')}>
          <Upload size={24} /><span className="text-sm">Drop a video here, or click to choose</span><span className="text-xs text-muted">mp4, mov, mkv, webm · up to {maxMb} MB</span>
        </button>
      )}
      <input ref={input} type="file" accept="video/*" hidden onChange={(e) => pick(e.target.files?.[0])} />
      {problem && <p role="alert" className="text-sm text-danger">{problem}</p>}
    </div>
  )
}
