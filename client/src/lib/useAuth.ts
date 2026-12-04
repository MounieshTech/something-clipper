import { useQuery } from '@tanstack/react-query';
import { api, queryKeys, type UserRead } from './api';
import { getAccessToken } from './auth';

export function useCurrentUser() {
  const query = useQuery<UserRead | null>({
    queryKey: queryKeys.me,
    queryFn: async () => {
      if (!getAccessToken()) return null;
      try {
        return await api.me();
      } catch {
        return null;
      }
    },
    retry: false,
  });

  return {
    user: query.data ?? null,
    isSignedIn: Boolean(query.data),
    isLoading: query.isPending,
  };
}
