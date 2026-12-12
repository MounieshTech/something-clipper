import { Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, isBusy, type Job } from '../lib/api'
import { btn, card } from '../lib/ui'

const badge: Record<string, string> = {
  queued: 'bg-grey text-muted', running: 'bg-tint text-accent', ready: 'bg-ok/10 text-ok',
  cancelled: 'bg-grey text-muted', finished: 'bg-tint text-accent', failed: 'bg-danger/10 text-danger',
}

export default function Projects({ open, create }: { open: (id: string) => void; create: () => void }) {
  const [jobs, setJobs] = useState<Job[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => { api.jobs().then(setJobs, (e: Error) => setError(e.message)) }, [])

  const remove = (id: string) => api.remove(id).then(() => setJobs((j) => j?.filter((x) => x.id !== id) ?? null), (e: Error) => setError(e.message))

  return (
    <div className="min-h-screen bg-grey px-4 pb-24 pt-32">
      <div className="mx-auto max-w-4xl">
        <h1 className="mb-8 text-4xl sm:text-5xl">Your projects</h1>
        {error && <p role="alert" className="mb-4 text-sm text-danger">{error}</p>}
        {!jobs && !error && <p className="text-muted">Loading…</p>}
        {jobs?.length === 0 && (
          <div className={`${card} p-10 text-center`}>
            <p className="mb-5 text-muted">No projects yet. Add a video to make your first clips.</p>
            <button type="button" className={btn.solid} onClick={create}>Make your first clips</button>
          </div>
        )}
        <ul className="space-y-3">
          {jobs?.map((j) => (
            <li key={j.id} className={`${card} flex items-center gap-2 pr-2`}>
              <button type="button" onClick={() => open(j.id)} className="flex min-w-0 flex-1 items-center gap-3 px-4 py-4 text-left">
                <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${badge[j.status]}`}>{j.status}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium">{j.source}</span>
                  <span className="block text-xs text-muted">{new Date(j.created * 1000).toLocaleString()}</span>
                </span>
                <span className="shrink-0 text-xs text-muted">{j.clips.length} clip{j.clips.length === 1 ? '' : 's'}</span>
              </button>
              <button type="button" disabled={isBusy(j.status)} onClick={() => remove(j.id)} aria-label="Delete project"
                className="rounded-lg p-2 text-muted transition hover:bg-danger/10 hover:text-danger disabled:opacity-30"><Trash2 size={16} /></button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
