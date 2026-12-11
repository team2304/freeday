import { Link } from 'react-router'
import { useState } from 'react'
import { useContainers, type SortOrder } from '../api/data'
import type { ContainerRow, Status } from '../api/types'
import { STATUS } from '../components/status'

const MISSING = 'missing'

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-gray-600">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function freeDaysText(row: ContainerRow) {
  if (row.free_days === null) return MISSING
  const source = row.free_days_source === 'user' ? 'your override' : 'rule'
  return `${row.free_days} (${source})`
}

function ContainerCard({ row }: { row: ContainerRow }) {
  const status = STATUS[row.status]
  const daysLeft =
    row.days_left === null ? (row.status === 'closed' ? 'not applicable' : MISSING) : row.days_left
  return (
    <li className="rounded border border-gray-300 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link to={`/shipments/${row.shipment_id}`} className="font-mono font-semibold underline">
          {row.number}
        </Link>
        <span className={`rounded border px-2 py-0.5 text-sm font-medium ${status.style}`}>
          <span aria-hidden="true">{status.icon} </span>
          {status.label}
        </span>
      </div>
      <p className="text-sm text-gray-700">
        {row.carrier}, B/L {row.bl_number}
        {row.pod_code ? `, discharge port ${row.pod_code}` : ''}
      </p>
      <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
        <Fact label="Free days">{freeDaysText(row)}</Fact>
        <Fact label="Last free day">{row.last_free_day ?? MISSING}</Fact>
        <Fact label="Days left">{daysLeft}</Fact>
        <Fact label="Chargeable days">{row.chargeable_days ?? MISSING}</Fact>
        <Fact label="Cost so far">
          {row.cost === null ? MISSING : `${row.cost} ${row.currency}`}
        </Fact>
        <Fact label="Date used">{row.today}</Fact>
      </dl>
      {row.timezone_assumed && (
        <p className="mt-1 text-sm text-gray-700">
          Port timezone unknown: today is the UTC date, so this may be a day off.
        </p>
      )}
    </li>
  )
}

export default function DashboardPage() {
  const [status, setStatus] = useState<Status | ''>('')
  const [sort, setSort] = useState<SortOrder>('urgency')
  const containers = useContainers(status, sort)

  return (
    <main>
      <h1 className="mt-6 text-2xl font-semibold">Dashboard</h1>
      <div className="mt-3 flex flex-wrap gap-4">
        <label className="block">
          <span className="block font-medium">Status</span>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as Status | '')}
            className="rounded border border-gray-400 px-2 py-1"
          >
            <option value="">All</option>
            {Object.entries(STATUS).map(([value, { label }]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="block font-medium">Sort by</span>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as SortOrder)}
            className="rounded border border-gray-400 px-2 py-1"
          >
            <option value="urgency">Urgency</option>
            <option value="last_free_day">Last free day</option>
            <option value="cost">Cost (per currency)</option>
          </select>
        </label>
      </div>

      {containers.isPending && <p role="status">Loading…</p>}
      {containers.isError && <p role="alert">{containers.error.message}</p>}
      {containers.data?.length === 0 && (
        <p className="mt-6">
          {status
            ? 'No containers with this status.'
            : 'No containers yet. Add a shipment with its containers, then add a free-time rule so the free days and costs can be worked out.'}
        </p>
      )}
      {containers.data?.length === 0 && !status && (
        <p className="mt-2 flex gap-4">
          <Link to="/shipments/new" className="underline">
            Add a shipment
          </Link>
          <Link to="/rules" className="underline">
            Add a rule
          </Link>
        </p>
      )}
      <ul className="mt-4 space-y-3">
        {containers.data?.map((row) => (
          <ContainerCard key={row.id} row={row} />
        ))}
      </ul>
    </main>
  )
}
