export type Status = 'queued' | 'running' | 'ready' | 'finished' | 'failed'

export interface LogEntry { i: number; t: number; stage: string; message: string }
export interface Clip {
  id: string; file: string; title: string; start: number | null; end: number | null
  score: number | null; reason: string; round: number; url: string; download_url: string
}
export interface Job {
  id: string; source: string; status: Status; stage: string; error: string; created: number
  rounds: number; can_make_more: boolean; clips: Clip[]; log: LogEntry[]; log_size: number
  options: Record<string, unknown>; access: string
}
export interface Config {
  auth: boolean; supabase_url: string; supabase_anon_key: string
  api_key_set: boolean; watermark_text: string; whisper_model: string; max_upload_mb: number
  models: { pick: string[]; review: string[]; analysis: string[] }
}
export interface FreeModel { id: string; context: number; name: string }

export type Options = Partial<{
  min_len: number; max_len: number; max_clips: number; min_score: number
  review: boolean; captions: boolean; caption_position: string
  watermark_text: string; watermark_position: string; watermark_opacity: number
  split_layout: boolean; focus: string; analysis: boolean; subtitles: string; aspect: string
}>

/** Backend address: empty in dev (Vite proxies /api), the tunnel URL when the frontend is on Cloudflare Pages. */
export const API_BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

let tokenGetter: () => Promise<string | null> = async () => null
export const setTokenGetter = (fn: () => Promise<string | null>) => { tokenGetter = fn }
export const absolute = (path: string) => (/^https?:/.test(path) ? path : API_BASE + path)

async function request<T>(url: string, init: RequestInit = {}): Promise<T> {
  const token = await tokenGetter()
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const res = await fetch(absolute(url), { ...init, headers })
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => ({}))
  if (res.status === 401) window.dispatchEvent(new Event('clipsome:signed-out'))
  if (!res.ok) throw new Error(body.error ?? `Request failed (${res.status})`)
  return body as T
}

const post = (url: string) => request<Job>(url, { method: 'POST' })

export const api = {
  config: () => request<Config>('/api/config'),
  models: () => request<{ models: FreeModel[] }>('/api/models'),
  jobs: () => request<Job[]>('/api/jobs'),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  createFromUrl: (url: string, options: Options) =>
    request<Job>('/api/jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url, options }) }),
  createFromFile: (file: File, options: Options) => {
    const form = new FormData()
    form.append('file', file)
    form.append('options', JSON.stringify(options))
    return request<Job>('/api/jobs', { method: 'POST', body: form })
  },
  more: (id: string) => post(`/api/jobs/${id}/more`),
  finish: (id: string) => post(`/api/jobs/${id}/finish`),
  remove: (id: string) => request<void>(`/api/jobs/${id}`, { method: 'DELETE' }),
}

export const isBusy = (s: Status) => s === 'queued' || s === 'running'
