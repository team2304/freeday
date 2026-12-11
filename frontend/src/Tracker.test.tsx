import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { ContainerRow, Status } from './api/types'
import { callsTo, fakeApi, renderAt, user } from './test/fakeApi'

const loggedIn = { 'GET /api/auth/me': () => Response.json(user) }

function row(status: Status, number: string, extra: Partial<ContainerRow> = {}): ContainerRow {
  return {
    id: 1,
    number,
    iso_type: null,
    discharge_date: '2026-05-01',
    gate_out_date: null,
    free_days_override: null,
    shipment_id: 7,
    bl_number: 'BL1',
    carrier: 'BLUE WAVE',
    vessel: null,
    pod_code: 'INNSA',
    status,
    free_days: 5,
    free_days_source: 'rule',
    last_free_day: '2026-05-05',
    days_left: -5,
    chargeable_days: 5,
    cost: '400.00',
    currency: 'USD',
    today: '2026-05-10',
    timezone_assumed: false,
    ...extra,
  }
}

const unknown = {
  free_days: null,
  free_days_source: null,
  last_free_day: null,
  days_left: null,
  chargeable_days: null,
  cost: null,
  currency: null,
}

test('every status is shown as a word, and unknown values say missing', async () => {
  fakeApi({
    ...loggedIn,
    'GET /api/containers': () =>
      Response.json([
        row('overdue', 'AAAU0000001'),
        row('at_risk', 'AAAU0000002', { days_left: 2 }),
        row('safe', 'AAAU0000003', { days_left: 9, cost: '0.00' }),
        row('closed', 'AAAU0000004', { days_left: null, gate_out_date: '2026-05-03' }),
        row('needs_discharge_date', 'AAAU0000005', { ...unknown, discharge_date: null }),
        row('needs_rule', 'AAAU0000006', {
          ...unknown,
          free_days: 3,
          free_days_source: 'user',
          timezone_assumed: true,
        }),
      ]),
  })
  renderAt('/')

  const items = await screen.findAllByRole('listitem')
  expect(items).toHaveLength(6)
  const text = items.map((item) => item.textContent)
  for (const word of [
    'Overdue',
    'At risk',
    'Safe',
    'Closed',
    'Needs discharge date',
    'Needs rule',
  ]) {
    expect(text.some((t) => t?.includes(word))).toBe(true)
  }
  expect(within(items[0]).getByText('400.00 USD')).toBeInTheDocument()
  expect(within(items[0]).getByText('5 (rule)')).toBeInTheDocument()
  expect(within(items[4]).getAllByText('missing').length).toBeGreaterThanOrEqual(4)
  expect(within(items[4]).queryByText('0')).not.toBeInTheDocument()
  expect(within(items[5]).getByText('3 (your override)')).toBeInTheDocument()
  expect(within(items[5]).getByText(/may be a day off/)).toBeInTheDocument()
})

test('the filter and sort are sent to the server', async () => {
  const fetchMock = fakeApi({ ...loggedIn, 'GET /api/containers': () => Response.json([]) })
  renderAt('/')
  await userEvent.selectOptions(await screen.findByLabelText('Status'), 'overdue')
  await userEvent.selectOptions(screen.getByLabelText('Sort by'), 'cost')

  const urls = fetchMock.mock.calls.map(([url]) => url)
  expect(urls).toContain('/api/containers?sort=cost&status=overdue')
  expect(await screen.findByText('No containers with this status.')).toBeInTheDocument()
})

test('an empty dashboard explains the next step', async () => {
  fakeApi({ ...loggedIn, 'GET /api/containers': () => Response.json([]) })
  renderAt('/')

  expect(await screen.findByText(/No containers yet/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Add a shipment' })).toHaveAttribute(
    'href',
    '/shipments/new',
  )
})

test('creating a shipment sends clean values and opens it', async () => {
  const fetchMock = fakeApi({
    ...loggedIn,
    'GET /api/ports': () => Response.json([]),
    'POST /api/shipments': () =>
      Response.json(
        { id: 5, carrier: 'BLUE WAVE', bl_number: 'BL1', containers: [] },
        { status: 201 },
      ),
    'GET /api/shipments/5': () =>
      Response.json({
        id: 5,
        carrier: 'BLUE WAVE',
        bl_number: 'BL1',
        vessel: null,
        voyage: null,
        pol_code: null,
        pod_code: null,
        eta: null,
        incoterm: null,
        containers: [],
      }),
  })
  renderAt('/shipments/new')
  await userEvent.type(await screen.findByLabelText('Carrier'), 'Blue Wave')
  await userEvent.type(screen.getByLabelText('B/L number'), 'BL1')
  await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))

  expect(await screen.findByRole('heading', { name: 'BLUE WAVE, B/L BL1' })).toBeInTheDocument()
  expect(callsTo(fetchMock, 'POST', '/api/shipments')[0]).toMatchObject({
    carrier: 'Blue Wave',
    bl_number: 'BL1',
    vessel: null,
    eta: null,
  })
})

test('server field errors and conflicts are shown on the form', async () => {
  let reply: () => Response = () =>
    Response.json(
      { detail: [{ loc: ['body', 'carrier'], msg: 'String should have at least 1 character' }] },
      { status: 422 },
    )
  fakeApi({
    ...loggedIn,
    'GET /api/ports': () => Response.json([]),
    'POST /api/shipments': () => reply(),
  })
  renderAt('/shipments/new')
  await userEvent.type(await screen.findByLabelText('B/L number'), 'BL1')
  await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))

  expect(await screen.findByText('String should have at least 1 character')).toBeInTheDocument()
  expect(screen.getByLabelText('Carrier')).toHaveAttribute('aria-invalid', 'true')

  reply = () =>
    Response.json(
      { detail: 'You already have a shipment with this carrier and B/L number.' },
      { status: 409 },
    )
  await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('already have a shipment')
})

const detail = {
  id: 5,
  carrier: 'BLUE WAVE',
  bl_number: 'BL1',
  vessel: null,
  voyage: null,
  pol_code: null,
  pod_code: null,
  eta: null,
  incoterm: null,
  containers: [
    {
      id: 9,
      shipment_id: 5,
      number: 'CSQU3054383',
      iso_type: null,
      discharge_date: '2026-05-01',
      gate_out_date: null,
      free_days_override: null,
    },
  ],
}

test('deleting a container asks first', async () => {
  const fetchMock = fakeApi({
    ...loggedIn,
    'GET /api/ports': () => Response.json([]),
    'GET /api/shipments/5': () => Response.json(detail),
    'DELETE /api/containers/9': () => new Response(null, { status: 204 }),
  })
  const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true)
  vi.stubGlobal('confirm', confirm)
  renderAt('/shipments/5')
  const button = await screen.findByRole('button', { name: 'Delete CSQU3054383' })

  await userEvent.click(button)
  expect(callsTo(fetchMock, 'DELETE', '/api/containers/9')).toHaveLength(0)
  await userEvent.click(button)
  expect(callsTo(fetchMock, 'DELETE', '/api/containers/9')).toHaveLength(1)
})

test('adding a container with a gate-out date sends dates as plain strings', async () => {
  const fetchMock = fakeApi({
    ...loggedIn,
    'GET /api/ports': () => Response.json([]),
    'GET /api/shipments/5': () => Response.json(detail),
    'POST /api/shipments/5/containers': () => Response.json({}, { status: 201 }),
  })
  renderAt('/shipments/5')
  await userEvent.type(
    await screen.findByLabelText('Container number', { selector: '#new-number' }),
    'MSCU6639870',
  )
  await userEvent.type(
    screen.getByLabelText('Discharge date', { selector: '#new-discharge_date' }),
    '2026-05-01',
  )
  await userEvent.type(
    screen.getByLabelText('Free days override', { selector: '#new-free_days_override' }),
    '3',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Add container' }))

  await vi.waitFor(() =>
    expect(callsTo(fetchMock, 'POST', '/api/shipments/5/containers')[0]).toEqual({
      number: 'MSCU6639870',
      iso_type: null,
      discharge_date: '2026-05-01',
      gate_out_date: null,
      free_days_override: 3,
    }),
  )
})

test('a rule is sent with its tiers and money as text', async () => {
  const fetchMock = fakeApi({
    ...loggedIn,
    'GET /api/rules': () => Response.json([]),
    'POST /api/rules': () => Response.json({}, { status: 201 }),
  })
  renderAt('/rules')
  await userEvent.type(await screen.findByLabelText('Free days'), '7')
  await userEvent.type(screen.getByLabelText('Tier 1 rate'), '50.10')
  await userEvent.click(screen.getByRole('button', { name: 'Add tier' }))
  await userEvent.type(screen.getByLabelText('Tier 1 to day'), '3')
  await userEvent.type(screen.getByLabelText('Tier 2 rate'), '99.99')
  await userEvent.click(screen.getByRole('button', { name: 'Add rule' }))

  await vi.waitFor(() =>
    expect(callsTo(fetchMock, 'POST', '/api/rules')[0]).toMatchObject({
      carrier: null,
      free_days: 7,
      count_from: 'discharge_day',
      currency: 'USD',
      tiers: [
        { from_day: 1, to_day: 3, daily_rate: '50.10' },
        { from_day: null, to_day: null, daily_rate: '99.99' },
      ],
    }),
  )
})

test('a tier error from the server is shown beside the tiers', async () => {
  fakeApi({
    ...loggedIn,
    'GET /api/rules': () => Response.json([]),
    'POST /api/rules': () =>
      Response.json(
        { detail: [{ loc: ['body', 'tiers'], msg: 'Tier 2 must start at day 4' }] },
        { status: 422 },
      ),
  })
  renderAt('/rules')
  await userEvent.type(await screen.findByLabelText('Free days'), '7')
  await userEvent.click(screen.getByRole('button', { name: 'Add rule' }))

  expect(await screen.findByText('Tier 2 must start at day 4')).toBeInTheDocument()
})

test('a 401 from any request ends the session and shows the login page', async () => {
  let session = true
  fakeApi({
    'GET /api/auth/me': () => (session ? Response.json(user) : new Response('{}', { status: 401 })),
    'GET /api/shipments': () => {
      session = false
      return Response.json({ detail: 'Not logged in.' }, { status: 401 })
    },
  })
  renderAt('/shipments')

  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Shipments' })).not.toBeInTheDocument()
})

test('a 401 in the middle of a session shows the login page without asking /me again', async () => {
  // /me keeps saying "logged in": the 401 from another request alone must end the session.
  const fetchMock = fakeApi({
    ...loggedIn,
    'GET /api/containers': () => Response.json([]),
    'GET /api/rules': () => Response.json({ detail: 'Not logged in.' }, { status: 401 }),
  })
  renderAt('/')
  await screen.findByRole('heading', { name: 'Dashboard' })
  expect(screen.getByText(user.email)).toBeInTheDocument()

  await userEvent.click(screen.getByRole('link', { name: 'Rules' }))

  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  expect(screen.queryByText(user.email)).not.toBeInTheDocument()
  expect(screen.queryByText(/Loading/)).not.toBeInTheDocument()
  // No request loop: the count stays put once the login page shows.
  const calls = callsTo(fetchMock, 'GET', '/api/rules').length
  await new Promise((resolve) => setTimeout(resolve, 200))
  expect(callsTo(fetchMock, 'GET', '/api/rules')).toHaveLength(calls)
  expect(screen.getByRole('heading', { name: 'Log in' })).toBeInTheDocument()
})

test('a server error that is not JSON says the server answered, not that it is unreachable', async () => {
  fakeApi({
    ...loggedIn,
    'GET /api/containers': () => new Response('Internal Server Error', { status: 500 }),
  })
  renderAt('/')

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The server answered with an error (500).',
  )
})

test('a tier error names the tier and marks its input', async () => {
  fakeApi({
    ...loggedIn,
    'GET /api/rules': () => Response.json([]),
    'POST /api/rules': () =>
      Response.json(
        {
          detail: [
            { loc: ['body', 'tiers', 1, 'daily_rate'], msg: 'Input should be a valid decimal' },
          ],
        },
        { status: 422 },
      ),
  })
  renderAt('/rules')
  await userEvent.type(await screen.findByLabelText('Free days'), '7')
  await userEvent.type(screen.getByLabelText('Tier 1 rate'), '50')
  await userEvent.click(screen.getByRole('button', { name: 'Add tier' }))
  await userEvent.type(screen.getByLabelText('Tier 2 rate'), 'lots')
  await userEvent.click(screen.getByRole('button', { name: 'Add rule' }))

  expect(await screen.findByText('Tier 2: Input should be a valid decimal')).toBeInTheDocument()
  expect(screen.getByLabelText('Tier 2 rate')).toHaveAttribute('aria-invalid', 'true')
  expect(screen.getByLabelText('Tier 1 rate')).not.toHaveAttribute('aria-invalid')
  expect(screen.getByLabelText('Tier 2 from day')).not.toHaveAttribute('aria-invalid')
})

test('Try demo logs in without credentials and the banner says it is sample data', async () => {
  let session = false
  const demoUser = { id: 2, email: 'demo-1@demo.invalid', is_demo: true, can_extract: false }
  const fetchMock = fakeApi({
    'GET /api/auth/me': () =>
      session ? Response.json(demoUser) : Response.json({ detail: 'x' }, { status: 401 }),
    'POST /api/auth/demo': () => {
      session = true
      return Response.json(demoUser, { status: 201 })
    },
    'GET /api/containers': () => Response.json([]),
  })
  renderAt('/login')
  await userEvent.click(await screen.findByRole('button', { name: 'Try demo' }))

  expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
  expect(screen.getByText(/Demo account, sample data/)).toBeInTheDocument()
  const [, init] = fetchMock.mock.calls.find(([url]) => url === '/api/auth/demo')!
  expect(init?.headers).toMatchObject({ 'X-FreeDay-CSRF': '1' })
})

test('the demo button is on the register page too, and ordinary accounts have no banner', async () => {
  fakeApi({ 'GET /api/auth/me': () => Response.json({ detail: 'x' }, { status: 401 }) })
  renderAt('/register')
  expect(await screen.findByRole('button', { name: 'Try demo' })).toBeInTheDocument()
})

test('no banner for an ordinary account', async () => {
  fakeApi({ ...loggedIn, 'GET /api/containers': () => Response.json([]) })
  renderAt('/')
  await screen.findByRole('heading', { name: 'Dashboard' })
  expect(screen.queryByText(/Demo account/)).not.toBeInTheDocument()
})

test('a mistyped override is sent as typed, so the server rejects it, not cleared', async () => {
  const fetchMock = fakeApi({
    ...loggedIn,
    'GET /api/ports': () => Response.json([]),
    'GET /api/shipments/5': () => Response.json(detail),
    'POST /api/shipments/5/containers': () =>
      Response.json(
        {
          detail: [{ loc: ['body', 'free_days_override'], msg: 'Input should be a valid integer' }],
        },
        { status: 422 },
      ),
  })
  renderAt('/shipments/5')
  await userEvent.type(
    await screen.findByLabelText('Container number', { selector: '#new-number' }),
    'MSCU6639870',
  )
  await userEvent.type(
    screen.getByLabelText('Free days override', { selector: '#new-free_days_override' }),
    'abc',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Add container' }))

  expect(await screen.findByText('Input should be a valid integer')).toBeInTheDocument()
  expect(callsTo(fetchMock, 'POST', '/api/shipments/5/containers')[0].free_days_override).toBe(
    'abc',
  )
})
