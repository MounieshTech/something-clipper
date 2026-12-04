import { clearAccessToken, getAccessToken } from './auth';

export type AspectRatio = '9:16' | '1:1' | '16:9';
export type FramingMode = 'center' | 'blur-bg' | 'top-bias' | 'custom';
export type SubtitleStyle = 'pills' | 'classic' | 'yellow' | 'dark';
export type JobStatus = 'queued' | 'probing' | 'processing' | 'completed' | 'failed';

export interface UserRead {
  id: string;
  email: string;
  is_active: boolean;
  is_superuser: boolean;
  is_verified: boolean;
  full_name: string | null;
  avatar_url: string | null;
}

export interface AuthProvidersResponse {
  google_enabled: boolean;
  google_configured: boolean;
  dev_login_enabled: boolean;
  dev_user_email: string | null;
}

export interface HealthResponse {
  status: string;
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  yt_dlp_available: boolean;
  database_ready: boolean;
}

export interface AppConfigResponse {
  max_upload_mb: number;
  ffmpeg_available: boolean;
  yt_dlp_available: boolean;
  google_oauth_configured: boolean;
  dev_login_enabled: boolean;
}

export interface EstimateResponse {
  source_duration: number | null;
  estimated_clips: number;
  note: string;
}

export interface ClipRead {
  index: number;
  title: string;
  hook_text: string | null;
  virality_score: number;
  filename: string;
  url: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number;
  aspect_ratio: AspectRatio;
  framing_mode: FramingMode;
  crop_x_ratio: number;
  has_subtitles: boolean;
  subtitle_style: SubtitleStyle;
  version: number;
}

export interface JobRead {
  job_id: string;
  title: string;
  source_type: string;
  source_filename: string | null;
  source_url: string | null;
  source_duration: number | null;
  aspect_ratio: AspectRatio;
  clip_duration: number;
  clip_count: number;
  status: JobStatus;
  stage: string;
  progress: number;
  error: string | null;
  created_at: string;
  clips: ClipRead[];
}

export interface TranscriptResponse {
  job_id: string;
  clip_index: number;
  text: string;
  words: { word: string; start: number; end: number }[];
}

export interface ScenesResponse {
  job_id: string;
  clip_index: number;
  scenes: number[];
}

export interface UserKeysRead {
  has_gemini_key: boolean;
  gemini_key_preview: string | null;
  has_elevenlabs_key: boolean;
  elevenlabs_key_preview: string | null;
  has_fal_key: boolean;
  fal_key_preview: string | null;
}

export interface StudioTitlesResponse {
  titles: string[];
  description: string;
  tags: string[];
  source: 'gemini' | 'heuristic';
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

export function apiUrl(path: string): string {
  if (path.startsWith('http://') || path.startsWith('https://')) {
    return path;
  }
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE}${normalized}`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getAccessToken();
  const headers = new Headers(init.headers);
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(apiUrl(path), { ...init, headers });

  if (response.status === 401) {
    clearAccessToken();
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = (await response.json()) as { detail?: string };
      if (typeof data.detail === 'string' && data.detail) {
        message = data.detail;
      }
    } catch {
      // ignore non-json body
    }
    throw new Error(message);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const queryKeys = {
  health: ['health'] as const,
  config: ['config'] as const,
  authProviders: ['auth', 'providers'] as const,
  me: ['auth', 'me'] as const,
  jobs: ['jobs'] as const,
  job: (jobId: string) => ['jobs', jobId] as const,
  transcript: (jobId: string, clipIndex: number) => ['clips', jobId, clipIndex, 'transcript'] as const,
  scenes: (jobId: string, clipIndex: number) => ['clips', jobId, clipIndex, 'scenes'] as const,
  userKeys: ['settings', 'keys'] as const,
};

export const api = {
  health: () => request<HealthResponse>('/api/health'),
  config: () => request<AppConfigResponse>('/api/config'),
  authProviders: () => request<AuthProvidersResponse>('/api/auth/providers'),
  googleAuthorizeUrl: () => request<{ authorization_url: string }>('/api/auth/google/authorize'),
  googleCallback: (queryString: string) =>
    request<{ access_token: string; token_type: string }>(`/api/auth/google/callback${queryString}`),
  devLogin: (payload?: { email?: string; full_name?: string }) =>
    request<{ access_token: string; token_type: string }>('/api/auth/dev-login', {
      method: 'POST',
      body: JSON.stringify(payload ?? {}),
    }),
  logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
  me: () => request<UserRead>('/api/users/me'),
  estimate: (payload: { url?: string; seconds?: number; clip_duration: number; clip_count: number }) =>
    request<EstimateResponse>('/api/process/estimate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  uploadJob: (params: {
    file: File;
    title?: string;
    aspectRatio: AspectRatio;
    clipDuration: number;
    clipCount: number;
  }) => {
    const form = new FormData();
    form.append('file', params.file);
    if (params.title) form.append('title', params.title);
    form.append('aspect_ratio', params.aspectRatio);
    form.append('clip_duration', String(params.clipDuration));
    form.append('clip_count', String(params.clipCount));
    return request<JobRead>('/api/jobs/upload', { method: 'POST', body: form });
  },
  urlJob: (params: {
    url: string;
    title?: string;
    aspectRatio: AspectRatio;
    clipDuration: number;
    clipCount: number;
  }) =>
    request<JobRead>('/api/jobs/url', {
      method: 'POST',
      body: JSON.stringify({
        url: params.url,
        title: params.title,
        aspect_ratio: params.aspectRatio,
        clip_duration: params.clipDuration,
        clip_count: params.clipCount,
      }),
    }),
  listJobs: () => request<JobRead[]>('/api/jobs'),
  getJob: (jobId: string) => request<JobRead>(`/api/jobs/${jobId}`),
  deleteJob: (jobId: string) => request<void>(`/api/jobs/${jobId}`, { method: 'DELETE' }),
  downloadAllBlob: async (jobId: string): Promise<Blob> => {
    const token = getAccessToken();
    const resp = await fetch(apiUrl(`/api/jobs/${jobId}/download-all`), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error('Failed to export ZIP archive');
    return resp.blob();
  },
  clipTranscript: (jobId: string, clipIndex: number) =>
    request<TranscriptResponse>(`/api/clips/${jobId}/${clipIndex}/transcript`),
  clipScenes: (jobId: string, clipIndex: number) =>
    request<ScenesResponse>(`/api/clips/${jobId}/${clipIndex}/scenes`),
  rerenderClip: (jobId: string, clipIndex: number, startSeconds: number, endSeconds: number) =>
    request<ClipRead>(`/api/clips/${jobId}/${clipIndex}/rerender`, {
      method: 'POST',
      body: JSON.stringify({ start_seconds: startSeconds, end_seconds: endSeconds }),
    }),
  reframeClip: (
    jobId: string,
    clipIndex: number,
    payload: { aspect_ratio: AspectRatio; framing_mode: FramingMode; crop_x_ratio: number },
  ) =>
    request<ClipRead>(`/api/clips/${jobId}/${clipIndex}/reframe`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  applySubtitles: (
    jobId: string,
    clipIndex: number,
    payload: { style: SubtitleStyle; text_override?: string },
  ) =>
    request<ClipRead>(`/api/clips/${jobId}/${clipIndex}/subtitle`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  removeSubtitles: (jobId: string, clipIndex: number) =>
    request<ClipRead>(`/api/clips/${jobId}/${clipIndex}/subtitle`, { method: 'DELETE' }),
  applyHook: (jobId: string, clipIndex: number, hookText: string) =>
    request<ClipRead>(`/api/clips/${jobId}/${clipIndex}/hook`, {
      method: 'POST',
      body: JSON.stringify({ hook_text: hookText }),
    }),
  getUserKeys: () => request<UserKeysRead>('/api/settings/keys'),
  updateUserKeys: (payload: {
    gemini_api_key?: string;
    elevenlabs_api_key?: string;
    fal_api_key?: string;
  }) =>
    request<UserKeysRead>('/api/settings/keys', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  generateStudioTitles: (payload: {
    job_id?: string;
    topic?: string;
    tone: 'engaging' | 'educational' | 'bold';
  }) =>
    request<StudioTitlesResponse>('/api/studio/titles', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
