import clsx from 'clsx'

/** Text with a light sweep across it (inspired by React Bits' Shiny Text). */
export default function ShinyText({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <span
      className={clsx(
        'bg-clip-text text-transparent animate-shine [background-size:200%_100%]',
        '[background-image:linear-gradient(110deg,#a78bfa_35%,#fff_50%,#f472b6_65%)]',
        className,
      )}
    >
      {children}
    </span>
  )
}
