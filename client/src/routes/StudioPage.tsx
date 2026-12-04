import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Check, Copy, Loader2, Sparkles } from 'lucide-react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { api, queryKeys } from '@/lib/api';
import { useCurrentUser } from '@/lib/useAuth';

export function StudioPage() {
  const { isSignedIn } = useCurrentUser();
  const [selectedJobId, setSelectedJobId] = useState<string>('none');
  const [topic, setTopic] = useState('');
  const [tone, setTone] = useState<'engaging' | 'educational' | 'bold'>('engaging');
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  const jobsQuery = useQuery({
    queryKey: queryKeys.jobs,
    queryFn: api.listJobs,
    enabled: isSignedIn,
  });

  const studioMutation = useMutation({
    mutationFn: () =>
      api.generateStudioTitles({
        job_id: selectedJobId !== 'none' ? selectedJobId : undefined,
        topic: topic.trim() || undefined,
        tone,
      }),
  });

  function copyText(text: string, idx: number) {
    navigator.clipboard.writeText(text);
    setCopiedIdx(idx);
    window.setTimeout(() => setCopiedIdx(null), 1500);
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-widest text-primary">
          03 · Shorts Studio
        </p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">
          Viral Titles, Descriptions & Tags
        </h1>
      </div>

      {!isSignedIn && (
        <Alert>
          <AlertDescription>
            Sign in to generate titles from your clipping projects (uses your Gemini key from
            Settings when configured, or built-in templates).
          </AlertDescription>
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[0.9fr_1.1fr]">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Prompt Input</CardTitle>
            <CardDescription>Pick an existing project or enter a topic manually.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <Label>Source Project (optional)</Label>
              <Select value={selectedJobId} onValueChange={setSelectedJobId}>
                <SelectTrigger>
                  <SelectValue placeholder="Choose a project" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">Custom topic only</SelectItem>
                  {jobsQuery.data?.map((j) => (
                    <SelectItem key={j.job_id} value={j.job_id}>
                      {j.title}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="studio-topic">Topic / Angle</Label>
              <Input
                id="studio-topic"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g. How AI video clipping saves 5 hours per episode"
              />
            </div>

            <div className="space-y-1.5">
              <Label>Tone</Label>
              <Select
                value={tone}
                onValueChange={(v) => setTone(v as 'engaging' | 'educational' | 'bold')}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="engaging">Engaging / Curiosity</SelectItem>
                  <SelectItem value="educational">Educational / How-to</SelectItem>
                  <SelectItem value="bold">Bold / Contrarian</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {studioMutation.error && (
              <Alert variant="destructive">
                <AlertDescription>
                  {studioMutation.error instanceof Error
                    ? studioMutation.error.message
                    : 'Generation failed'}
                </AlertDescription>
              </Alert>
            )}

            <Button
              className="w-full gap-2"
              disabled={!isSignedIn || studioMutation.isPending}
              onClick={() => studioMutation.mutate()}
            >
              {studioMutation.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              Generate Titles & Metadata
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-lg">Generated Package</CardTitle>
              <CardDescription>Click any title to copy</CardDescription>
            </div>
            {studioMutation.data && (
              <Badge variant="outline">
                {studioMutation.data.source === 'gemini' ? 'Gemini AI' : 'Template Engine'}
              </Badge>
            )}
          </CardHeader>
          <CardContent className="space-y-4">
            {!studioMutation.data ? (
              <div className="rounded-xl border border-border bg-muted/20 p-6 text-sm text-muted-foreground">
                Title ideas, Shorts description, and hashtags will appear here.
              </div>
            ) : (
              <>
                <div className="space-y-2">
                  {studioMutation.data.titles.map((t, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border bg-muted/20 px-3 py-2 text-sm"
                    >
                      <span>{t}</span>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-7 w-7 p-0"
                        onClick={() => copyText(t, idx)}
                      >
                        {copiedIdx === idx ? (
                          <Check className="h-3.5 w-3.5 text-emerald-400" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                      </Button>
                    </div>
                  ))}
                </div>

                <div className="space-y-1.5">
                  <Label className="text-xs text-muted-foreground">Description</Label>
                  <p className="rounded-lg border border-border bg-muted/20 p-3 text-xs leading-relaxed">
                    {studioMutation.data.description}
                  </p>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {studioMutation.data.tags.map((tag) => (
                    <Badge key={tag} variant="secondary">
                      #{tag}
                    </Badge>
                  ))}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
