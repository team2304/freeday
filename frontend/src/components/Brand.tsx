/** The FreeDay wordmark: a container end (doors and locking bars) beside the name. */
export default function Brand({ className = '' }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <svg viewBox="0 0 32 24" className="h-6 w-8" aria-hidden="true">
        <rect x="1" y="1" width="30" height="22" rx="1.5" fill="var(--color-signal)" />
        <g stroke="var(--color-ink)" strokeWidth="1.6" strokeLinecap="round">
          <line x1="16" y1="3.5" x2="16" y2="20.5" />
          <line x1="8" y1="4" x2="8" y2="20" />
          <line x1="12" y1="4" x2="12" y2="20" />
          <line x1="20" y1="4" x2="20" y2="20" />
          <line x1="24" y1="4" x2="24" y2="20" />
        </g>
      </svg>
      <span className="font-display text-2xl leading-none font-extrabold tracking-wider uppercase">
        Free<span className="text-signal">Day</span>
      </span>
    </span>
  )
}
