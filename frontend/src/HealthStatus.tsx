import { useEffect, useState } from 'react'

type Health = 'loading' | 'ok' | 'error'

export default function HealthStatus() {
  const [health, setHealth] = useState<Health>('loading')

  useEffect(() => {
    fetch('/api/health')
      .then((response) => setHealth(response.ok ? 'ok' : 'error'))
      .catch(() => setHealth('error'))
  }, [])

  return (
    <div className="text-sm text-gray-600">
      {health === 'loading' && <p role="status">Checking the API…</p>}
      {health === 'ok' && <p>API: ok</p>}
      {health === 'error' && <p role="alert">API is not reachable.</p>}
    </div>
  )
}
