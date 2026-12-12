import { animate } from 'motion/react'
import { useEffect, useRef } from 'react'

/** A number that counts up to its value (inspired by Spectrum UI's Number Ticker). */
export default function NumberTicker({ value, className }: { value: number; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null)
  const from = useRef(0)
  useEffect(() => {
    const controls = animate(from.current, value, {
      duration: 0.8, ease: 'easeOut',
      onUpdate: (v) => { if (ref.current) ref.current.textContent = Math.round(v).toString() },
    })
    from.current = value
    return () => controls.stop()
  }, [value])
  return <span ref={ref} className={className}>{value}</span>
}
