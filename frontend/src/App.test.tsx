import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import App from './App'

const user = { id: 1, email: 'ops@example.com', is_demo: false, can_extract: false }
const notLoggedIn = () => Response.json({ detail: 'Not logged in.' }, { status: 401 })

/** Fake the API: one handler per "METHOD /path"; anything else is a healthy health check. */
function fakeApi(handlers: Record<string, () => Response>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const handler = handlers[`${init?.method ?? 'GET'} ${url}`]
    return handler ? handler() : Response.json({ status: 'ok' })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

async function submit(button: string, email = user.email, password = 'correct-horse-battery') {
  await userEvent.type(await screen.findByLabelText('Email'), email)
  await userEvent.type(screen.getByLabelText('Password'), password)
  await userEvent.click(screen.getByRole('button', { name: button }))
}

test('a visitor without a session is sent from the dashboard to login', async () => {
  fakeApi({ 'GET /api/auth/me': notLoggedIn })
  renderAt('/')

  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Dashboard' })).not.toBeInTheDocument()
  expect(screen.getByText(/can take about a minute/)).toBeInTheDocument()
})

test('a logged-in user sees the dashboard, also when opening /login', async () => {
  fakeApi({ 'GET /api/auth/me': () => Response.json(user) })
  renderAt('/login')

  expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
  expect(screen.getByText(user.email)).toBeInTheDocument()
})

test('an unreachable server is reported instead of showing the login form', async () => {
  fakeApi({ 'GET /api/auth/me': () => new Response('bad gateway', { status: 502 }) })
  renderAt('/')

  expect(await screen.findByText('Cannot reach the server.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
})

test('a failed login shows the server message and stays on the page', async () => {
  fakeApi({
    'GET /api/auth/me': notLoggedIn,
    'POST /api/auth/login': () =>
      Response.json({ detail: 'Wrong email or password.' }, { status: 401 }),
  })
  renderAt('/login')
  await submit('Log in')

  expect(await screen.findByRole('alert')).toHaveTextContent('Wrong email or password.')
  expect(screen.getByRole('heading', { name: 'Log in' })).toBeInTheDocument()
})

test('registering sends the CSRF header and opens the dashboard', async () => {
  const fetchMock = fakeApi({
    'GET /api/auth/me': notLoggedIn,
    'POST /api/auth/register': () => Response.json(user, { status: 201 }),
  })
  renderAt('/register')
  await submit('Create account')

  expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
  const [, init] = fetchMock.mock.calls.find(([url]) => url === '/api/auth/register')!
  expect(init?.headers).toMatchObject({ 'X-FreeDay-CSRF': '1' })
})

test('server field errors appear next to the field', async () => {
  fakeApi({
    'GET /api/auth/me': notLoggedIn,
    'POST /api/auth/register': () =>
      Response.json(
        {
          detail: [{ loc: ['body', 'password'], msg: 'String should have at least 10 characters' }],
        },
        { status: 422 },
      ),
  })
  renderAt('/register')
  await submit('Create account', user.email, 'short')

  expect(await screen.findByText('String should have at least 10 characters')).toBeInTheDocument()
  expect(screen.getByLabelText('Password')).toHaveAttribute('aria-invalid', 'true')
})

test('logout returns to the login page', async () => {
  fakeApi({
    'GET /api/auth/me': () => Response.json(user),
    'POST /api/auth/logout': () => new Response(null, { status: 204 }),
  })
  renderAt('/')
  await userEvent.click(await screen.findByRole('button', { name: 'Log out' }))

  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
})
