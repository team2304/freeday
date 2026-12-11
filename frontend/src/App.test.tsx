import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import App from './App'

test('shows loading while the health call is pending', () => {
  vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})))
  render(<App />)
  expect(screen.getByRole('status')).toHaveTextContent('Checking the API')
})

test('shows ok when the API answers', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ status: 'ok' }))
  vi.stubGlobal('fetch', fetchMock)
  render(<App />)
  expect(await screen.findByText('API: ok')).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith('/api/health')
})

test('shows an error when the API fails', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('no', { status: 502 })))
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('API is not reachable')
})
