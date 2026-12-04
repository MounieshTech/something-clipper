import { useEffect, useState } from 'react';
import { Link } from '@tanstack/react-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Archive,
  Download,
  Film,
  Link2,
  Loader2,
  Pencil,
  Scissors,
  Sparkles,
  Upload,
} from 'lucide-react';

import { ClipEditorDialog } from '@/components/clips/ClipEditorDialog';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Progress } from '@/components/ui/progress';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
  api,
  apiUrl,
  queryKeys,
  type AspectRatio,
  type ClipRead,
  type JobRead,
} from '@/lib/api';
import { useCurrentUser } from '@/lib/useAuth';

const ASPECT_OPTIONS: { value: AspectRatio; label: string; hint: string }[] = [
  { value: '9:16', label: '9:16', hint: 'Shorts · Reels' },
  { value: '1:1', label: '1:1', hint: 'Square Feed' },
  { value: '16:9', label: '16:9', hint: 'Landscape' },
];

export function GeneratorPage() {
  const queryClient = useQueryClient();
  const { isSignedIn } = useCurrentUser();

  const [sourceTab, setSourceTab] = useState<'upload' | 'url'>('upload');
  const [title, setTitle] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [fileSeconds, setFileSeconds] = useState<number | undefined>(undefined);
  const [videoUrl, setVideoUrl] = useState('');
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>('9:16');
  const [clipDuration, setClipDuration] = useState(20);
  const [clipCount, setClipCount] = useState(3);

  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [editingClip, setEditingClip] = useState<ClipRead | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const configQuery = useQuery({
    queryKey: queryKeys.config,
    queryFn: api.config,
  });

  const estimateQuery = useQuery({
    queryKey: ['estimate', sourceTab, videoUrl, fileSeconds, clipDuration, clipCount],
    queryFn: () =>
      api.estimate({
        url: sourceTab === 'url' ? videoUrl : undefined,
        seconds: sourceTab === 'upload' ? fileSeconds : undefined,
        clip_duration: clipDuration,
        clip_count: clipCount,
      }),
    enabled:
      isSignedIn &&
      ((sourceTab === 'upload' && fileSeconds !== undefined) ||
        (sourceTab === 'url' && videoUrl.trim().length >= 8)),
  });

  const activeJobQuery = useQuery({
    queryKey: queryKeys.job(activeJobId ?? ''),
    queryFn: () => api.getJob(activeJobId!),
    enabled: Boolean(activeJobId) && isSignedIn,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === 'completed' || status === 'failed' ? false : 1200;
    },
  });

  useEffect(() => {
    if (!file) return;
    const video = document.createElement('video');
    video.preload = 'metadata';
    const objUrl = URL.createObjectURL(file);
    video.src = objUrl;
    video.onloadedmetadata = () => {
      if (Number.isFinite(video.duration) && video.duration > 0) {
        setFileSeconds(Math.round(video.duration));
      }
      URL.revokeObjectURL(objUrl);
    };
    video.onerror = () => URL.revokeObjectURL(objUrl);
  }, [file]);

  const createJobMutation = useMutation({
    mutationFn: async (): Promise<JobRead> => {
      if (sourceTab === 'upload') {
        if (!file) throw new Error('Please choose a video file first.');
        return api.uploadJob({
          file,
          title: title.trim() || undefined,
          aspectRatio,
          clipDuration,
          clipCount,
        });
      }
      return api.urlJob({
        url: videoUrl.trim(),
        title: title.trim() || undefined,
        aspectRatio,
        clipDuration,
        clipCount,
      });
    },
    onSuccess: (created) => {
      setSubmitError(null);
      setActiveJobId(created.job_id);
      queryClient.invalidateQueries({ queryKey: queryKeys.jobs });
    },
    onError: (err) => {
      setSubmitError(err instanceof Error ? err.message : 'Failed to create job');
    },
  });

  const job = activeJobQuery.data;
  const canSubmit =
    isSignedIn &&
    !createJobMutation.isPending &&
    (sourceTab === 'upload' ? file !== null : videoUrl.trim().length >= 8);

  async function handleZipDownload(jobId: string) {
    const blob = await api.downloadAllBlob(jobId);
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${jobId}_clips.zip`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="font-mono text-xs uppercase tracking-widest text-primary">
            01 · Clip Generator
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">
            Long video in, vertical shorts out.
          </h1>
        </div>
        <Button variant="outline" size="sm" asChild>
          <Link to="/projects">View All Projects</Link>
        </Button>
      </div>

      {!isSignedIn && (
        <Alert>
          <Sparkles className="h-4 w-4 text-primary" />
          <AlertTitle>Sign in required to run jobs</AlertTitle>
          <AlertDescription>
            Click <strong>Sign in</strong> in the sidebar or top bar to authenticate with Google OAuth
            {configQuery.data?.dev_login_enabled ? ' or the Dev Test Account' : ''}.
          </AlertDescription>
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        {/* Left: Generator Form */}
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Source & Clipping Settings</CardTitle>
            <CardDescription>
              Upload up to {configQuery.data?.max_upload_mb ?? 500} MB or paste a video link.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="space-y-1.5">
              <Label htmlFor="project-title">Project Title (optional)</Label>
              <Input
                id="project-title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Podcast Episode #14"
              />
            </div>

            <Tabs
              value={sourceTab}
              onValueChange={(v) => setSourceTab(v as 'upload' | 'url')}
            >
              <TabsList className="grid w-full grid-cols-2">
                <TabsTrigger value="upload" className="gap-2">
                  <Upload className="h-4 w-4" />
                  Upload File
                </TabsTrigger>
                <TabsTrigger value="url" className="gap-2">
                  <Link2 className="h-4 w-4" />
                  Video URL
                </TabsTrigger>
              </TabsList>

              <TabsContent value="upload" className="pt-3">
                <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-border bg-muted/20 px-4 py-9 text-center transition hover:border-primary/60">
                  <Film className="mb-2.5 h-8 w-8 text-muted-foreground" />
                  <span className="text-sm font-medium">
                    {file ? file.name : 'Click to select MP4 or MOV'}
                  </span>
                  <span className="mt-1 text-xs text-muted-foreground">
                    {file
                      ? `${(file.size / (1024 * 1024)).toFixed(1)} MB${fileSeconds ? ` · ${fileSeconds}s` : ''}`
                      : 'Processed asynchronously on the Python FastAPI server'}
                  </span>
                  <input
                    type="file"
                    accept="video/*"
                    className="hidden"
                    onChange={(e) => {
                      const next = e.target.files?.[0] ?? null;
                      setFile(next);
                      if (!next) setFileSeconds(undefined);
                    }}
                  />
                </label>
              </TabsContent>

              <TabsContent value="url" className="space-y-2 pt-3">
                <Label htmlFor="source-url">Remote Video URL</Label>
                <Input
                  id="source-url"
                  type="url"
                  value={videoUrl}
                  onChange={(e) => setVideoUrl(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                />
                {configQuery.data && !configQuery.data.yt_dlp_available && (
                  <p className="text-xs text-amber-400">
                    Server notice: install <code>yt-dlp</code> on the backend to enable URL downloads.
                  </p>
                )}
              </TabsContent>
            </Tabs>

            <div className="space-y-2">
              <Label>Output Aspect Ratio</Label>
              <div className="grid grid-cols-3 gap-2.5">
                {ASPECT_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setAspectRatio(opt.value)}
                    className={`rounded-xl border px-3 py-2.5 text-left transition ${
                      aspectRatio === opt.value
                        ? 'border-primary bg-primary/10 text-foreground'
                        : 'border-border bg-background/50 text-muted-foreground hover:border-muted-foreground/40'
                    }`}
                  >
                    <div className="text-sm font-semibold">{opt.label}</div>
                    <div className="text-[11px] opacity-80">{opt.hint}</div>
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <Label htmlFor="clip-duration">Clip Length (sec)</Label>
                <Input
                  id="clip-duration"
                  type="number"
                  min={5}
                  max={120}
                  value={clipDuration}
                  onChange={(e) => setClipDuration(Number(e.target.value) || 20)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="clip-count">Target Clips</Label>
                <Input
                  id="clip-count"
                  type="number"
                  min={1}
                  max={10}
                  value={clipCount}
                  onChange={(e) => setClipCount(Number(e.target.value) || 3)}
                />
              </div>
            </div>

            {estimateQuery.data && (
              <div className="rounded-lg border border-border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
                {estimateQuery.data.note}
              </div>
            )}

            {submitError && (
              <Alert variant="destructive">
                <AlertDescription>{submitError}</AlertDescription>
              </Alert>
            )}

            <Button
              className="w-full gap-2"
              size="lg"
              disabled={!canSubmit}
              onClick={() => createJobMutation.mutate()}
            >
              {createJobMutation.isPending ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Submitting job…
                </>
              ) : (
                <>
                  <Scissors className="h-4 w-4" />
                  Generate Clips
                </>
              )}
            </Button>
          </CardContent>
        </Card>

        {/* Right: Active Job Output */}
        <Card>
          <CardHeader className="flex flex-row items-start justify-between space-y-0">
            <div>
              <CardTitle className="text-lg">Pipeline Output</CardTitle>
              <CardDescription>Live progress & generated clips</CardDescription>
            </div>
            {job?.clips.length ? (
              <Button
                variant="outline"
                size="sm"
                className="gap-1.5"
                onClick={() => handleZipDownload(job.job_id)}
              >
                <Archive className="h-3.5 w-3.5" />
                Export ZIP
              </Button>
            ) : null}
          </CardHeader>

          <CardContent className="space-y-4">
            {!job ? (
              <div className="rounded-xl border border-border bg-muted/20 p-6 text-sm text-muted-foreground">
                Submit a video on the left to detect scene cuts, extract transcripts, and render
                reframed clips. Once ready, you can trim, reframe, burn captions, and add hook
                banners per clip.
              </div>
            ) : (
              <>
                <div className="space-y-2.5 rounded-xl border border-border bg-muted/20 p-4">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium">{job.stage}</span>
                    <Badge variant={job.status === 'failed' ? 'destructive' : 'secondary'}>
                      {job.progress}%
                    </Badge>
                  </div>
                  <Progress value={job.progress} />
                  {job.error && <p className="text-xs text-destructive">{job.error}</p>}
                </div>

                {job.clips.length > 0 && (
                  <div className="space-y-3">
                    {job.clips.map((clip) => (
                      <div
                        key={clip.index}
                        className="rounded-xl border border-border bg-background/60 p-3"
                      >
                        <video
                          key={clip.url}
                          controls
                          preload="metadata"
                          src={apiUrl(clip.url)}
                          className="mb-2.5 max-h-60 w-full rounded-lg bg-black"
                        />
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="text-xs text-muted-foreground">
                            <span className="font-medium text-foreground">Clip {clip.index}</span> ·{' '}
                            {clip.start_seconds}s–{clip.end_seconds}s ({clip.aspect_ratio})
                          </div>
                          <div className="flex items-center gap-1.5">
                            <Button
                              variant="secondary"
                              size="sm"
                              className="h-7 gap-1 px-2.5 text-xs"
                              onClick={() => setEditingClip(clip)}
                            >
                              <Pencil className="h-3 w-3" />
                              Edit
                            </Button>
                            <Button variant="outline" size="sm" className="h-7 gap-1 px-2.5 text-xs" asChild>
                              <a href={apiUrl(clip.url)} download={clip.filename}>
                                <Download className="h-3 w-3" />
                                MP4
                              </a>
                            </Button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {job && (
        <ClipEditorDialog
          jobId={job.job_id}
          clip={editingClip}
          open={editingClip !== null}
          onOpenChange={(open) => {
            if (!open) setEditingClip(null);
          }}
          onClipUpdated={(updated) => setEditingClip(updated)}
        />
      )}
    </div>
  );
}
