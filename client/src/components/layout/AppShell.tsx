import { useState, type ReactNode } from 'react';
import { Link, useRouterState } from '@tanstack/react-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CheckCircle2,
  FolderKanban,
  KeyRound,
  LogIn,
  LogOut,
  Scissors,
  ServerCrash,
  Settings,
  Sparkles,
  UserCheck,
} from 'lucide-react';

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
import { Separator } from '@/components/ui/separator';
import { api, queryKeys } from '@/lib/api';
import { clearAccessToken, setAccessToken } from '@/lib/auth';
import { useCurrentUser } from '@/lib/useAuth';

const NAV_ITEMS = [
  { to: '/', label: 'Clip Generator', code: '01', icon: Scissors },
  { to: '/projects', label: 'Projects', code: '02', icon: FolderKanban },
  { to: '/studio', label: 'Shorts Studio', code: '03', icon: Sparkles },
  { to: '/settings', label: 'Settings', code: '04', icon: Settings },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const queryClient = useQueryClient();
  const [authDialogOpen, setAuthDialogOpen] = useState(false);
  const [devEmail, setDevEmail] = useState('demo@example.com');
  const [authError, setAuthError] = useState<string | null>(null);

  const healthQuery = useQuery({
    queryKey: queryKeys.health,
    queryFn: api.health,
    refetchInterval: 30_000,
  });

  const providersQuery = useQuery({
    queryKey: queryKeys.authProviders,
    queryFn: api.authProviders,
  });

  const { user } = useCurrentUser();

  const devLoginMutation = useMutation({
    mutationFn: (email: string) => api.devLogin({ email }),
    onSuccess: async (data) => {
      setAccessToken(data.access_token);
      setAuthError(null);
      setAuthDialogOpen(false);
      await queryClient.invalidateQueries({ queryKey: queryKeys.me });
      queryClient.invalidateQueries({ queryKey: queryKeys.jobs });
      queryClient.invalidateQueries({ queryKey: queryKeys.userKeys });
    },
    onError: (err) => {
      setAuthError(err instanceof Error ? err.message : 'Login failed');
    },
  });

  const googleLoginMutation = useMutation({
    mutationFn: api.googleAuthorizeUrl,
    onSuccess: (data) => {
      window.location.href = data.authorization_url;
    },
    onError: (err) => {
      setAuthError(err instanceof Error ? err.message : 'Could not start Google OAuth');
    },
  });

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // ignore if token already expired
    }
    clearAccessToken();
    queryClient.setQueryData(queryKeys.me, null);
    queryClient.removeQueries({ queryKey: queryKeys.jobs });
    queryClient.removeQueries({ queryKey: queryKeys.userKeys });
  }

  const providers = providersQuery.data;
  const health = healthQuery.data;

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Desktop Sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-border bg-card/40 md:flex">
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/15 text-primary">
            <Scissors className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold tracking-tight">something-clipper</div>
            <div className="truncate text-xs text-muted-foreground">Vite · FastAPI · FFmpeg</div>
          </div>
        </div>

        <Separator />

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.to === '/'
                ? pathname === '/'
                : pathname === item.to || pathname.startsWith(`${item.to}/`);
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`flex items-center justify-between rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? 'bg-primary/12 text-primary'
                    : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  {item.label}
                </span>
                <span className="font-mono text-[11px] opacity-60">{item.code}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-border p-4">
          {user ? (
            <div className="space-y-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-xs font-semibold text-primary">
                  {(user.full_name || user.email).slice(0, 2).toUpperCase()}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-medium">{user.full_name || 'Creator'}</p>
                  <p className="truncate text-[11px] text-muted-foreground">{user.email}</p>
                </div>
              </div>
              <Button
                variant="outline"
                size="sm"
                className="w-full justify-start gap-2"
                onClick={handleLogout}
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </Button>
            </div>
          ) : (
            <Button className="w-full gap-2" size="sm" onClick={() => setAuthDialogOpen(true)}>
              <LogIn className="h-4 w-4" />
              Sign in
            </Button>
          )}
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-border bg-background/85 px-5 py-3 backdrop-blur">
          <div className="flex items-center gap-2 md:hidden">
            <Scissors className="h-4 w-4 text-primary" />
            <span className="text-sm font-semibold">something-clipper</span>
          </div>

          <div className="hidden items-center gap-2 text-xs text-muted-foreground md:flex">
            <span>Workspace</span>
            <span>/</span>
            <span className="font-medium text-foreground">
              {NAV_ITEMS.find((n) =>
                n.to === '/' ? pathname === '/' : pathname.startsWith(n.to),
              )?.label ?? 'Clip Details'}
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            {health ? (
              <Badge variant="outline" className="gap-1.5 border-emerald-500/30 bg-emerald-500/10 text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                API ready · FFmpeg {health.ffmpeg_available ? 'on' : 'off'}
              </Badge>
            ) : (
              <Badge variant="outline" className="gap-1.5 border-amber-500/30 bg-amber-500/10 text-amber-300">
                <ServerCrash className="h-3.5 w-3.5" />
                Connecting API…
              </Badge>
            )}

            {user ? (
              <Badge variant="secondary" className="hidden gap-1.5 sm:inline-flex">
                <UserCheck className="h-3.5 w-3.5 text-primary" />
                {user.email}
              </Badge>
            ) : (
              <Button size="sm" variant="outline" onClick={() => setAuthDialogOpen(true)}>
                Sign in
              </Button>
            )}
          </div>
        </header>

        {/* Mobile Nav Bar */}
        <div className="flex gap-1 overflow-x-auto border-b border-border bg-card/40 px-3 py-2 md:hidden">
          {NAV_ITEMS.map((item) => {
            const active =
              item.to === '/'
                ? pathname === '/'
                : pathname === item.to || pathname.startsWith(`${item.to}/`);
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`shrink-0 rounded-md px-3 py-1.5 text-xs font-medium ${
                  active ? 'bg-primary text-primary-foreground' : 'text-muted-foreground'
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </div>

        <main className="mx-auto w-full max-w-6xl flex-1 p-5 sm:p-8">{children}</main>
      </div>

      {/* Sign-In Dialog (Google OAuth + Dev Test Login when enabled) */}
      <Dialog open={authDialogOpen} onOpenChange={setAuthDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Sign in to something-clipper</DialogTitle>
            <DialogDescription>
              {providers?.dev_login_enabled
                ? 'Use Google OAuth or the development test account to access your clipping workspace.'
                : 'Sign in with your Google account to access your clipping workspace.'}
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4 pt-2">
            {authError && (
              <Alert variant="destructive">
                <AlertDescription>{authError}</AlertDescription>
              </Alert>
            )}

            <Button
              className="w-full gap-2"
              disabled={!providers?.google_configured || googleLoginMutation.isPending}
              onClick={() => googleLoginMutation.mutate()}
            >
              <LogIn className="h-4 w-4" />
              {providers?.google_configured
                ? 'Continue with Google'
                : 'Continue with Google (set OAuth keys in server/.env)'}
            </Button>

            {providers?.dev_login_enabled && (
              <>
                <div className="relative flex items-center py-1">
                  <div className="flex-grow border-t border-border" />
                  <span className="mx-3 shrink text-[11px] uppercase tracking-wider text-muted-foreground">
                    Dev Mode Only
                  </span>
                  <div className="flex-grow border-t border-border" />
                </div>

                <div className="space-y-3 rounded-xl border border-border bg-muted/30 p-4">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-xs font-medium">
                      <KeyRound className="h-3.5 w-3.5 text-primary" />
                      Test Account Login
                    </span>
                    <Badge variant="outline" className="text-[10px]">
                      ENABLE_DEV_AUTH=true
                    </Badge>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="dev-email" className="text-xs">
                      Dummy Email
                    </Label>
                    <Input
                      id="dev-email"
                      type="email"
                      value={devEmail}
                      onChange={(e) => setDevEmail(e.target.value)}
                    />
                  </div>
                  <Button
                    variant="secondary"
                    className="w-full"
                    disabled={devLoginMutation.isPending}
                    onClick={() => devLoginMutation.mutate(devEmail)}
                  >
                    {devLoginMutation.isPending ? 'Signing in…' : 'Sign in with Test Account'}
                  </Button>
                </div>
              </>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
