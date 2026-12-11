import { useEffect, useState } from 'react'

type Health = 'loading' | 'ok' | 'error'

export default function App() {
  const [health, setHealth] = useState<Health>('loading')

  useEffect(() => {
    fetch('/api/health')
      .then((response) => setHealth(response.ok ? 'ok' : 'error'))
      .catch(() => setHealth('error'))
  }, [])

  return (
    <main className="mx-auto max-w-md p-8">
      <h1 className="text-2xl font-semibold">FreeDay</h1>
      {health === 'loading' && <p role="status">Checking the API…</p>}
      {health === 'ok' && <p>API: ok</p>}
      {health === 'error' && <p role="alert">API is not reachable.</p>}
    </main>
  )
}
