/** Soft drifting colour blobs behind the page (in the spirit of React Bits' Aurora / Silk backgrounds). */
export default function Aurora() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div className="absolute -top-40 -left-32 h-[34rem] w-[34rem] rounded-full bg-violet-600/25 blur-[120px] animate-float" />
      <div className="absolute top-1/3 -right-40 h-[30rem] w-[30rem] rounded-full bg-fuchsia-500/20 blur-[120px] animate-float [animation-delay:-3s]" />
      <div className="absolute -bottom-48 left-1/4 h-[28rem] w-[28rem] rounded-full bg-sky-500/15 blur-[120px] animate-float [animation-delay:-6s]" />
      <div className="absolute inset-0 [background-image:radial-gradient(rgb(255_255_255/.05)_1px,transparent_1px)] [background-size:28px_28px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_75%)]" />
    </div>
  )
}
