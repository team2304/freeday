import { useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { toInt } from '../api/numbers'
import { useShipment, usePorts, useWrite } from '../api/data'
import type { Container, Shipment, ShipmentDetail } from '../api/types'
import Field from '../components/Field'
import FormError from '../components/FormError'

type Draft = Record<
  'carrier' | 'bl_number' | 'vessel' | 'voyage' | 'pol_code' | 'pod_code' | 'eta' | 'incoterm',
  string
>

const toDraft = (s?: Shipment): Draft => ({
  carrier: s?.carrier ?? '',
  bl_number: s?.bl_number ?? '',
  vessel: s?.vessel ?? '',
  voyage: s?.voyage ?? '',
  pol_code: s?.pol_code ?? '',
  pod_code: s?.pod_code ?? '',
  eta: s?.eta ?? '',
  incoterm: s?.incoterm ?? '',
})

/** An empty box means "no value": the API takes null, never an empty string. */
const orNull = (value: string) => (value.trim() === '' ? null : value)

function ShipmentForm({
  shipment,
  onSaved,
}: {
  shipment?: Shipment
  onSaved?: (id: number) => void
}) {
  const [draft, setDraft] = useState(() => toDraft(shipment))
  const ports = usePorts()
  const save = useWrite<Draft, Shipment>(
    shipment ? 'PATCH' : 'POST',
    () => (shipment ? `/shipments/${shipment.id}` : '/shipments'),
    { body: (d) => ({ ...d, ...Object.fromEntries(optional.map((k) => [k, orNull(d[k])])) }) },
  )
  const fields = save.error?.fields ?? {}
  const set = (name: keyof Draft) => (value: string) => setDraft({ ...draft, [name]: value })

  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate(draft, { onSuccess: (saved) => onSaved?.(saved.id) })
  }

  return (
    <form onSubmit={submit} noValidate className="card grid gap-4 sm:grid-cols-2">
      <div className="sm:col-span-2 empty:hidden">
        <FormError error={save.error} />
      </div>
      <datalist id="ports">
        {ports.data?.map((p) => (
          <option key={p.code} value={p.code}>
            {p.name}
          </option>
        ))}
      </datalist>
      <Field
        name="carrier"
        label="Carrier"
        value={draft.carrier}
        onChange={set('carrier')}
        error={fields.carrier}
        required
      />
      <Field
        name="bl_number"
        label="B/L number"
        value={draft.bl_number}
        onChange={set('bl_number')}
        error={fields.bl_number}
        required
      />
      <Field
        name="vessel"
        label="Vessel"
        value={draft.vessel}
        onChange={set('vessel')}
        error={fields.vessel}
      />
      <Field
        name="voyage"
        label="Voyage"
        value={draft.voyage}
        onChange={set('voyage')}
        error={fields.voyage}
      />
      <Field
        name="pol_code"
        label="Port of loading (5-letter code)"
        list="ports"
        value={draft.pol_code}
        onChange={set('pol_code')}
        error={fields.pol_code}
      />
      <Field
        name="pod_code"
        label="Port of discharge (5-letter code)"
        list="ports"
        value={draft.pod_code}
        onChange={set('pod_code')}
        error={fields.pod_code}
        hint="Sets the time zone used for today's date."
      />
      <Field
        name="eta"
        label="ETA"
        type="date"
        value={draft.eta}
        onChange={set('eta')}
        error={fields.eta}
      />
      <Field
        name="incoterm"
        label="Incoterm"
        value={draft.incoterm}
        onChange={set('incoterm')}
        error={fields.incoterm}
      />
      <div className="flex items-center gap-3 sm:col-span-2">
        <button type="submit" disabled={save.isPending} className="btn btn-primary">
          {save.isPending ? 'Saving…' : shipment ? 'Save shipment' : 'Create shipment'}
        </button>
        {save.isSuccess && shipment && (
          <span role="status" className="text-sm font-semibold text-emerald-800">
            {' '}
            Saved.
          </span>
        )}
      </div>
    </form>
  )
}

const optional = ['vessel', 'voyage', 'pol_code', 'pod_code', 'eta', 'incoterm'] as const

type ContainerDraft = {
  number: string
  iso_type: string
  discharge_date: string
  gate_out_date: string
  free_days_override: string
}

const toContainerDraft = (c?: Container): ContainerDraft => ({
  number: c?.number ?? '',
  iso_type: c?.iso_type ?? '',
  discharge_date: c?.discharge_date ?? '',
  gate_out_date: c?.gate_out_date ?? '',
  free_days_override: c?.free_days_override?.toString() ?? '',
})

function ContainerForm({
  shipmentId,
  container,
  onDone,
}: {
  shipmentId: number
  container?: Container
  onDone?: () => void
}) {
  const [draft, setDraft] = useState(() => toContainerDraft(container))
  const save = useWrite<ContainerDraft, Container>(
    container ? 'PATCH' : 'POST',
    () => (container ? `/containers/${container.id}` : `/shipments/${shipmentId}/containers`),
    {
      body: (d) => ({
        number: d.number,
        iso_type: orNull(d.iso_type),
        discharge_date: orNull(d.discharge_date),
        gate_out_date: orNull(d.gate_out_date),
        free_days_override: toInt(d.free_days_override),
      }),
    },
  )
  const fields = save.error?.fields ?? {}
  const prefix = container ? `c${container.id}-` : 'new-'
  const set = (name: keyof ContainerDraft) => (value: string) =>
    setDraft({ ...draft, [name]: value })

  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate(draft, {
      onSuccess: () => {
        if (!container) setDraft(toContainerDraft())
        onDone?.()
      },
    })
  }

  return (
    <form onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-2">
      <div className="sm:col-span-2 empty:hidden">
        <FormError error={save.error} />
      </div>
      <Field
        name={`${prefix}number`}
        label="Container number"
        value={draft.number}
        onChange={set('number')}
        error={fields.number}
        required
      />
      <Field
        name={`${prefix}iso_type`}
        label="Size and type (for example 22G1)"
        value={draft.iso_type}
        onChange={set('iso_type')}
        error={fields.iso_type}
      />
      <Field
        name={`${prefix}discharge_date`}
        label="Discharge date"
        type="date"
        value={draft.discharge_date}
        onChange={set('discharge_date')}
        error={fields.discharge_date}
      />
      <Field
        name={`${prefix}gate_out_date`}
        label="Gate-out date"
        type="date"
        value={draft.gate_out_date}
        onChange={set('gate_out_date')}
        error={fields.gate_out_date}
        hint="Stops the clock."
      />
      <Field
        name={`${prefix}free_days_override`}
        label="Free days override"
        inputMode="numeric"
        value={draft.free_days_override}
        onChange={set('free_days_override')}
        error={fields.free_days_override}
        hint="Leave empty to use the rule's free days."
      />
      <div className="flex items-center gap-4 sm:col-span-2">
        <button type="submit" disabled={save.isPending} className="btn btn-primary">
          {save.isPending ? 'Saving…' : container ? 'Save container' : 'Add container'}
        </button>
        {container && (
          <button type="button" className="btn-link" onClick={onDone}>
            Cancel
          </button>
        )}
      </div>
    </form>
  )
}

function ContainerItem({ container }: { container: Container }) {
  const [editing, setEditing] = useState(false)
  const remove = useWrite<void>('DELETE', () => `/containers/${container.id}`)
  if (editing) {
    return (
      <li className="card">
        <ContainerForm
          shipmentId={container.shipment_id}
          container={container}
          onDone={() => setEditing(false)}
        />
      </li>
    )
  }
  return (
    <li className="card flex flex-wrap items-start justify-between gap-3">
      <div>
        <p className="font-mono text-lg font-semibold tracking-wider">{container.number}</p>
        <p className="muted">
          Discharged {container.discharge_date ?? 'missing'}; gate-out{' '}
          {container.gate_out_date ?? 'not yet'}
          {container.free_days_override !== null &&
            `; override ${container.free_days_override} free days`}
        </p>
      </div>
      <div className="flex gap-4">
        <button
          className="btn-link"
          onClick={() => setEditing(true)}
          aria-label={`Edit ${container.number}`}
        >
          Edit
        </button>
        <button
          className="btn-link"
          aria-label={`Delete ${container.number}`}
          onClick={() => window.confirm(`Delete container ${container.number}?`) && remove.mutate()}
        >
          Delete
        </button>
      </div>
      <div className="w-full empty:hidden">
        <FormError error={remove.error} />
      </div>
    </li>
  )
}

function ShipmentDetailView({ shipment }: { shipment: ShipmentDetail }) {
  const navigate = useNavigate()
  const remove = useWrite<void>('DELETE', () => `/shipments/${shipment.id}`)
  return (
    <>
      <p className="eyebrow mt-8">Shipment</p>
      <h1 className="page-title mt-1">
        {shipment.carrier}, B/L {shipment.bl_number}
      </h1>
      {shipment.document_id !== null && (
        <p className="muted mt-2">
          From a reviewed B/L.{' '}
          <a
            className="link"
            href={`/api/documents/${shipment.document_id}/file`}
            target="_blank"
            rel="noreferrer"
          >
            Open the PDF
          </a>
        </p>
      )}
      <section aria-labelledby="details" className="mt-8 space-y-3">
        <h2 id="details" className="section-title">
          Shipment details
        </h2>
        <ShipmentForm key={JSON.stringify(shipment)} shipment={shipment} />
      </section>
      <section aria-labelledby="containers" className="mt-8">
        <h2 id="containers" className="section-title">
          Containers
        </h2>
        {shipment.containers.length === 0 && <p className="muted mt-2">No containers yet.</p>}
        <ul className="mt-3 space-y-3">
          {shipment.containers.map((c) => (
            <ContainerItem key={c.id} container={c} />
          ))}
        </ul>
        <div className="card mt-4 border-dashed">
          <h3 className="mb-3 text-xl font-bold">Add a container</h3>
          <ContainerForm shipmentId={shipment.id} />
        </div>
      </section>
      <section className="mt-12 space-y-3 border-t border-rule pt-6">
        <FormError error={remove.error} />
        <button
          className="btn btn-danger"
          onClick={() =>
            window.confirm(
              `Delete this shipment and its ${shipment.containers.length} containers?`,
            ) && remove.mutate(undefined, { onSuccess: () => navigate('/shipments') })
          }
        >
          Delete shipment
        </button>
      </section>
    </>
  )
}

export function NewShipmentPage() {
  const navigate = useNavigate()
  return (
    <main>
      <p className="eyebrow mt-8">Manifest</p>
      <h1 className="page-title mt-1">New shipment</h1>
      <p className="lead mb-6">Add containers after saving.</p>
      <ShipmentForm onSaved={(id) => navigate(`/shipments/${id}`)} />
    </main>
  )
}

export function ShipmentPage() {
  const { id = '' } = useParams()
  const shipment = useShipment(id)
  return (
    <main>
      {shipment.isPending && (
        <p role="status" className="muted mt-8">
          Loading…
        </p>
      )}
      {shipment.isError && (
        <p role="alert" className="alert-error mt-8">
          {shipment.error instanceof ApiError && shipment.error.status === 404
            ? 'Shipment not found.'
            : shipment.error.message}
        </p>
      )}
      {shipment.data && <ShipmentDetailView shipment={shipment.data} />}
    </main>
  )
}
