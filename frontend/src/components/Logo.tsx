/** Our mark: a frame being trimmed (two handles around a play head). */
export default function Logo({ size = 28, mono = false }: { size?: number; mono?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="9" className={mono ? 'fill-white' : 'fill-solid'} />
      <g fill="none" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" className={mono ? 'stroke-solid' : 'stroke-white'}>
        <path d="M11 8H8v16h3M21 8h3v16h-3" />
      </g>
      <path d="M13.5 11.5v9l7-4.500z" className={mono ? 'fill-solid' : 'fill-white'} />
    </svg>
  )
}
