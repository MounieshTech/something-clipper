import { createClient, type Session, type SupabaseClient } from '@supabase/supabase-js'
import { useEffect, useState } from 'react'
import { setTokenGetter, type Config } from './api'

let client: SupabaseClient | null = null

/** Set up Supabase when the backend says login is on. Returns null when the app is open (local use). */
export function initAuth(config: Config): SupabaseClient | null {
  if (!config.auth || !config.supabase_url || !config.supabase_anon_key) return null
  client ??= createClient(config.supabase_url, config.supabase_anon_key)
  const c = client
  setTokenGetter(async () => (await c.auth.getSession()).data.session?.access_token ?? null)
  return c
}

export function useSession(supabase: SupabaseClient | null) {
  const [session, setSession] = useState<Session | null>(null)
  const [ready, setReady] = useState(!supabase)
  useEffect(() => {
    if (!supabase) return
    void supabase.auth.getSession().then(({ data }) => { setSession(data.session); setReady(true) })
    const { data } = supabase.auth.onAuthStateChange((_e, s) => setSession(s))
    return () => data.subscription.unsubscribe()
  }, [supabase])
  return { session, ready }
}
