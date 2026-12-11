import type { Status } from '../api/types'

/** Urgency is always spelled out in words; the icon and colour only add to it. */
export const STATUS: Record<Status, { label: string; icon: string; style: string }> = {
  overdue: { label: 'Overdue', icon: '⚠', style: 'border-red-700 bg-red-50 text-red-900' },
  at_risk: { label: 'At risk', icon: '⏳', style: 'border-amber-700 bg-amber-50 text-amber-900' },
  needs_discharge_date: {
    label: 'Needs discharge date',
    icon: '✎',
    style: 'border-gray-600 bg-gray-50 text-gray-900',
  },
  needs_rule: {
    label: 'Needs rule',
    icon: '✎',
    style: 'border-gray-600 bg-gray-50 text-gray-900',
  },
  safe: { label: 'Safe', icon: '✓', style: 'border-green-700 bg-green-50 text-green-900' },
  closed: { label: 'Closed', icon: '■', style: 'border-gray-500 bg-white text-gray-800' },
}
