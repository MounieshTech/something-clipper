import { Mic, MessagesSquare, Gamepad2, Video, Camera, type LucideIcon } from 'lucide-react'
import Logo from './Logo'

function Tile({ icon: Icon, title, text, className }: { icon: LucideIcon; title: string; text: string; className: string }) {
  return (
    <li className={`flex items-center gap-5 rounded-3xl bg-tint p-6 ${className}`}>
      <span className="grid h-20 w-20 shrink-0 place-items-center rounded-2xl border border-line bg-surface text-accent shadow-soft"><Icon size={30} strokeWidth={1.6} /></span>
      <div><h3 className="text-2xl leading-tight">{title}</h3><p className="mt-1 text-sm text-muted">{text}</p></div>
    </li>
  )
}

export default function Audience() {
  return (
    <section className="mx-auto max-w-6xl px-4 py-24">
      <h2 className="text-center text-4xl leading-tight sm:text-6xl">Made for videos<br /><span className="text-accent">where people talk</span></h2>
      <div className="mt-14">
        <ul className="grid gap-4 lg:grid-cols-3">
          <Tile className="" icon={Mic} title="Podcasts" text="Follows the person speaking." />
          <Tile className="" icon={MessagesSquare} title="Interviews" text="Keeps the answer in one piece." />
          <Tile className="" icon={Gamepad2} title="Streams" text="Game on top, webcam below." />
        </ul>
        {/* connectors: each tile feeds the mark in the middle */}
        <svg aria-hidden="true" viewBox="0 0 1000 80" preserveAspectRatio="none" className="hidden h-20 w-full fill-none stroke-accent/60 lg:block">
          <path vectorEffect="non-scaling-stroke" d="M163 0V24Q163 44 188 44H425Q450 44 450 64V80M500 0V80M837 0V24Q837 44 812 44H575Q550 44 550 64V80" />
        </svg>
        <ul className="relative mt-4 grid gap-4 lg:mt-0 lg:grid-cols-[1fr_9rem_1fr] lg:gap-16">
          <Tile className="" icon={Video} title="Video calls" text="Stacks both people when they trade lines." />
          <li aria-hidden="true" className="relative hidden place-items-center lg:grid">
            <span className="absolute -inset-x-16 top-1/2 h-px bg-accent/60" />
            <span className="relative grid h-36 w-36 place-items-center rounded-[2rem] border border-line bg-surface shadow-soft"><Logo size={72} /></span>
          </li>
          <Tile className="" icon={Camera} title="Vlogs" text="Holds the face, then follows the action." />
        </ul>
      </div>
    </section>
  )
}
