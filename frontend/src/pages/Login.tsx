import type { SupabaseClient } from '@supabase/supabase-js'
import { motion } from 'motion/react'
import { useState } from 'react'
import { inputClass, Segmented } from '../components/controls'
import ShinyText from '../components/ShinyText'
import SpotlightCard from '../components/SpotlightCard'

export default function Login({ supabase }: { supabase: SupabaseClient }) {
  const [mode, setMode] = useState<'in' | 'up'>('in')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true); setError(''); setMessage('')
    const { data, error: err } = mode === 'in'
      ? await supabase.auth.signInWithPassword({ email, password })
      : await supabase.auth.signUp({ email, password, options: { emailRedirectTo: window.location.origin } })
    setBusy(false)
    if (err) setError(err.message)
    else if (mode === 'up' && !data.session) setMessage('Check your email to confirm your account, then sign in.')
  }
  const google = () => void supabase.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: window.location.origin } })

  return (
    <div className="mx-auto max-w-md px-4 pb-24 pt-20">
      <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="mb-8 text-center text-4xl font-semibold tracking-tight">Welcome to <ShinyText>clipsome</ShinyText></h1>
        <SpotlightCard className="p-6">
          <form onSubmit={submit} className="space-y-4">
            <Segmented label="Mode" value={mode} onChange={setMode} options={[{ value: 'in', label: 'Sign in' }, { value: 'up', label: 'Create account' }]} />
            <input className={inputClass} type="email" required autoComplete="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input className={inputClass} type="password" required minLength={8} autoComplete={mode === 'in' ? 'current-password' : 'new-password'} placeholder="Password (8+ characters)" value={password} onChange={(e) => setPassword(e.target.value)} />
            {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
            {message && <p role="status" className="text-sm text-emerald-300">{message}</p>}
            <button disabled={busy} className="w-full rounded-xl bg-gradient-to-r from-violet-400 to-fuchsia-400 py-3 font-semibold text-ink transition hover:brightness-110 disabled:opacity-50">
              {busy ? 'Please wait…' : mode === 'in' ? 'Sign in' : 'Create account'}
            </button>
            <button type="button" onClick={google} className="w-full rounded-xl border border-line bg-white/5 py-3 text-sm transition hover:bg-white/10">Continue with Google</button>
          </form>
        </SpotlightCard>
      </motion.div>
    </div>
  )
}
