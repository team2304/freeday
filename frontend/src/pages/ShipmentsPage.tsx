import { Link } from 'react-router'
import { useShipments } from '../api/data'

export default function ShipmentsPage() {
  const shipments = useShipments()
  return (
    <main>
      <div className="mt-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Manifest</p>
          <h1 className="page-title mt-1">Shipments</h1>
        </div>
        <Link to="/shipments/new" className="btn btn-primary">
          New shipment
        </Link>
      </div>
      {shipments.isPending && (
        <p role="status" className="muted mt-6">
          Loading…
        </p>
      )}
      {shipments.isError && (
        <p role="alert" className="alert-error mt-6">
          {shipments.error.message}
        </p>
      )}
      {shipments.data?.length === 0 && <p className="card mt-6 border-dashed">No shipments yet.</p>}
      {shipments.data && shipments.data.length > 0 && (
        <ul className="mt-6 divide-y divide-rule overflow-hidden rounded-sm border border-rule bg-sheet">
          {shipments.data.map((s) => (
            <li key={s.id}>
              <Link
                to={`/shipments/${s.id}`}
                className="group flex flex-wrap items-center justify-between gap-2 px-4 py-3 transition-colors hover:bg-paper"
              >
                <span className="font-semibold group-hover:text-signal-ink">
                  {s.carrier}, B/L {s.bl_number}
                </span>
                {s.pod_code && <span className="muted font-mono">to {s.pod_code}</span>}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </main>
  )
}
