import { useRef, type HTMLAttributes } from 'react'
import clsx from 'clsx'

/** A card with a glow that follows the pointer (inspired by React Bits' Spotlight Card). */
export default function SpotlightCard({ className, children, glow = 'rgb(167 139 250 / .16)', ...rest }: HTMLAttributes<HTMLDivElement> & { glow?: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const move = (e: React.PointerEvent) => {
    const r = ref.current?.getBoundingClientRect()
    if (!r) return
    ref.current!.style.setProperty('--x', `${e.clientX - r.left}px`)
    ref.current!.style.setProperty('--y', `${e.clientY - r.top}px`)
  }
  return (
    <div
      ref={ref}
      onPointerMove={move}
      style={{ ['--glow' as string]: glow }}
      className={clsx(
        'group relative overflow-hidden rounded-2xl border border-line bg-panel/70 backdrop-blur-xl',
        'before:pointer-events-none before:absolute before:inset-0 before:opacity-0 before:transition-opacity before:duration-300 hover:before:opacity-100',
        'before:[background:radial-gradient(420px_circle_at_var(--x,50%)_var(--y,50%),var(--glow),transparent_60%)]',
        className,
      )}
      {...rest}
    >
      <div className="relative">{children}</div>
    </div>
  )
}
