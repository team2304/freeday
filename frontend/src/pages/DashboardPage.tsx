import { Link } from 'react-router'
import { useState } from 'react'
import { useContainers, type SortOrder } from '../api/data'
import type { ContainerRow, Status } from '../api/types'
import { STATUS } from '../components/status'

const MISSING = 'missing'

function Fact({
  label,
  strong = false,
  children,
}: {
  label: string
  strong?: boolean
  children: React.ReactNode
}) {
  return (
    <div className="border-t border-rule pt-2">
      <dt className="eyebrow">{label}</dt>
      <dd className={`mt-0.5 font-mono ${strong ? 'text-lg font-semibold' : ''}`}>{children}</dd>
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
    <li className="relative overflow-hidden rounded-sm border border-rule bg-sheet py-4 pr-4 pl-6">
      <span className={`absolute inset-y-0 left-0 w-1.5 ${status.stripe}`} aria-hidden="true" />
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link
            to={`/shipments/${row.shipment_id}`}
            className="font-mono text-xl font-semibold tracking-wider text-ink underline decoration-rule decoration-2 underline-offset-4 hover:decoration-signal"
          >
            {row.number}
          </Link>
          <p className="muted mt-1">
            {row.carrier}, B/L {row.bl_number}
            {row.pod_code ? `, discharge port ${row.pod_code}` : ''}
          </p>
        </div>
        <span
          className={`rounded-sm border px-2 py-0.5 text-xs font-bold tracking-wider uppercase ${status.style}`}
        >
          <span aria-hidden="true">{status.icon} </span>
          {status.label}
        </span>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3">
        <Fact label="Days left" strong>
          {daysLeft}
        </Fact>
        <Fact label="Cost so far" strong>
          {row.cost === null ? MISSING : `${row.cost} ${row.currency}`}
        </Fact>
        <Fact label="Last free day">{row.last_free_day ?? MISSING}</Fact>
        <Fact label="Free days">{freeDaysText(row)}</Fact>
        <Fact label="Chargeable days">{row.chargeable_days ?? MISSING}</Fact>
        <Fact label="Date used">{row.today}</Fact>
      </dl>
      {row.timezone_assumed && (
        <p className="mt-3 text-sm text-amber-900">
          Port timezone unknown: today is the UTC date, so this may be a day off.
        </p>
      )}
    </li>
  )
}

/** How many containers are in each state, most urgent first. */
function Summary({ rows }: { rows: ContainerRow[] }) {
  const order: Status[] = ['overdue', 'at_risk', 'safe', 'closed']
  const needsInput = rows.filter(
    (r) => r.status === 'needs_rule' || r.status === 'needs_discharge_date',
  ).length
  const tiles = [
    ...order.map((s) => ({
      key: s,
      label: STATUS[s].label,
      count: rows.filter((r) => r.status === s).length,
      stripe: STATUS[s].stripe,
    })),
    { key: 'input', label: 'Needs input', count: needsInput, stripe: STATUS.needs_rule.stripe },
  ]
  return (
    <dl className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-sm border border-rule bg-rule sm:grid-cols-5">
      {tiles.map((t) => (
        <div key={t.key} className="relative bg-sheet px-4 py-3 last:col-span-2 sm:last:col-span-1">
          <span className={`absolute inset-x-0 top-0 h-1 ${t.stripe}`} aria-hidden="true" />
          <dt className="eyebrow">{t.label}</dt>
          <dd className="font-display text-4xl leading-tight font-extrabold">{t.count}</dd>
        </div>
      ))}
    </dl>
  )
}

export default function DashboardPage() {
  const [status, setStatus] = useState<Status | ''>('')
  const [sort, setSort] = useState<SortOrder>('urgency')
  const containers = useContainers(status, sort)

  return (
    <main>
      <p className="eyebrow mt-8">Demurrage watch</p>
      <h1 className="page-title mt-1">Dashboard</h1>
      {!status && containers.data && containers.data.length > 0 && (
        <Summary rows={containers.data} />
      )}
      <div className="mt-6 flex flex-wrap items-end gap-4 border-b border-rule pb-4">
        <label className="block">
          <span className="label">Status</span>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as Status | '')}
            className="input w-auto py-1.5"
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
          <span className="label">Sort by</span>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as SortOrder)}
            className="input w-auto py-1.5"
          >
            <option value="urgency">Urgency</option>
            <option value="last_free_day">Last free day</option>
            <option value="cost">Cost (per currency)</option>
          </select>
        </label>
      </div>

      {containers.isPending && (
        <p role="status" className="muted mt-6">
          Loadingâ€¦
        </p>
      )}
      {containers.isError && (
        <p role="alert" className="alert-error mt-6">
          {containers.error.message}
        </p>
      )}
      {containers.data?.length === 0 && (
        <div className="card mt-6 border-dashed">
          <p>
            {status
              ? 'No containers with this status.'
              : 'No containers yet. Add a shipment with its containers, then add a free-time rule so the free days and costs can be worked out.'}
          </p>
          {!status && (
            <p className="mt-4 flex flex-wrap gap-3">
              <Link to="/shipments/new" className="btn btn-primary">
                Add a shipment
              </Link>
              <Link to="/rules" className="btn btn-secondary">
                Add a rule
              </Link>
            </p>
          )}
        </div>
      )}
      <ul className="mt-6 space-y-3">
        {containers.data?.map((row) => (
          <ContainerCard key={row.id} row={row} />
        ))}
      </ul>
    </main>
  )
}
