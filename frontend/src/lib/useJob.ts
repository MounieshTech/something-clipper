import { useCallback, useEffect, useRef, useState } from 'react'
import { absolute, api, isBusy, type Job } from './api'

/** Follow one job: live updates over server-sent events, with plain polling as a fallback. */
export function useJob(id: string) {
  const [job, setJob] = useState<Job | null>(null)
  const [error, setError] = useState('')
  const log = useRef<Job['log']>([])

  const apply = useCallback((next: Job) => {
    log.current = [...log.current, ...next.log].filter((e, i, all) => all.findIndex((x) => x.i === e.i) === i)
    setJob({ ...next, log: log.current })
    setError('')
  }, [])

  const refresh = useCallback(async () => {
    try { apply(await api.job(id)) } catch (e) { setError((e as Error).message) }
  }, [id, apply])

  useEffect(() => { log.current = []; setJob(null); void refresh() }, [id, refresh])

  const busy = job ? isBusy(job.status) : false
  const access = job?.access ?? ''
  useEffect(() => {
    if (!busy) return
    let poll: ReturnType<typeof setInterval> | undefined
    const source = new EventSource(absolute(`/api/jobs/${id}/events${access ? `?t=${encodeURIComponent(access)}` : ''}`))
    source.onmessage = (m) => apply(JSON.parse(m.data) as Job)
    source.onerror = () => {
      source.close()
      poll ??= setInterval(() => void refresh(), 2000)
    }
    return () => { source.close(); if (poll) clearInterval(poll) }
  }, [busy, id, access, apply, refresh])

  // when a stream ends (job reached a resting state) fetch the final picture once
  useEffect(() => { if (job && !busy) void refresh() }, [busy]) // eslint-disable-line react-hooks/exhaustive-deps

  return { job, error, refresh }
}
