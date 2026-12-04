import {
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
} from '@tanstack/react-router';

import { AppShell } from '@/components/layout/AppShell';
import { GeneratorPage } from '@/routes/GeneratorPage';
import { GoogleCallbackPage } from '@/routes/GoogleCallbackPage';
import { ProjectDetailPage } from '@/routes/ProjectDetailPage';
import { ProjectsPage } from '@/routes/ProjectsPage';
import { SettingsPage } from '@/routes/SettingsPage';
import { StudioPage } from '@/routes/StudioPage';

const rootRoute = createRootRoute({
  component: () => (
    <AppShell>
      <Outlet />
    </AppShell>
  ),
});

const generatorRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: GeneratorPage,
});

const projectsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/projects',
  component: ProjectsPage,
});

const projectDetailRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/projects/$jobId',
  component: ProjectDetailPage,
});

const studioRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/studio',
  component: StudioPage,
});

const settingsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/settings',
  component: SettingsPage,
});

const googleCallbackRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/auth/google/callback',
  component: GoogleCallbackPage,
});

const routeTree = rootRoute.addChildren([
  generatorRoute,
  projectsRoute,
  projectDetailRoute,
  studioRoute,
  settingsRoute,
  googleCallbackRoute,
]);

export const router = createRouter({
  routeTree,
  defaultPreload: 'intent',
});

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}
