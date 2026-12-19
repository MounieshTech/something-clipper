import { AnimatePresence, motion } from 'motion/react'
import { AlertTriangle, ArrowLeft, CheckCircle2, Film, Plus, Sparkles, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, isBusy } from '../lib/api'
import { useJob } from '../lib/useJob'
import Wizard from '../components/Wizard'
import ClipCard from '../components/ClipCard'
import LogPanel from '../components/LogPanel'
import NumberTicker from '../components/NumberTicker'
import { btn, card } from '../lib/ui'
import Stepper, { type Step } from '../components/Stepper'

const STEPS: Step[] = [
  { key: 'download', label: 'Get video', hint: 'Download or open' },
  { key: 'transcribe', label: 'Transcribe', hint: 'Speech to text' },
  { key: 'analyze', label: 'Understand', hint: 'Topics and hooks' },
  { key: 'plan', label: 'Pick moments', hint: 'Choose and review' },
  { key: 'render', label: 'Make clips', hint: 'Frame, caption, render' },
]

export default function JobPage({ id, back, canSave }: { id: string; back: () => void; canSave: boolean }) {
  const { job, error, refresh } = useJob(id)
  const [working, setWorking] = useState(false)
  const [actionError, setActionError] = useState('')
  const [confirmCleanup, setConfirmCleanup] = useState(false)

  useEffect(() => {
    if (!confirmCleanup) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape' && !working) setConfirmCleanup(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [confirmCleanup, working])

  if (!job) {
    return (
      <div className="mx-auto max-w-3xl px-4 pt-32 text-center text-muted">
        {error ? <><p role="alert" className="text-danger">{error}</p><button className="mt-4 underline" onClick={back}>Back</button></> : 'Loading…'}
      </div>
    )
  }

  const finished = job.status === 'ready' || job.status === 'finished'
  const index = Math.max(0, STEPS.findIndex((s) => s.key === job.log.findLast((e) => STEPS.some((x) => x.key === e.stage))?.stage))
  const act = async (fn: () => Promise<unknown>) => {
    setWorking(true); setActionError('')
    try { await fn(); await refresh() } catch (e) { setActionError((e as Error).message) } finally { setWorking(false) }
  }

  return (
    <div className="min-h-screen bg-grey px-4 pb-24 pt-28"><div className="mx-auto max-w-6xl">
      <Wizard current={2} />
      <button type="button" onClick={back} className="mb-6 inline-flex items-center gap-2 text-sm text-muted transition hover:text-fg"><ArrowLeft size={16} /> New project</button>
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-semibold sm:text-3xl">{job.source}</h1>
          <p className="mt-1 text-sm text-muted">
            {job.status === 'queued' && 'Waiting for its turn…'}
            {job.status === 'running' && 'Working. You can leave this page open or come back later.'}
            {job.status === 'ready' && `Round ${job.rounds} done. Make more clips, or finish to clean up.`}
            {job.status === 'finished' && 'Finished. Only your clips are kept.'}
            {job.status === 'failed' && 'Something went wrong.'}
            {job.status === 'cancelled' && 'Cancelled.'}
            {' '}Clips requested per round: {typeof job.options.max_clips === 'number' ? job.options.max_clips : 'automatic'}.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-2xl border border-line bg-grey px-4 py-2.5">
          <Film size={18} className="text-accent" /><NumberTicker value={job.clips.length} className="text-2xl font-semibold tabular-nums" />
          <span className="text-sm text-muted">clips</span>
        </div>
      </div>

      {isBusy(job.status) && job.stage !== 'cleanup' && (
        <div className="mb-4 flex items-center justify-end gap-3">
          {actionError && <p role="alert" className="text-sm text-danger">{actionError}</p>}
          <button type="button" disabled={working} onClick={() => act(() => api.cancel(id))} className="inline-flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 px-4 py-2 text-sm text-danger transition hover:bg-danger/20 disabled:opacity-50"><XCircle size={16} /> Cancel job</button>
        </div>
      )}

      <div className={`${card} mb-6 p-4 sm:p-6`}>
        <Stepper steps={STEPS} current={index} failed={job.status === 'failed'} done={finished} />
      </div>

      {job.status === 'failed' && (
        <div role="alert" className="mb-6 flex gap-3 rounded-2xl border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
          <XCircle size={18} className="mt-0.5 shrink-0" /><p className="break-words">{job.error || 'The job failed.'}</p>
        </div>
      )}

      {job.status === 'ready' && (
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mb-8 flex flex-wrap items-center gap-3 rounded-2xl border border-accent/30 bg-accent/10 p-4">
          <Sparkles size={18} className="text-accent" />
          <p className="mr-auto text-sm">{job.clips.length ? 'Want more clips from this video?' : 'No clips this round.'}</p>
          {job.can_make_more
            ? <button disabled={working} onClick={() => act(() => api.more(id))} className={btn.solid}><Plus size={16} /> Create more</button>
            : <span className="text-xs text-muted">More rounds are unavailable after a server restart.</span>}
          <button disabled={working} onClick={() => setConfirmCleanup(true)} className={btn.plain}><CheckCircle2 size={16} /> I'm done, clean up</button>
          {actionError && <p role="alert" className="basis-full text-sm text-danger">{actionError}</p>}
        </motion.div>
      )}

      {job.clips.length > 0 && (
        <section aria-label="Clips" className="mb-8 grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4">
          <AnimatePresence>
            {job.clips.map((c, i) => (
              <motion.div key={c.id} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 8) * 0.05 }}>
                <ClipCard jobId={job.id} clip={c} canSave={canSave} />
              </motion.div>
            ))}
          </AnimatePresence>
        </section>
      )}

      <LogPanel log={job.log} />

      <AnimatePresence>
        {confirmCleanup && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={() => { if (!working) setConfirmCleanup(false) }}
            className="fixed inset-0 z-50 grid place-items-center bg-black/55 p-4 backdrop-blur-xs">
            <motion.div role="dialog" aria-modal="true" aria-labelledby="cleanup-dialog-title"
              initial={{ opacity: 0, scale: 0.96, y: 8 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: 0.96, y: 8 }}
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-md rounded-2xl border border-line bg-surface p-6 shadow-soft">
              <div className="flex items-start gap-3">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-danger/10 text-danger">
                  <AlertTriangle size={20} />
                </span>
                <div>
                  <h2 id="cleanup-dialog-title" className="text-lg font-semibold">Clean up project?</h2>
                  <p className="mt-1.5 text-sm leading-relaxed text-muted">
                    Videos will be wiped out. Make sure you have downloaded the necessary videos before continuing.
                  </p>
                </div>
              </div>
              <div className="mt-6 flex flex-wrap justify-end gap-2">
                <button type="button" disabled={working} onClick={() => setConfirmCleanup(false)} className={btn.plain}>
                  Cancel
                </button>
                <button type="button" disabled={working}
                  onClick={() => { setConfirmCleanup(false); void act(() => api.finish(id)) }}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-danger/30 bg-danger/10 px-4 py-2 text-sm font-medium text-danger transition hover:bg-danger/20 disabled:opacity-50">
                  <CheckCircle2 size={16} /> Clean up
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div></div>
  )
}
