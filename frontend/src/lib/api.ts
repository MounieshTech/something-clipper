export type Status = 'queued' | 'running' | 'ready' | 'finished' | 'failed' | 'cancelled'

export interface LogEntry { i: number; t: number; stage: string; message: string }
export interface Clip {
  id: string; file: string; title: string; start: number | null; end: number | null
  score: number | null; reason: string; round: number; saved?: boolean
}
export interface Job {
  id: string; source: string; status: Status; stage: string; error: string; created: number
  rounds: number; can_make_more: boolean; clips: Clip[]; log: LogEntry[]; log_size: number
  options: Record<string, unknown>
}
export interface Config {
  api_key_set: boolean; cloud_save: boolean; watermark_text: string; whisper_model: string; max_upload_mb: number
  models: { pick: string[]; review: string[]; analysis: string[] }
}
export interface FreeModel { id: string; context: number; name: string }

export type Options = Partial<{
  min_len: number; max_len: number; max_clips: number; min_score: number
  review: boolean; captions: boolean; caption_position: string
  watermark_text: string; watermark_position: string; watermark_opacity: number
  split_layout: boolean; focus: string; analysis: boolean; subtitles: string; aspect: string; language: string
}>

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body.error ?? `Request failed (${res.status})`)
  return body as T
}

const post = (url: string) => request<Job>(url, { method: 'POST' })

export interface VideoInfo { title: string; uploader: string; duration: number | null; thumbnail: string }

export const api = {
  probe: (url: string) => request<VideoInfo>('/api/probe', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url }) }),
  session: () => request<{ required: boolean; ok: boolean }>('/api/session'),
  login: (password: string) => request<void>('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password }) }),
  logout: () => request<void>('/api/logout', { method: 'POST' }),
  cancel: (id: string) => post(`/api/jobs/${id}/cancel`),
  config: () => request<Config>('/api/config'),
  models: () => request<{ models: FreeModel[] }>('/api/models'),
  jobs: () => request<Job[]>('/api/jobs'),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  createFromUrl: (url: string, options: Options, title?: string) =>
    request<Job>('/api/jobs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, options, ...(title ? { title } : {}) }),
    }),
  createFromFile: (file: File, options: Options) => {
    const form = new FormData()
    form.append('file', file)
    form.append('options', JSON.stringify(options))
    return request<Job>('/api/jobs', { method: 'POST', body: form })
  },
  more: (id: string) => post(`/api/jobs/${id}/more`),
  finish: (id: string) => post(`/api/jobs/${id}/finish`),
  remove: (id: string) => request<void>(`/api/jobs/${id}`, { method: 'DELETE' }),
  saveClip: (id: string, file: string) => request<void>(`/api/jobs/${id}/clips/${encodeURIComponent(file)}/save`, { method: 'POST' }),
  clipUrl: (id: string, file: string, download = false) =>
    `/api/jobs/${id}/clips/${encodeURIComponent(file)}${download ? '?download=1' : ''}`,
}

export const isBusy = (s: Status) => s === 'queued' || s === 'running'
