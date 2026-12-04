import { useEffect, useState } from 'react';
import { useNavigate } from '@tanstack/react-router';
import { useQueryClient } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { api, queryKeys } from '@/lib/api';
import { setAccessToken } from '@/lib/auth';

export function GoogleCallbackPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const initialQuery = typeof window !== 'undefined' ? window.location.search : '';
  const [error, setError] = useState<string | null>(
    initialQuery ? null : 'Missing OAuth callback parameters.',
  );

  useEffect(() => {
    if (!initialQuery) return;

    api
      .googleCallback(initialQuery)
      .then((res) => {
        setAccessToken(res.access_token);
        queryClient.invalidateQueries({ queryKey: queryKeys.me });
        navigate({ to: '/' });
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Google sign-in failed.');
      });
  }, [initialQuery, navigate, queryClient]);

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="flex items-center gap-2 py-12 text-sm text-muted-foreground">
      <Loader2 className="h-4 w-4 animate-spin" />
      Completing Google sign-in…
    </div>
  );
}
