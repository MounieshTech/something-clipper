import { useState } from 'react';
import { Link, useParams } from '@tanstack/react-router';
import { useQuery } from '@tanstack/react-query';
import { Archive, ArrowLeft, Download, Loader2, Pencil } from 'lucide-react';

import { ClipEditorDialog } from '@/components/clips/ClipEditorDialog';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { api, apiUrl, queryKeys, type ClipRead } from '@/lib/api';

export function ProjectDetailPage() {
  const { jobId } = useParams({ from: '/projects/$jobId' });
  const [editingClip, setEditingClip] = useState<ClipRead | null>(null);

  const jobQuery = useQuery({
    queryKey: queryKeys.job(jobId),
    queryFn: () => api.getJob(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === 'completed' || status === 'failed' ? false : 1500;
    },
  });

  async function handleZipDownload() {
    const blob = await api.downloadAllBlob(jobId);
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${jobId}_clips.zip`;
    a.click();
    URL.revokeObjectURL(url);
  }

  if (jobQuery.isPending) {
    return (
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading project…
      </div>
    );
  }

  if (jobQuery.error || !jobQuery.data) {
    return (
      <Alert variant="destructive">
        <AlertDescription>
          {jobQuery.error instanceof Error ? jobQuery.error.message : 'Project not found.'}
        </AlertDescription>
      </Alert>
    );
  }

  const job = jobQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Button variant="outline" size="sm" asChild className="gap-1.5">
            <Link to="/projects">
              <ArrowLeft className="h-4 w-4" />
              Projects
            </Link>
          </Button>
          <div>
            <h1 className="text-xl font-semibold tracking-tight">{job.title}</h1>
            <p className="text-xs text-muted-foreground">
              Job {job.job_id} · {job.aspect_ratio} · {job.clips.length} clip(s)
            </p>
          </div>
        </div>

        {job.clips.length > 0 && (
          <Button variant="outline" size="sm" onClick={handleZipDownload} className="gap-1.5">
            <Archive className="h-4 w-4" />
            Download All (ZIP)
          </Button>
        )}
      </div>

      {job.status !== 'completed' && (
        <Card>
          <CardContent className="space-y-2 pt-6">
            <div className="flex items-center justify-between text-sm">
              <span>{job.stage}</span>
              <Badge variant={job.status === 'failed' ? 'destructive' : 'secondary'}>
                {job.progress}%
              </Badge>
            </div>
            <Progress value={job.progress} />
            {job.error && <p className="text-xs text-destructive">{job.error}</p>}
          </CardContent>
        </Card>
      )}

      <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
        {job.clips.map((clip) => (
          <Card key={clip.index} className="overflow-hidden">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="truncate text-sm">{clip.title}</CardTitle>
                <Badge variant="outline">Score {clip.virality_score}</Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              <video
                key={clip.url}
                controls
                preload="metadata"
                src={apiUrl(clip.url)}
                className="aspect-[9/16] max-h-72 w-full rounded-lg bg-black object-contain"
              />
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                <Badge variant="secondary">{clip.duration_seconds}s</Badge>
                <Badge variant="secondary">{clip.aspect_ratio}</Badge>
                <Badge variant="secondary">{clip.framing_mode}</Badge>
                {clip.has_subtitles && <Badge>Captions</Badge>}
              </div>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  className="flex-1 gap-1.5"
                  onClick={() => setEditingClip(clip)}
                >
                  <Pencil className="h-3.5 w-3.5" />
                  Edit Clip
                </Button>
                <Button size="sm" variant="outline" asChild className="gap-1.5">
                  <a href={apiUrl(clip.url)} download={clip.filename}>
                    <Download className="h-3.5 w-3.5" />
                    MP4
                  </a>
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <ClipEditorDialog
        jobId={job.job_id}
        clip={editingClip}
        open={editingClip !== null}
        onOpenChange={(open) => {
          if (!open) setEditingClip(null);
        }}
        onClipUpdated={(updated) => setEditingClip(updated)}
      />
    </div>
  );
}
