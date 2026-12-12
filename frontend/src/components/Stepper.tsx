import { motion } from 'motion/react'
import { Check, Loader2 } from 'lucide-react'
import clsx from 'clsx'

export interface Step { key: string; label: string; hint: string }

/** Horizontal progress stepper: done steps tick, the current one spins. */
export default function Stepper({ steps, current, failed, done }: { steps: Step[]; current: number; failed?: boolean; done?: boolean }) {
  return (
    <ol className="grid grid-cols-5 gap-2">
      {steps.map((s, i) => {
        const complete = done || i < current
        const active = !done && i === current
        return (
          <li key={s.key} className="min-w-0">
            <div className="flex items-center gap-2">
              <motion.div
                layout
                className={clsx(
                  'grid h-8 w-8 shrink-0 place-items-center rounded-full border text-xs font-medium',
                  complete && 'border-transparent bg-gradient-to-br from-violet-400 to-fuchsia-400 text-ink',
                  active && !failed && 'border-accent/60 bg-accent/10 text-accent',
                  active && failed && 'border-red-400/60 bg-red-400/10 text-red-300',
                  !complete && !active && 'border-line text-zinc-500',
                )}
              >
                {complete ? <Check size={16} strokeWidth={3} /> : active && !failed ? <Loader2 size={16} className="animate-spin" /> : i + 1}
              </motion.div>
              {i < steps.length - 1 && (
                <div className="relative h-px flex-1 overflow-hidden bg-line">
                  <motion.div className="absolute inset-y-0 left-0 bg-gradient-to-r from-violet-400 to-fuchsia-400"
                    initial={false} animate={{ width: complete ? '100%' : '0%' }} transition={{ duration: 0.5 }} />
                </div>
              )}
            </div>
            <p className={clsx('mt-2 truncate text-sm font-medium', complete || active ? 'text-zinc-100' : 'text-zinc-500')}>{s.label}</p>
            <p className="hidden truncate text-xs text-zinc-500 sm:block">{s.hint}</p>
          </li>
        )
      })}
    </ol>
  )
}
