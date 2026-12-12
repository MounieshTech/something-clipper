import { Check } from 'lucide-react'
import clsx from 'clsx'

const STEPS = ['Add video', 'Choose options', 'Make clips']

/** Where you are in creating clips. */
export default function Wizard({ current }: { current: 0 | 1 | 2 }) {
  return (
    <ol className="mb-8 flex items-center justify-center gap-2 sm:gap-4">
      {STEPS.map((label, i) => (
        <li key={label} aria-current={i === current ? 'step' : undefined} className="flex items-center gap-2 sm:gap-4">
          {i > 0 && <span aria-hidden="true" className={clsx('h-px w-5 sm:w-14', i <= current ? 'bg-solid' : 'bg-line')} />}
          <span className={clsx('grid h-8 w-8 shrink-0 place-items-center rounded-full border text-sm font-medium',
            i < current ? 'border-transparent bg-solid text-white' : i === current ? 'border-accent text-accent' : 'border-line text-muted')}>
            {i < current ? <Check size={16} strokeWidth={3} /> : i + 1}
          </span>
          <span className={clsx('text-sm font-medium', i === current ? 'text-fg' : 'text-muted max-sm:sr-only')}>{label}</span>
        </li>
      ))}
    </ol>
  )
}
