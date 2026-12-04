import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Captions, Crop, Loader2, Scissors, Sparkles, Trash2 } from 'lucide-react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Slider } from '@/components/ui/slider';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';
import {
  api,
  apiUrl,
  queryKeys,
  type AspectRatio,
  type ClipRead,
  type FramingMode,
  type SubtitleStyle,
} from '@/lib/api';

interface ClipEditorDialogProps {
  jobId: string;
  clip: ClipRead | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onClipUpdated: (clip: ClipRead) => void;
}

export function ClipEditorDialog({
  jobId,
  clip,
  open,
  onOpenChange,
  onClipUpdated,
}: ClipEditorDialogProps) {
  if (!clip) return null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-4xl">
        <ClipEditorBody
          key={`${clip.index}-${clip.version}`}
          jobId={jobId}
          clip={clip}
          open={open}
          onClipUpdated={onClipUpdated}
        />
      </DialogContent>
    </Dialog>
  );
}

function ClipEditorBody({
  jobId,
  clip,
  open,
  onClipUpdated,
}: {
  jobId: string;
  clip: ClipRead;
  open: boolean;
  onClipUpdated: (clip: ClipRead) => void;
}) {
  const queryClient = useQueryClient();

  const [startSec, setStartSec] = useState(clip.start_seconds);
  const [endSec, setEndSec] = useState(clip.end_seconds);
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>(clip.aspect_ratio);
  const [framingMode, setFramingMode] = useState<FramingMode>(clip.framing_mode);
  const [cropX, setCropX] = useState(clip.crop_x_ratio);
  const [subtitleStyle, setSubtitleStyle] = useState<SubtitleStyle>(clip.subtitle_style);
  const [captionDraft, setCaptionDraft] = useState<string | null>(null);
  const [hookText, setHookText] = useState(clip.hook_text ?? '');
  const [editorError, setEditorError] = useState<string | null>(null);

  const transcriptQuery = useQuery({
    queryKey: queryKeys.transcript(jobId, clip.index),
    queryFn: () => api.clipTranscript(jobId, clip.index),
    enabled: open,
  });

  const scenesQuery = useQuery({
    queryKey: queryKeys.scenes(jobId, clip.index),
    queryFn: () => api.clipScenes(jobId, clip.index),
    enabled: open,
  });

  const captionText = captionDraft ?? transcriptQuery.data?.text ?? '';

  function handleSuccess(updated: ClipRead) {
    setEditorError(null);
    onClipUpdated(updated);
    queryClient.invalidateQueries({ queryKey: queryKeys.job(jobId) });
    queryClient.invalidateQueries({ queryKey: queryKeys.jobs });
  }

  const trimMutation = useMutation({
    mutationFn: () => api.rerenderClip(jobId, clip.index, startSec, endSec),
    onSuccess: handleSuccess,
    onError: (err) => setEditorError(err instanceof Error ? err.message : 'Trim failed'),
  });

  const reframeMutation = useMutation({
    mutationFn: () =>
      api.reframeClip(jobId, clip.index, {
        aspect_ratio: aspectRatio,
        framing_mode: framingMode,
        crop_x_ratio: cropX,
      }),
    onSuccess: handleSuccess,
    onError: (err) => setEditorError(err instanceof Error ? err.message : 'Reframe failed'),
  });

  const subtitleMutation = useMutation({
    mutationFn: () =>
      api.applySubtitles(jobId, clip.index, {
        style: subtitleStyle,
        text_override: captionText.trim() || undefined,
      }),
    onSuccess: handleSuccess,
    onError: (err) => setEditorError(err instanceof Error ? err.message : 'Subtitle burn failed'),
  });

  const removeSubtitleMutation = useMutation({
    mutationFn: () => api.removeSubtitles(jobId, clip.index),
    onSuccess: handleSuccess,
    onError: (err) => setEditorError(err instanceof Error ? err.message : 'Remove failed'),
  });

  const hookMutation = useMutation({
    mutationFn: () => api.applyHook(jobId, clip.index, hookText),
    onSuccess: handleSuccess,
    onError: (err) => setEditorError(err instanceof Error ? err.message : 'Hook failed'),
  });

  const isBusy =
    trimMutation.isPending ||
    reframeMutation.isPending ||
    subtitleMutation.isPending ||
    removeSubtitleMutation.isPending ||
    hookMutation.isPending;

  return (
    <>
      <DialogHeader>
        <DialogTitle className="flex items-center gap-2">
          <span>{clip.title}</span>
          <Badge variant="outline">v{clip.version}</Badge>
        </DialogTitle>
        <DialogDescription>
          Adjust trim boundaries, framing, burned-in captions, and hook banners. Every change
          re-renders via FFmpeg on the Python server.
        </DialogDescription>
      </DialogHeader>

      {editorError && (
        <Alert variant="destructive">
          <AlertDescription>{editorError}</AlertDescription>
        </Alert>
      )}

      <div className="grid gap-6 md:grid-cols-[300px_1fr]">
        <div className="space-y-3">
          <div className="overflow-hidden rounded-xl border border-border bg-black">
            <video
              key={clip.url}
              controls
              preload="metadata"
              src={apiUrl(clip.url)}
              className="aspect-[9/16] max-h-[420px] w-full object-contain"
            />
          </div>
          <div className="flex flex-wrap gap-1.5 text-xs text-muted-foreground">
            <Badge variant="secondary">{clip.aspect_ratio}</Badge>
            <Badge variant="secondary">{clip.framing_mode}</Badge>
            <Badge variant="secondary">{clip.duration_seconds}s</Badge>
            {clip.has_subtitles && <Badge>Subtitles: {clip.subtitle_style}</Badge>}
          </div>
        </div>

        <Tabs defaultValue="trim" className="w-full">
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="trim" className="gap-1.5 text-xs">
              <Scissors className="h-3.5 w-3.5" />
              Trim & Scenes
            </TabsTrigger>
            <TabsTrigger value="reframe" className="gap-1.5 text-xs">
              <Crop className="h-3.5 w-3.5" />
              Reframe
            </TabsTrigger>
            <TabsTrigger value="captions" className="gap-1.5 text-xs">
              <Captions className="h-3.5 w-3.5" />
              Captions & Hook
            </TabsTrigger>
          </TabsList>

          <TabsContent value="trim" className="space-y-4 pt-3">
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label htmlFor="trim-start">Start (seconds)</Label>
                <Input
                  id="trim-start"
                  type="number"
                  step="0.5"
                  min={0}
                  value={startSec}
                  onChange={(e) => setStartSec(Number(e.target.value))}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="trim-end">End (seconds)</Label>
                <Input
                  id="trim-end"
                  type="number"
                  step="0.5"
                  min={0.5}
                  value={endSec}
                  onChange={(e) => setEndSec(Number(e.target.value))}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Detected Scene Offsets</Label>
              <div className="flex flex-wrap gap-1.5">
                {scenesQuery.data?.scenes.length ? (
                  scenesQuery.data.scenes.map((ts, idx) => (
                    <Badge key={idx} variant="outline" className="font-mono text-xs">
                      +{ts}s
                    </Badge>
                  ))
                ) : (
                  <span className="text-xs text-muted-foreground">No internal cuts detected.</span>
                )}
              </div>
            </div>

            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Transcript Snippet</Label>
              <p className="rounded-lg border border-border bg-muted/30 p-3 text-xs leading-relaxed text-muted-foreground">
                {transcriptQuery.data?.text || 'Loading transcript…'}
              </p>
            </div>

            <Button
              disabled={isBusy}
              onClick={() => trimMutation.mutate()}
              className="w-full gap-2"
            >
              {trimMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              Re-render Trimmed Clip
            </Button>
          </TabsContent>

          <TabsContent value="reframe" className="space-y-4 pt-3">
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Aspect Ratio</Label>
                <Select
                  value={aspectRatio}
                  onValueChange={(v) => setAspectRatio(v as AspectRatio)}
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="9:16">9:16 (Shorts / Reels)</SelectItem>
                    <SelectItem value="1:1">1:1 (Square)</SelectItem>
                    <SelectItem value="16:9">16:9 (Landscape)</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label>Framing Mode</Label>
                <Select
                  value={framingMode}
                  onValueChange={(v) => setFramingMode(v as FramingMode)}
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="center">Center Crop</SelectItem>
                    <SelectItem value="top-bias">Top Bias (Talking Head)</SelectItem>
                    <SelectItem value="blur-bg">Blurred Backdrop Fit</SelectItem>
                    <SelectItem value="custom">Custom Horizontal Pan</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs">
                <Label>Horizontal Crop Position</Label>
                <span className="font-mono text-muted-foreground">
                  {Math.round(cropX * 100)}%
                </span>
              </div>
              <Slider
                min={0}
                max={1}
                step={0.05}
                value={[cropX]}
                onValueChange={([val]) => setCropX(val ?? 0.5)}
              />
            </div>

            <Button
              disabled={isBusy}
              onClick={() => reframeMutation.mutate()}
              className="w-full gap-2"
            >
              {reframeMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              Apply Reframing
            </Button>
          </TabsContent>

          <TabsContent value="captions" className="space-y-4 pt-3">
            <div className="space-y-2">
              <Label>Caption Style</Label>
              <Select
                value={subtitleStyle}
                onValueChange={(v) => setSubtitleStyle(v as SubtitleStyle)}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="pills">Pills (Dark Box)</SelectItem>
                  <SelectItem value="classic">Classic White Outline</SelectItem>
                  <SelectItem value="yellow">Bold Yellow</SelectItem>
                  <SelectItem value="dark">Dark Overlay</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="caption-text">Caption Text</Label>
              <Textarea
                id="caption-text"
                rows={3}
                value={captionText}
                onChange={(e) => setCaptionDraft(e.target.value)}
                placeholder="Enter words to burn as timed ASS captions..."
              />
            </div>

            <div className="flex gap-2">
              <Button
                disabled={isBusy}
                onClick={() => subtitleMutation.mutate()}
                className="flex-1 gap-2"
              >
                {subtitleMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
                Burn Captions
              </Button>
              {clip.has_subtitles && (
                <Button
                  variant="outline"
                  disabled={isBusy}
                  onClick={() => removeSubtitleMutation.mutate()}
                  className="gap-1.5"
                >
                  <Trash2 className="h-4 w-4" />
                  Remove
                </Button>
              )}
            </div>

            <div className="space-y-2 border-t border-border pt-4">
              <Label htmlFor="hook-input">Top Hook Banner</Label>
              <div className="flex gap-2">
                <Input
                  id="hook-input"
                  value={hookText}
                  onChange={(e) => setHookText(e.target.value)}
                  placeholder="e.g. Watch this 3-second trick"
                />
                <Button
                  variant="secondary"
                  disabled={isBusy || !hookText.trim()}
                  onClick={() => hookMutation.mutate()}
                  className="gap-1.5"
                >
                  <Sparkles className="h-4 w-4" />
                  Apply Hook
                </Button>
              </div>
            </div>
          </TabsContent>
        </Tabs>
      </div>
    </>
  );
}
