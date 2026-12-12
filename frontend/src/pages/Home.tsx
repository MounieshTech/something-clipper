import Hero from '../components/Hero'
import Audience from '../components/Audience'
import { btn, card } from '../lib/ui'

const STEPS = [
  { title: 'Add your video', text: 'Paste a link or upload a file from your computer.' },
  { title: 'Set the style', text: 'Choose length, number of clips, language, captions and watermark.' },
  { title: 'Watch and keep', text: 'Preview every clip, then save or download the ones you like.' },
]

export default function Home({ create }: { create: () => void }) {
  return (
    <>
      <Hero create={create} />

      <section className="mx-auto max-w-6xl px-4 py-24">
        <h2 className="text-center text-4xl leading-tight sm:text-6xl">Your first clips<br /><span className="text-accent">in three steps</span></h2>
        <ol className="mt-14 grid gap-4 md:grid-cols-3">
          {STEPS.map((x, i) => (
            <li key={x.title} className={`${card} p-7`}>
              <p className="font-mono text-xs tracking-widest text-accent">STEP {i + 1}</p>
              <h3 className="mt-3 text-3xl">{x.title}</h3>
              <p className="mt-2 leading-relaxed text-muted">{x.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <Audience />

      <section className="bg-gradient-to-b from-grey to-wash px-4 py-28 text-center">
        <h2 className="mx-auto max-w-3xl text-4xl leading-tight sm:text-6xl">Your next post is already<br /><span className="text-accent">inside your last video</span></h2>
        <button type="button" onClick={create} className={`${btn.solid} mt-9 !px-8 !py-4 !text-base`}>Find my best moments</button>
      </section>
    </>
  )
}
