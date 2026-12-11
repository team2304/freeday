import { Link } from 'react-router'
import { useShipments } from '../api/data'

export default function ShipmentsPage() {
  const shipments = useShipments()
  return (
    <main>
      <div className="mt-6 flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Shipments</h1>
        <Link to="/shipments/new" className="rounded bg-blue-700 px-3 py-2 text-white">
          New shipment
        </Link>
      </div>
      {shipments.isPending && <p role="status">Loading…</p>}
      {shipments.isError && <p role="alert">{shipments.error.message}</p>}
      {shipments.data?.length === 0 && <p className="mt-4">No shipments yet.</p>}
      <ul className="mt-4 space-y-2">
        {shipments.data?.map((s) => (
          <li key={s.id}>
            <Link to={`/shipments/${s.id}`} className="underline">
              {s.carrier}, B/L {s.bl_number}
            </Link>
            {s.pod_code && <span className="text-gray-700"> (to {s.pod_code})</span>}
          </li>
        ))}
      </ul>
    </main>
  )
}
