import { Terminal } from 'lucide-react'
import { useEffect, useRef } from 'react'
import type { LogEntry } from '../lib/api'

export default function LogPanel({ log }: { log: LogEntry[] }) {
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [log.length])
  return (
    <div className="rounded-2xl border border-line bg-black/40">
      <p className="flex items-center gap-2 border-b border-line px-4 py-2.5 text-xs font-medium text-zinc-400"><Terminal size={14} /> Activity</p>
      <div className="scroll-thin max-h-56 space-y-1 overflow-y-auto p-4 font-mono text-xs leading-relaxed text-zinc-400" role="log" aria-live="polite">
        {log.map((e) => <p key={e.i}><span className="text-accent/70">{e.stage}</span> {e.message}</p>)}
        <div ref={end} />
      </div>
    </div>
  )
}
