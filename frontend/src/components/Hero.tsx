import { btn } from '../lib/ui'

/** A tilted, faded vertical clip: decoration that shows what the app makes. */
function Ghost({ className }: { className: string }) {
  return (
    <div aria-hidden="true" className={`absolute hidden w-36 rounded-2xl border border-line bg-surface/70 p-2.5 shadow-soft lg:block ${className}`}>
      <div className="flex aspect-[9/16] flex-col items-center justify-end gap-1.5 rounded-xl bg-tint pb-6">
        <div className="mb-auto mt-12 h-10 w-10 rounded-full bg-skeleton" />
        <div className="h-2 w-20 rounded-full bg-accent/50" />
        <div className="h-2 w-14 rounded-full bg-skeleton" />
      </div>
    </div>
  )
}

export default function Hero() {
  return (
    <section className="relative overflow-hidden bg-gradient-to-b from-wash to-grey px-4 pb-20 pt-32 text-center sm:pt-40">
      <Ghost className="-left-6 top-28 -rotate-[18deg]" />
      <Ghost className="left-[12%] top-[62%] -rotate-12 opacity-60" />
      <Ghost className="-right-6 top-32 rotate-[18deg]" />
      <Ghost className="right-[11%] top-[60%] rotate-12 opacity-60" />
      <div className="relative mx-auto max-w-4xl">
        <p className="mb-5 text-sm font-medium text-accent">For podcasts, interviews and streams</p>
        <h1 className="text-[2.6rem] leading-[1.05] sm:text-7xl sm:leading-[1.03]">
          Turn long videos into <span className="block text-accent">clips worth posting</span> framed on the speaker
        </h1>
        <p className="mx-auto mt-6 max-w-xl text-pretty text-base leading-relaxed text-muted sm:text-lg">
          Paste a link or upload a file. clipsome finds the moments, adds captions and your watermark, and hands back vertical videos.
        </p>
        <button type="button" onClick={() => document.getElementById('create')?.scrollIntoView({ behavior: 'smooth' })} className={`${btn.solid} mt-8 !px-8 !py-4 !text-base`}>
          Make your first clips
        </button>
      </div>
    </section>
  )
}
