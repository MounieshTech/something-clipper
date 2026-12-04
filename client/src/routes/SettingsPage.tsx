import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, Loader2, ShieldCheck } from 'lucide-react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { api, queryKeys } from '@/lib/api';
import { useCurrentUser } from '@/lib/useAuth';

export function SettingsPage() {
  const queryClient = useQueryClient();
  const { isSignedIn } = useCurrentUser();

  const [geminiKey, setGeminiKey] = useState('');
  const [elevenKey, setElevenKey] = useState('');
  const [falKey, setFalKey] = useState('');
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const providersQuery = useQuery({
    queryKey: queryKeys.authProviders,
    queryFn: api.authProviders,
  });

  const keysQuery = useQuery({
    queryKey: queryKeys.userKeys,
    queryFn: api.getUserKeys,
    enabled: isSignedIn,
  });

  const saveMutation = useMutation({
    mutationFn: () =>
      api.updateUserKeys({
        ...(geminiKey ? { gemini_api_key: geminiKey } : {}),
        ...(elevenKey ? { elevenlabs_api_key: elevenKey } : {}),
        ...(falKey ? { fal_api_key: falKey } : {}),
      }),
    onSuccess: () => {
      setGeminiKey('');
      setElevenKey('');
      setFalKey('');
      setSavedNotice('API keys saved to your account.');
      queryClient.invalidateQueries({ queryKey: queryKeys.userKeys });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-widest text-primary">04 · Settings</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">Authentication & BYOK Keys</h1>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <ShieldCheck className="h-5 w-5 text-primary" />
              Authentication Mode
            </CardTitle>
            <CardDescription>
              Managed by FastAPI Users with Google OAuth and gated development login.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between rounded-lg border border-border px-3.5 py-2.5">
              <span>Google OAuth2</span>
              <Badge variant={providersQuery.data?.google_configured ? 'default' : 'secondary'}>
                {providersQuery.data?.google_configured ? 'Configured' : 'Needs Client ID/Secret'}
              </Badge>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border px-3.5 py-2.5">
              <span>Development Dummy Login</span>
              <Badge variant={providersQuery.data?.dev_login_enabled ? 'outline' : 'secondary'}>
                {providersQuery.data?.dev_login_enabled ? 'Enabled (Dev)' : 'Disabled (Prod)'}
              </Badge>
            </div>
            <p className="text-xs text-muted-foreground">
              Set <code>ENABLE_DEV_AUTH=false</code> in <code>server/.env</code> before production
              deployment so only Google OAuth is active.
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <KeyRound className="h-5 w-5 text-primary" />
              Bring Your Own API Keys
            </CardTitle>
            <CardDescription>
              Stored per user in SQLite and masked on read. Used for Gemini Studio & optional AI
              services.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!isSignedIn ? (
              <Alert>
                <AlertDescription>Sign in to view or save your BYOK keys.</AlertDescription>
              </Alert>
            ) : (
              <>
                {savedNotice && (
                  <Alert>
                    <AlertDescription>{savedNotice}</AlertDescription>
                  </Alert>
                )}

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <Label htmlFor="gemini-key">Gemini API Key</Label>
                    {keysQuery.data?.gemini_key_preview && (
                      <Badge variant="outline" className="font-mono text-[11px]">
                        {keysQuery.data.gemini_key_preview}
                      </Badge>
                    )}
                  </div>
                  <Input
                    id="gemini-key"
                    type="password"
                    value={geminiKey}
                    onChange={(e) => setGeminiKey(e.target.value)}
                    placeholder="AIza..."
                  />
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <Label htmlFor="eleven-key">ElevenLabs API Key</Label>
                    {keysQuery.data?.elevenlabs_key_preview && (
                      <Badge variant="outline" className="font-mono text-[11px]">
                        {keysQuery.data.elevenlabs_key_preview}
                      </Badge>
                    )}
                  </div>
                  <Input
                    id="eleven-key"
                    type="password"
                    value={elevenKey}
                    onChange={(e) => setElevenKey(e.target.value)}
                    placeholder="sk_..."
                  />
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <Label htmlFor="fal-key">fal.ai API Key</Label>
                    {keysQuery.data?.fal_key_preview && (
                      <Badge variant="outline" className="font-mono text-[11px]">
                        {keysQuery.data.fal_key_preview}
                      </Badge>
                    )}
                  </div>
                  <Input
                    id="fal-key"
                    type="password"
                    value={falKey}
                    onChange={(e) => setFalKey(e.target.value)}
                    placeholder="fal_..."
                  />
                </div>

                <Button
                  className="w-full gap-2"
                  disabled={saveMutation.isPending || (!geminiKey && !elevenKey && !falKey)}
                  onClick={() => saveMutation.mutate()}
                >
                  {saveMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
                  Save Keys
                </Button>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
