import type { Status } from '../api/types'
import type { JobStatus } from '../api/extraction'

/**
 * Urgency is always spelled out in words; the icon and colour only add to it.
 * `style` is the badge, `stripe` the bar down the left of a container card.
 */
export const STATUS: Record<
  Status,
  { label: string; icon: string; style: string; stripe: string }
> = {
  overdue: {
    label: 'Overdue',
    icon: '⚠',
    style: 'border-red-800 bg-red-700 text-white',
    stripe: 'bg-red-700',
  },
  at_risk: {
    label: 'At risk',
    icon: '⏳',
    style: 'border-amber-700 bg-amber-100 text-amber-950',
    stripe: 'bg-amber-500',
  },
  needs_discharge_date: {
    label: 'Needs discharge date',
    icon: '✎',
    style: 'border-harbor/60 bg-sky-50 text-harbor',
    stripe: 'bg-harbor/50',
  },
  needs_rule: {
    label: 'Needs rule',
    icon: '✎',
    style: 'border-harbor/60 bg-sky-50 text-harbor',
    stripe: 'bg-harbor/50',
  },
  safe: {
    label: 'Safe',
    icon: '✓',
    style: 'border-emerald-800 bg-emerald-50 text-emerald-900',
    stripe: 'bg-emerald-700',
  },
  closed: {
    label: 'Closed',
    icon: '■',
    style: 'border-rule bg-paper text-ink-soft',
    stripe: 'bg-rule',
  },
}

/** Badge colours for an extraction job; the words come from STATUS_WORDS. */
export const JOB_STYLE: Record<JobStatus, string> = {
  queued: 'border-rule bg-paper text-ink-soft',
  processing: 'border-harbor/60 bg-sky-50 text-harbor',
  needs_review: 'border-amber-700 bg-amber-100 text-amber-950',
  confirmed: 'border-emerald-800 bg-emerald-50 text-emerald-900',
  failed: 'border-red-800 bg-red-50 text-red-900',
}
