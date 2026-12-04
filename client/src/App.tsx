import { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Download,
  Film,
  Link2,
  Loader2,
  Scissors,
  ServerCrash,
  Upload,
} from 'lucide-react';
import {
  apiUrl,
  fetchHealth,
  fetchJobStatus,
  startUploadJob,
  startUrlJob,
  type AspectRatio,
  type HealthResponse,
  type JobResponse,
} from './api';

type InputMode = 'upload' | 'url';

const ASPECT_OPTIONS: { value: AspectRatio; label: string; hint: string }[] = [
  { value: '9:16', label: '9:16', hint: 'Shorts · Reels · TikTok' },
  { value: '1:1', label: '1:1', hint: 'Square feed' },
  { value: '16:9', label: '16:9', hint: 'Landscape' },
];

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [mode, setMode] = useState<InputMode>('upload');
  const [file, setFile] = useState<File | null>(null);
  const [videoUrl, setVideoUrl] = useState('');
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>('9:16');
  const [clipDuration, setClipDuration] = useState(20);
  const [clipCount, setClipCount] = useState(3);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [job, setJob] = useState<JobResponse | null>(null);

  useEffect(() => {
    fetchHealth()
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch(() => {
        setHealthError('Python server offline (expected on port 8000)');
      });
  }, []);

  useEffect(() => {
    if (!job || job.status === 'completed' || job.status === 'failed') {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const next = await fetchJobStatus(job.job_id);
        setJob(next);
      } catch {
        // transient poll error ignored until next tick
      }
    }, 1200);
    return () => window.clearInterval(timer);
  }, [job]);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setSubmitError(null);
    setSubmitting(true);
    try {
      const created =
        mode === 'upload'
          ? await startUploadJob({
              file: file as File,
              aspectRatio,
              clipDuration,
              clipCount,
            })
          : await startUrlJob({
              url: videoUrl,
              aspectRatio,
              clipDuration,
              clipCount,
            });
      setJob(created);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Failed to start job');
    } finally {
      setSubmitting(false);
    }
  }

  const canSubmit =
    !submitting &&
    (mode === 'upload' ? file !== null : videoUrl.trim().length >= 8);

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <header className="border-b border-zinc-800/80 bg-zinc-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-orange-500/15 text-orange-400">
              <Scissors className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight">something-clipper</h1>
              <p className="text-xs text-zinc-400">Vite + React client · FastAPI + FFmpeg server</p>
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs">
            {health ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                API online · FFmpeg {health.ffmpeg_available ? 'ready' : 'missing'}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-amber-300">
                <ServerCrash className="h-3.5 w-3.5" />
                {healthError ?? 'Checking API…'}
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-10">
        <div className="grid gap-8 lg:grid-cols-[1.15fr_0.85fr]">
          <form
            onSubmit={handleSubmit}
            className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6 shadow-xl"
          >
            <div className="mb-5 flex gap-2 rounded-xl bg-zinc-950 p-1">
              <button
                type="button"
                onClick={() => setMode('upload')}
                className={`flex flex-1 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  mode === 'upload'
                    ? 'bg-zinc-800 text-white'
                    : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                <Upload className="h-4 w-4" />
                Upload Video
              </button>
              <button
                type="button"
                onClick={() => setMode('url')}
                className={`flex flex-1 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  mode === 'url'
                    ? 'bg-zinc-800 text-white'
                    : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                <Link2 className="h-4 w-4" />
                Video URL
              </button>
            </div>

            {mode === 'upload' ? (
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-zinc-700 bg-zinc-950/60 px-4 py-10 text-center transition hover:border-orange-500/60">
                <Film className="mb-3 h-8 w-8 text-zinc-400" />
                <span className="text-sm font-medium text-zinc-200">
                  {file ? file.name : 'Choose an MP4 or MOV file'}
                </span>
                <span className="mt-1 text-xs text-zinc-500">
                  {file
                    ? `${(file.size / (1024 * 1024)).toFixed(1)} MB`
                    : 'Uploaded directly to the FastAPI server'}
                </span>
                <input
                  type="file"
                  accept="video/*"
                  className="hidden"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                />
              </label>
            ) : (
              <div>
                <label className="mb-2 block text-xs font-medium uppercase tracking-wider text-zinc-400">
                  Video URL
                </label>
                <input
                  type="url"
                  value={videoUrl}
                  onChange={(e) => setVideoUrl(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                  className="w-full rounded-xl border border-zinc-700 bg-zinc-950 px-4 py-3 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-orange-500 focus:outline-none"
                />
                {health && !health.yt_dlp_available && (
                  <p className="mt-2 text-xs text-amber-400">
                    Note: install <code>yt-dlp</code> in the server environment to enable URL downloads.
                  </p>
                )}
              </div>
            )}

            <div className="mt-6">
              <span className="mb-2 block text-xs font-medium uppercase tracking-wider text-zinc-400">
                Output Aspect Ratio
              </span>
              <div className="grid grid-cols-3 gap-2.5">
                {ASPECT_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setAspectRatio(opt.value)}
                    className={`rounded-xl border px-3 py-2.5 text-left transition ${
                      aspectRatio === opt.value
                        ? 'border-orange-500 bg-orange-500/10 text-white'
                        : 'border-zinc-800 bg-zinc-950/60 text-zinc-400 hover:border-zinc-700'
                    }`}
                  >
                    <div className="text-sm font-semibold">{opt.label}</div>
                    <div className="text-[11px] text-zinc-400">{opt.hint}</div>
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-5 grid grid-cols-2 gap-4">
              <label className="block">
                <span className="mb-1.5 block text-xs font-medium text-zinc-400">
                  Clip duration (sec)
                </span>
                <input
                  type="number"
                  min={5}
                  max={120}
                  value={clipDuration}
                  onChange={(e) => setClipDuration(Number(e.target.value) || 20)}
                  className="w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm focus:border-orange-500 focus:outline-none"
                />
              </label>

              <label className="block">
                <span className="mb-1.5 block text-xs font-medium text-zinc-400">
                  Number of clips
                </span>
                <input
                  type="number"
                  min={1}
                  max={10}
                  value={clipCount}
                  onChange={(e) => setClipCount(Number(e.target.value) || 3)}
                  className="w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm focus:border-orange-500 focus:outline-none"
                />
              </label>
            </div>

            {submitError && (
              <p className="mt-4 rounded-xl border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {submitError}
              </p>
            )}

            <button
              type="submit"
              disabled={!canSubmit}
              className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-orange-500 px-4 py-3 text-sm font-semibold text-zinc-950 transition hover:bg-orange-400 disabled:cursor-not-allowed disabled:opacity-45"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Starting job…
                </>
              ) : (
                <>
                  <Scissors className="h-4 w-4" />
                  Generate Clips
                </>
              )}
            </button>
          </form>

          <section className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-6">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400">
              Job Status & Output
            </h2>

            {!job ? (
              <div className="mt-6 rounded-xl border border-zinc-800/80 bg-zinc-950/50 p-5 text-sm text-zinc-400">
                Upload a video or paste a link to run the Python FFmpeg clipping pipeline. Generated
                clips will appear here for preview and download.
              </div>
            ) : (
              <div className="mt-4 space-y-4">
                <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-4">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium text-zinc-200">{job.stage}</span>
                    <span className="font-mono text-xs text-zinc-400">{job.progress}%</span>
                  </div>
                  <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-zinc-800">
                    <div
                      className={`h-full transition-all ${
                        job.status === 'failed' ? 'bg-red-500' : 'bg-orange-500'
                      }`}
                      style={{ width: `${job.progress}%` }}
                    />
                  </div>
                  {job.error && (
                    <p className="mt-3 text-xs text-red-400">{job.error}</p>
                  )}
                </div>

                {job.clips.length > 0 && (
                  <div className="space-y-3">
                    {job.clips.map((clip) => (
                      <div
                        key={clip.index}
                        className="rounded-xl border border-zinc-800 bg-zinc-950 p-3"
                      >
                        <video
                          controls
                          preload="metadata"
                          src={apiUrl(clip.url)}
                          className="mb-2.5 max-h-64 w-full rounded-lg bg-black"
                        />
                        <div className="flex items-center justify-between text-xs text-zinc-400">
                          <span>
                            Clip {clip.index} · {clip.start_seconds}s ({clip.duration_seconds}s ·{' '}
                            {clip.aspect_ratio})
                          </span>
                          <a
                            href={apiUrl(clip.url)}
                            download={clip.filename}
                            className="inline-flex items-center gap-1 rounded-lg bg-zinc-800 px-2.5 py-1.5 font-medium text-zinc-200 hover:bg-zinc-700"
                          >
                            <Download className="h-3.5 w-3.5" />
                            MP4
                          </a>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}

export default App;
