import { useEffect, useState } from 'react'

type Health = 'loading' | 'ok' | 'error'

const DOT: Record<Health, string> = {
  loading: 'bg-amber-500 animate-pulse',
  ok: 'bg-emerald-600',
  error: 'bg-red-700',
}

export default function HealthStatus() {
  const [health, setHealth] = useState<Health>('loading')

  useEffect(() => {
    fetch('/api/health')
      .then((response) => setHealth(response.ok ? 'ok' : 'error'))
      .catch(() => setHealth('error'))
  }, [])

  return (
    <div className="flex items-center gap-2 font-mono text-xs text-ink-soft">
      <span className={`h-2 w-2 rounded-full ${DOT[health]}`} aria-hidden="true" />
      {health === 'loading' && <p role="status">Checking the API…</p>}
      {health === 'ok' && <p>API: ok</p>}
      {health === 'error' && <p role="alert">API is not reachable.</p>}
    </div>
  )
}
