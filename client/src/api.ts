export type AspectRatio = '9:16' | '1:1' | '16:9';
export type JobStatus = 'queued' | 'probing' | 'processing' | 'completed' | 'failed';

export interface ClipOutput {
  index: number;
  filename: string;
  url: string;
  start_seconds: number;
  duration_seconds: number;
  aspect_ratio: AspectRatio;
}

export interface JobResponse {
  job_id: string;
  status: JobStatus;
  stage: string;
  progress: number;
  aspect_ratio: AspectRatio;
  source_duration: number | null;
  clips: ClipOutput[];
  error: string | null;
}

export interface HealthResponse {
  status: string;
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  yt_dlp_available: boolean;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

export function apiUrl(path: string): string {
  if (path.startsWith('http://') || path.startsWith('https://')) {
    return path;
  }
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE}${normalized}`;
}

async function parseJsonOrThrow<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = (await response.json()) as { detail?: string };
      if (data.detail) message = data.detail;
    } catch {
      // keep status message
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch(apiUrl('/api/health'));
  return parseJsonOrThrow<HealthResponse>(response);
}

export async function startUploadJob(params: {
  file: File;
  aspectRatio: AspectRatio;
  clipDuration: number;
  clipCount: number;
}): Promise<JobResponse> {
  const form = new FormData();
  form.append('file', params.file);
  form.append('aspect_ratio', params.aspectRatio);
  form.append('clip_duration', String(params.clipDuration));
  form.append('clip_count', String(params.clipCount));

  const response = await fetch(apiUrl('/api/jobs/upload'), {
    method: 'POST',
    body: form,
  });
  return parseJsonOrThrow<JobResponse>(response);
}

export async function startUrlJob(params: {
  url: string;
  aspectRatio: AspectRatio;
  clipDuration: number;
  clipCount: number;
}): Promise<JobResponse> {
  const response = await fetch(apiUrl('/api/jobs/url'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      url: params.url,
      aspect_ratio: params.aspectRatio,
      clip_duration: params.clipDuration,
      clip_count: params.clipCount,
    }),
  });
  return parseJsonOrThrow<JobResponse>(response);
}

export async function fetchJobStatus(jobId: string): Promise<JobResponse> {
  const response = await fetch(apiUrl(`/api/jobs/${jobId}`));
  return parseJsonOrThrow<JobResponse>(response);
}
