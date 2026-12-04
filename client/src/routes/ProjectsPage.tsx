import { Link } from '@tanstack/react-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, FolderKanban, Loader2, Trash2 } from 'lucide-react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { api, queryKeys } from '@/lib/api';
import { useCurrentUser } from '@/lib/useAuth';

export function ProjectsPage() {
  const queryClient = useQueryClient();
  const { isSignedIn } = useCurrentUser();

  const jobsQuery = useQuery({
    queryKey: queryKeys.jobs,
    queryFn: api.listJobs,
    enabled: isSignedIn,
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteJob,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.jobs });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between">
        <div>
          <p className="font-mono text-xs uppercase tracking-widest text-primary">02 · Projects</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Clipping History</h1>
        </div>
        <Button asChild size="sm">
          <Link to="/">New Clipping Job</Link>
        </Button>
      </div>

      {!isSignedIn ? (
        <Alert>
          <AlertDescription>Sign in to view your saved clipping projects.</AlertDescription>
        </Alert>
      ) : jobsQuery.isPending ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading projects…
        </div>
      ) : !jobsQuery.data?.length ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <FolderKanban className="mb-3 h-10 w-10 text-muted-foreground" />
            <p className="text-sm font-medium">No clipping projects yet</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Upload a video in the Clip Generator to create your first project.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {jobsQuery.data.map((job) => (
            <Card key={job.job_id}>
              <CardHeader className="flex flex-row items-start justify-between space-y-0 pb-3">
                <div className="min-w-0 pr-3">
                  <CardTitle className="truncate text-base">{job.title}</CardTitle>
                  <CardDescription className="mt-1 text-xs">
                    {job.aspect_ratio} · {job.clips.length} clip(s)
                    {job.source_duration ? ` · ${job.source_duration}s source` : ''}
                  </CardDescription>
                </div>
                <Badge variant={job.status === 'failed' ? 'destructive' : 'secondary'}>
                  {job.status}
                </Badge>
              </CardHeader>
              <CardContent className="flex items-center justify-between pt-0">
                <Button variant="outline" size="sm" asChild className="gap-1.5">
                  <Link to="/projects/$jobId" params={{ jobId: job.job_id }}>
                    Open Clips
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={deleteMutation.isPending}
                  onClick={() => deleteMutation.mutate(job.job_id)}
                  className="text-muted-foreground hover:text-destructive"
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
