import { AnimatePresence, motion } from 'motion/react'
import { ChevronDown, SlidersHorizontal } from 'lucide-react'
import { useState } from 'react'
import type { Options } from '../lib/api'
import { Field, Segmented, Slider, Toggle, inputClass } from './controls'

const LANGUAGES = [['', 'Auto-detect'], ['en', 'English'], ['hi', 'Hindi'], ['ta', 'Tamil'], ['te', 'Telugu'], ['kn', 'Kannada'], ['ml', 'Malayalam'],
  ['mr', 'Marathi'], ['bn', 'Bengali'], ['gu', 'Gujarati'], ['pa', 'Punjabi'], ['ur', 'Urdu'], ['es', 'Spanish'], ['fr', 'French'], ['de', 'German'], ['ja', 'Japanese']]

/** Everything the command line can do, as a collapsible settings panel. */
export default function OptionsPanel({ value, onChange }: { value: Options; onChange: (o: Options) => void }) {
  const [open, setOpen] = useState(false)
  const set = <K extends keyof Options>(k: K, v: Options[K]) => onChange({ ...value, [k]: v })
  const v = value as Required<Options>
  const auto = value.max_clips === undefined

  return (
    <div className="rounded-2xl border border-line bg-white/[.03]">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
        className="flex w-full items-center justify-between px-4 py-3.5 text-left">
        <span className="flex items-center gap-2.5 text-sm font-medium"><SlidersHorizontal size={16} className="text-accent" /> Clip settings
          <span className="text-xs font-normal text-zinc-500">length, captions, watermark, framing</span></span>
        <ChevronDown size={18} className={`text-zinc-400 transition ${open ? 'rotate-180' : ''}`} />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <div className="grid gap-6 border-t border-line p-4 sm:grid-cols-2">
              <Field label="Clip length" hint="Shortest and longest clip">
                <Slider value={v.min_len} min={10} max={Math.min(90, v.max_len)} step={5} onChange={(n) => set('min_len', n)} format={(n) => `${n}s min`} />
                <Slider value={v.max_len} min={Math.max(20, v.min_len)} max={120} step={5} onChange={(n) => set('max_len', n)} format={(n) => `${n}s max`} />
              </Field>
              <Field label="Spoken language" hint="Pick it if auto-detect gets it wrong">
                <select className={inputClass} aria-label="Spoken language" value={value.language ?? ''} onChange={(e) => set('language', e.target.value || undefined)}>
                  {LANGUAGES.map(([code, name]) => <option key={code} value={code} className="bg-ink">{name}</option>)}
                </select>
              </Field>
              <Field label="Number of clips" hint="Automatic is about one clip per 4 minutes">
                <Toggle checked={auto} onChange={(a) => set('max_clips', a ? undefined : 5)} label="Automatic" />
                {!auto && <Slider value={v.max_clips} min={1} max={20} onChange={(n) => set('max_clips', n)} format={(n) => `${n} clips`} />}
              </Field>
              <Field label="Quality bar" hint="Lower = more clips, but weaker ones">
                <Slider value={v.min_score} min={3} max={9} step={0.5} onChange={(n) => set('min_score', n)} format={(n) => `${n}/10`} />
              </Field>
              <Field label="Frame" hint="Output shape">
                <Segmented label="Aspect" value={v.aspect} onChange={(a) => set('aspect', a)}
                  options={[{ value: '9:16', label: 'Vertical 9:16' }, { value: '16:9', label: 'Wide' }]} />
              </Field>
              <Field label="Who to follow" hint="Speaker uses voice + mouth movement">
                <Segmented label="Focus" value={v.focus} onChange={(f) => set('focus', f)}
                  options={[{ value: 'speaker', label: 'Speaker' }, { value: 'pair', label: 'Pair of faces' }]} />
              </Field>
              <Field label="Captions position">
                <Segmented label="Caption position" value={v.caption_position} onChange={(c) => set('caption_position', c)}
                  options={[{ value: 'top', label: 'Top' }, { value: 'middle', label: 'Middle' }, { value: 'bottom', label: 'Bottom' }]} />
              </Field>
              <Field label="Watermark text" hint="Leave empty for the default">
                <Toggle checked={value.watermark_text !== ''} onChange={(on) => set('watermark_text', on ? undefined : '')} label="Show watermark" />
                <input className={inputClass} maxLength={40} placeholder="clipsome" value={value.watermark_text ?? ''}
                  onChange={(e) => set('watermark_text', e.target.value)} />
                <Segmented label="Watermark position" value={v.watermark_position} onChange={(p) => set('watermark_position', p)}
                  options={[{ value: 'top-left', label: 'TL' }, { value: 'top-right', label: 'TR' }, { value: 'bottom-left', label: 'BL' }, { value: 'bottom-right', label: 'BR' }]} />
                <Slider value={v.watermark_opacity} min={0.2} max={1} step={0.1} onChange={(n) => set('watermark_opacity', n)} format={(n) => `${Math.round(n * 100)}%`} />
              </Field>
              <div className="space-y-1">
                <Toggle checked={v.captions} onChange={(c) => set('captions', c)} label="Burn in captions" hint="Word-by-word subtitles" />
                <Toggle checked={v.split_layout} onChange={(c) => set('split_layout', c)} label="Smart layouts" hint="Video-call stack, game + webcam" />
                <Toggle checked={v.analysis} onChange={(c) => set('analysis', c)} label="Analyse the whole video first" hint="Clip topic by topic" />
                <Toggle checked={v.review} onChange={(c) => set('review', c)} label="AI review of picks" hint="A second model checks each clip" />
                <Toggle checked={v.subtitles === 'auto'} onChange={(c) => set('subtitles', c ? 'auto' : 'keep')} label="Hide subtitles in the source" hint="Experimental" />
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
