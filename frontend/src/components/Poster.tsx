import type { ReactElement } from 'react'

/**
 * A generated poster for an event: the same category and code always draw the same image,
 * so posters work as recognisable identities without stock photos or random gradients.
 * Each category has one motif and one palette; a hash of the event code varies the
 * composition within it. Purely decorative: the event's details are always given as text.
 */

const INK = '#11110F'
const IVORY = '#F3F0E8'
const LAVENDER = '#B9A7E8'
const TERRACOTTA = '#C86B4A'

const W = 300
const H = 400

/** FNV-1a: a small, stable hash; good enough to vary a composition. */
function hash(text: string): number {
  let h = 0x811c9dc5
  for (let i = 0; i < text.length; i += 1) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  return h >>> 0
}

/** A deterministic sequence of numbers in [0, 1) seeded by the code. */
function numbers(seed: number): () => number {
  let state = seed || 1
  return () => {
    state ^= state << 13
    state ^= state >>> 17
    state ^= state << 5
    return ((state >>> 0) % 10_000) / 10_000
  }
}

type Motif = (next: () => number) => { background: string; shapes: ReactElement[] }

const MOTIFS = {
  // Concentric rings: sound spreading from a stage.
  concert: (next) => {
    const cx = 60 + next() * 180
    const cy = 90 + next() * 170
    const rings = Array.from({ length: 9 }, (_, i) => (
      <circle key={i} cx={cx} cy={cy} r={22 + i * 26} fill="none" stroke={LAVENDER} strokeWidth={i % 3 === 0 ? 6 : 2} />
    ))
    return { background: INK, shapes: [...rings, <circle key="dot" cx={cx} cy={cy} r={12} fill={TERRACOTTA} />] }
  },
  // A ruled grid with one highlighted cell: the agenda.
  conference: (next) => {
    const lines = Array.from({ length: 11 }, (_, i) => (
      <line key={`h${i}`} x1={0} x2={W} y1={30 + i * 34} y2={30 + i * 34} stroke={INK} strokeWidth={1.5} />
    ))
    const columns = Array.from({ length: 4 }, (_, i) => (
      <line key={`v${i}`} x1={60 + i * 60} x2={60 + i * 60} y1={0} y2={H} stroke={INK} strokeWidth={1.5} />
    ))
    const col = Math.floor(next() * 4)
    const row = Math.floor(next() * 9)
    return {
      background: IVORY,
      shapes: [
        ...lines,
        ...columns,
        <rect key="slot" x={60 + col * 60 - 60} y={30 + row * 34} width={120} height={68} fill={TERRACOTTA} />,
      ],
    }
  },
  // Running-track lanes at an angle.
  sports: (next) => {
    const angle = -25 + next() * 50
    const lanes = Array.from({ length: 8 }, (_, i) => (
      <rect key={i} x={-200} y={-100 + i * 70} width={700} height={i % 2 ? 26 : 12} fill={i % 2 ? TERRACOTTA : IVORY} />
    ))
    return {
      background: INK,
      shapes: [
        <g key="lanes" transform={`rotate(${angle} ${W / 2} ${H / 2})`}>
          {lanes}
        </g>,
      ],
    }
  },
  // Nested proscenium arches: a curtain opening.
  theatre: (next) => {
    const depth = 5 + Math.floor(next() * 3)
    const arches = Array.from({ length: depth }, (_, i) => {
      const inset = 20 + i * 22
      const top = 70 + i * 26
      return (
        <path
          key={i}
          d={`M ${inset} ${H} V ${top + 60} Q ${inset} ${top} ${W / 2} ${top} Q ${W - inset} ${top} ${W - inset} ${top + 60} V ${H}`}
          fill="none"
          stroke={i === depth - 1 ? TERRACOTTA : INK}
          strokeWidth={i === depth - 1 ? 8 : 3}
        />
      )
    })
    return { background: LAVENDER, shapes: arches }
  },
  // Bubbles of different sizes: a room laughing.
  comedy: (next) => {
    const bubbles = Array.from({ length: 14 }, (_, i) => (
      <circle
        key={i}
        cx={next() * W}
        cy={next() * H}
        r={10 + next() * 46}
        fill={i % 3 === 0 ? LAVENDER : 'none'}
        stroke={INK}
        strokeWidth={3}
      />
    ))
    return { background: TERRACOTTA, shapes: bubbles }
  },
  // Offset stacked blocks: things being made.
  workshop: (next) => {
    const blocks = Array.from({ length: 7 }, (_, i) => {
      const width = 90 + next() * 140
      return (
        <rect
          key={i}
          x={20 + next() * (W - width - 40)}
          y={40 + i * 48}
          width={width}
          height={36}
          fill={i % 3 === 0 ? TERRACOTTA : i % 3 === 1 ? LAVENDER : 'none'}
          stroke={INK}
          strokeWidth={3}
        />
      )
    })
    return { background: IVORY, shapes: blocks }
  },
} satisfies Record<string, Motif>

function motifFor(category: string): Motif {
  return category in MOTIFS ? MOTIFS[category as keyof typeof MOTIFS] : MOTIFS.conference
}

export function Poster({
  code,
  category,
  className = '',
}: {
  code: string
  category: string
  className?: string
}) {
  const { background, shapes } = motifFor(category)(numbers(hash(`${category}:${code}`)))
  const dark = background === INK
  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className={`block h-auto ${className}`}
      role="presentation"
      aria-hidden="true"
      preserveAspectRatio="xMidYMid slice"
    >
      <rect width={W} height={H} fill={background} />
      {shapes}
      <rect x={0} y={H - 44} width={W} height={44} fill={dark ? IVORY : INK} />
      <text
        x={16}
        y={H - 16}
        fill={dark ? INK : IVORY}
        fontFamily="ui-monospace, Menlo, monospace"
        fontSize={15}
        letterSpacing="0.06em"
      >
        {code}
      </text>
    </svg>
  )
}
