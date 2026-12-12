import type { Availability } from '../../lib/format'

const TONES: Record<Availability['tone'], string> = {
  open: 'text-stone',
  low: 'bg-ink px-1.5 py-0.5 text-lime',
  closed: 'border border-stone/50 px-1.5 py-0.5 text-stone',
}

export function AvailabilityTag({ availability }: { availability: Availability }) {
  return <span className={`rounded-sm font-display text-xs ${TONES[availability.tone]}`}>{availability.label}</span>
}
