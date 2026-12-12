import type { Options } from './api'

export const DEFAULT_OPTIONS: Required<Pick<Options, 'min_len' | 'max_len' | 'min_score' | 'review' | 'captions' | 'caption_position' | 'watermark_position' | 'watermark_opacity' | 'split_layout' | 'focus' | 'analysis' | 'subtitles' | 'aspect'>> & Options = {
  min_len: 20, max_len: 60, min_score: 6, review: true, captions: true, caption_position: 'bottom',
  watermark_position: 'top-right', watermark_opacity: 0.7, split_layout: true, focus: 'speaker',
  analysis: true, subtitles: 'keep', aspect: '9:16',
}
