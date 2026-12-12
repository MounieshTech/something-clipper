import { useState } from 'react'
import { api } from '../lib/api'
import { inputClass } from './controls'

export default function Login({ done }: { done: () => void }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  return (
    <form className="mx-auto max-w-sm space-y-4 px-4 pt-24" onSubmit={(e) => { e.preventDefault(); api.login(password).then(done, (x: Error) => setError(x.message)) }}>
      <h1 className="text-center text-2xl font-semibold">Sign in</h1>
      <input type="password" autoFocus autoComplete="current-password" aria-label="Password" placeholder="Password" className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} />
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
      <button type="submit" className="w-full rounded-xl bg-gradient-to-r from-violet-400 to-fuchsia-400 py-3 font-semibold text-ink">Sign in</button>
    </form>
  )
}
