import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import App from '../App'
import { createQueryClient } from '../api/queryClient'

export const user = { id: 1, email: 'ops@example.com', is_demo: false, can_extract: false }
export const notLoggedIn = () => Response.json({ detail: 'Not logged in.' }, { status: 401 })

/**
 * Fake the API: one handler per "METHOD /path" (the query string is ignored); anything else is
 * a healthy health check.
 */
export function fakeApi(handlers: Record<string, (init?: RequestInit) => Response>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const handler = handlers[`${init?.method ?? 'GET'} ${url.split('?')[0]}`]
    return handler ? handler(init) : Response.json({ status: 'ok' })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

export function renderAt(path: string) {
  render(
    <QueryClientProvider client={createQueryClient({ retry: false })}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

/** The calls made to one endpoint, with their JSON bodies. */
export function callsTo(fetchMock: ReturnType<typeof fakeApi>, method: string, url: string) {
  return fetchMock.mock.calls
    .filter(([u, init]) => u.split('?')[0] === url && (init?.method ?? 'GET') === method)
    .map(([, init]) => (init?.body ? JSON.parse(init.body as string) : undefined))
}
