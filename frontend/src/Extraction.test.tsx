import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'
import type { Job } from './api/extraction'
import { callsTo, fakeApi, renderAt, user } from './test/fakeApi'

const invited = { ...user, can_extract: true }
const me = (u = invited) => ({ 'GET /api/auth/me': () => Response.json(u) })

function job(extra: Partial<Job> = {}): Job {
  return {
    id: 5,
    document_id: 9,
    status: 'needs_review',
    attempts: 1,
    error_code: null,
    message: null,
    model: 'fake',
    prompt_version: 'bl-v1',
    fields: {
      carrier: 'SAMPLE OCEAN LINE',
      bl_number: 'SOL1',
      vessel: null,
      voyage: null,
      pol_code: 'CNSHA',
      pod_code: 'INNSA',
      containers: [
        { number: 'SOLU1000011', iso_type: '22G1' },
        { number: 'TGHU 123456 7', iso_type: null },
      ],
    },
    warnings: [{ field: 'containers.1.number', message: 'Not a valid ISO 6346 container number.' }],
    ...extra,
  }
}

test('an upload error from the server is shown', async () => {
  fakeApi({
    ...me(),
    'GET /api/documents': () => Response.json([]),
    'POST /api/documents': () =>
      Response.json({ detail: 'A B/L must have 1 to 3 pages.' }, { status: 422 }),
  })
  renderAt('/documents')
  const input = await screen.findByLabelText('Bill of Lading')
  await userEvent.upload(input, new File(['%PDF-'], 'x.pdf', { type: 'application/pdf' }))
  await userEvent.click(screen.getByRole('button', { name: 'Upload and read' }))
  expect(await screen.findByText('A B/L must have 1 to 3 pages.')).toBeInTheDocument()
})

test('without an invite the page offers to redeem one', async () => {
  const fetchMock = fakeApi({
    ...me(user),
    'GET /api/documents': () => Response.json([]),
    'POST /api/auth/invite': () => Response.json(invited),
  })
  renderAt('/documents')
  await userEvent.type(await screen.findByLabelText('Invite code'), 'abc')
  await userEvent.click(screen.getByRole('button', { name: 'Use invite code' }))
  expect(await screen.findByLabelText('Bill of Lading')).toBeInTheDocument()
  expect(callsTo(fetchMock, 'POST', '/api/auth/invite')).toEqual([{ code: 'abc' }])
})

test('polling stops at needs_review and warnings sit beside their field', async () => {
  let calls = 0
  fakeApi({
    ...me(),
    'GET /api/jobs/5': () => {
      calls += 1
      return Response.json(calls === 1 ? job({ status: 'processing', fields: null }) : job())
    },
  })
  renderAt('/jobs/5')
  expect(await screen.findByText('Status: Being read now')).toBeInTheDocument()
  expect(
    await screen.findByText('Status: Ready for your review', {}, { timeout: 4000 }),
  ).toBeInTheDocument()
  const field = screen.getByLabelText('Container number', { selector: '#c1-number' })
  expect(field).toHaveValue('TGHU 123456 7')
  expect(field).toHaveAccessibleDescription(/Check: Not a valid ISO 6346/)
  const seen = calls
  await new Promise((r) => setTimeout(r, 2500))
  expect(calls).toBe(seen)
})

test('confirm posts the reviewed fields and opens the shipment', async () => {
  const fetchMock = fakeApi({
    ...me(),
    'GET /api/jobs/5': () => Response.json(job()),
    'POST /api/jobs/5/confirm': () => Response.json({ shipment_id: 42 }, { status: 201 }),
    'GET /api/shipments/42': () =>
      Response.json({
        id: 42,
        carrier: 'SAMPLE OCEAN LINE',
        bl_number: 'SOL1',
        vessel: null,
        voyage: null,
        pol_code: null,
        pod_code: null,
        eta: null,
        incoterm: null,
        containers: [],
        document_id: 9,
      }),
  })
  renderAt('/jobs/5')
  const number = await screen.findByLabelText('Container number', { selector: '#c1-number' })
  await userEvent.clear(number)
  await userEvent.type(number, 'SOLU1000027')
  await userEvent.click(screen.getByRole('button', { name: 'Confirm and create shipment' }))
  expect(await screen.findByText('From a reviewed B/L.')).toBeInTheDocument()
  const [body] = callsTo(fetchMock, 'POST', '/api/jobs/5/confirm')
  expect(body.containers[1]).toEqual({
    number: 'SOLU1000027',
    iso_type: null,
    discharge_date: null,
  })
})

test('a failed job offers to try again and to enter by hand', async () => {
  const fetchMock = fakeApi({
    ...me(),
    'GET /api/jobs/5': () =>
      Response.json(job({ status: 'failed', message: 'Quota used up.', fields: null })),
    'POST /api/jobs/5/retry': () => Response.json(job({ id: 6, status: 'queued' })),
    'GET /api/jobs/6': () => Response.json(job({ id: 6, status: 'queued', fields: null })),
  })
  renderAt('/jobs/5')
  expect(await screen.findByText('Quota used up.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Enter by hand' })).toHaveAttribute(
    'href',
    '/shipments/new',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('Status: Waiting to be read')).toBeInTheDocument()
  expect(callsTo(fetchMock, 'POST', '/api/jobs/5/retry')).toHaveLength(1)
})
