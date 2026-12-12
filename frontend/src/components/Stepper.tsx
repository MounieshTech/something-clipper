import { motion } from 'motion/react'
import { Check, Loader2 } from 'lucide-react'
import clsx from 'clsx'

export interface Step { key: string; label: string; hint: string }

/** Horizontal progress stepper: done steps tick, the current one spins. */
export default function Stepper({ steps, current, failed, done }: { steps: Step[]; current: number; failed?: boolean; done?: boolean }) {
  return (
    <ol className="grid gap-4 sm:grid-cols-5 sm:gap-2">
      {steps.map((s, i) => {
        const complete = done || i < current
        const active = !done && i === current
        return (
          <li key={s.key} aria-current={active ? 'step' : undefined} className="flex min-w-0 items-center gap-3 sm:block">
            <div className="flex items-center gap-2">
              <motion.div
                layout
                className={clsx(
                  'grid h-8 w-8 shrink-0 place-items-center rounded-full border text-xs font-medium',
                  complete && 'border-transparent bg-solid text-white',
                  active && !failed && 'border-accent/60 bg-accent/10 text-accent',
                  active && failed && 'border-danger/60 bg-danger/10 text-danger',
                  !complete && !active && 'border-line text-muted',
                )}
              >
                {complete ? <Check size={16} strokeWidth={3} /> : active && !failed ? <Loader2 size={16} className="animate-spin" /> : i + 1}
              </motion.div>
              {i < steps.length - 1 && (
                <div className="relative hidden h-px flex-1 sm:block overflow-hidden bg-line">
                  <motion.div className="absolute inset-y-0 left-0 bg-solid"
                    initial={false} animate={{ width: complete ? '100%' : '0%' }} transition={{ duration: 0.5 }} />
                </div>
              )}
            </div>
            <p className={clsx('truncate text-sm font-medium sm:mt-2', complete || active ? 'text-fg' : 'text-muted')}>{s.label}</p>
            <p className="hidden truncate text-xs text-muted sm:block">{s.hint}</p>
          </li>
        )
      })}
    </ol>
  )
}
