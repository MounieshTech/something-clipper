import { useState } from 'react'
import { api } from '../lib/api'
import { inputClass } from './controls'

export default function Login({ done }: { done: () => void }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  return (
    <form className="mx-4 my-40 max-w-sm space-y-4 rounded-3xl border border-line bg-surface p-7 shadow-soft sm:mx-auto" onSubmit={(e) => { e.preventDefault(); api.login(password).then(done, (x: Error) => setError(x.message)) }}>
      <h1 className="text-center text-2xl font-semibold">Sign in</h1>
      <input type="password" autoFocus autoComplete="current-password" aria-label="Password" placeholder="Password" className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <button type="submit" className="w-full rounded-xl bg-solid py-3 font-medium text-white">Sign in</button>
    </form>
  )
}
