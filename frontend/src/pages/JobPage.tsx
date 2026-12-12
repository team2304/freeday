import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError } from '../api/client'
import {
  STATUS_WORDS,
  useConfirm,
  useJob,
  useRetry,
  type ConfirmBody,
  type Job,
} from '../api/extraction'
import Field from '../components/Field'
import FormError from '../components/FormError'

const SHIPMENT_FIELDS = [
  ['carrier', 'Carrier'],
  ['bl_number', 'B/L number'],
  ['vessel', 'Vessel'],
  ['voyage', 'Voyage'],
  ['pol_code', 'Port of loading (5-letter code)'],
  ['pod_code', 'Port of discharge (5-letter code)'],
] as const

type ShipmentKey = (typeof SHIPMENT_FIELDS)[number][0]
type Row = { number: string; iso_type: string; discharge_date: string }
type Draft = Record<ShipmentKey, string> & { containers: Row[] }

const orNull = (value: string) => (value.trim() === '' ? null : value)

function toDraft(job: Job): Draft {
  const f = job.fields ?? {}
  return {
    carrier: f.carrier ?? '',
    bl_number: f.bl_number ?? '',
    vessel: f.vessel ?? '',
    voyage: f.voyage ?? '',
    pol_code: f.pol_code ?? '',
    pod_code: f.pod_code ?? '',
    containers: (f.containers ?? []).map((c) => ({
      number: c.number ?? '',
      iso_type: c.iso_type ?? '',
      discharge_date: '',
    })),
  }
}

function toBody(d: Draft): ConfirmBody {
  return {
    carrier: d.carrier,
    bl_number: d.bl_number,
    vessel: orNull(d.vessel),
    voyage: orNull(d.voyage),
    pol_code: orNull(d.pol_code),
    pod_code: orNull(d.pod_code),
    containers: d.containers.map((c) => ({
      number: c.number,
      iso_type: orNull(c.iso_type),
      discharge_date: orNull(c.discharge_date),
    })),
  }
}

/** The PDF beside the fields the LLM read; the person corrects them and confirms (D4). */
function Review({ job }: { job: Job }) {
  const [draft, setDraft] = useState(() => toDraft(job))
  const confirm = useConfirm(job.id)
  const navigate = useNavigate()
  const errors = confirm.error?.fields ?? {}
  const warnings: Record<string, string> = {}
  for (const w of job.warnings ?? []) warnings[w.field] = w.message
  const warn = (path: string) => (warnings[path] ? `Check: ${warnings[path]}` : undefined)

  const setField = (name: ShipmentKey) => (value: string) => setDraft({ ...draft, [name]: value })
  const setRow = (i: number, name: keyof Row) => (value: string) =>
    setDraft({
      ...draft,
      containers: draft.containers.map((c, j) => (j === i ? { ...c, [name]: value } : c)),
    })

  function submit(event: FormEvent) {
    event.preventDefault()
    confirm.mutate(toBody(draft), {
      onSuccess: (r) => navigate(`/shipments/${r.shipment_id}`),
    })
  }

  const pdf = `/api/documents/${job.document_id}/file`
  return (
    <div className="mt-4 grid gap-6 sm:grid-cols-2">
      <section aria-label="Document">
        <a className="underline" href={pdf} target="_blank" rel="noreferrer">
          Open the PDF
        </a>
        <iframe
          title="Uploaded B/L"
          src={pdf}
          className="mt-2 hidden h-[70vh] w-full rounded border border-gray-300 sm:block"
        />
      </section>
      <form onSubmit={submit} noValidate className="space-y-3">
        <p className="text-sm text-gray-700">
          Read by {job.model} ({job.prompt_version}). Check every field against the PDF: nothing is
          saved until you confirm.
        </p>
        {job.warnings && job.warnings.length > 0 && (
          <div role="status" className="rounded border border-amber-700 bg-amber-50 p-2">
            <p className="font-semibold">Please check:</p>
            <ul className="list-disc pl-5">
              {job.warnings.map((w) => (
                <li key={w.field + w.message}>
                  {w.field}: {w.message}
                </li>
              ))}
            </ul>
          </div>
        )}
        <FormError error={confirm.error} />
        {SHIPMENT_FIELDS.map(([name, label]) => (
          <Field
            key={name}
            name={name}
            label={label}
            value={draft[name]}
            onChange={setField(name)}
            error={errors[name]}
            hint={warn(name)}
            required={name === 'carrier' || name === 'bl_number'}
          />
        ))}
        <h2 className="text-lg font-semibold">Containers</h2>
        {draft.containers.length === 0 && <p>No containers.</p>}
        {draft.containers.map((c, i) => (
          <fieldset key={i} className="space-y-2 rounded border border-gray-300 p-3">
            <legend className="px-1">Container {i + 1}</legend>
            <Field
              name={`c${i}-number`}
              label="Container number"
              value={c.number}
              onChange={setRow(i, 'number')}
              error={errors[`containers.${i}.number`]}
              hint={warn(`containers.${i}.number`)}
              required
            />
            <Field
              name={`c${i}-iso_type`}
              label="Size and type (for example 22G1)"
              value={c.iso_type}
              onChange={setRow(i, 'iso_type')}
              error={errors[`containers.${i}.iso_type`]}
              hint={warn(`containers.${i}.iso_type`)}
            />
            <Field
              name={`c${i}-discharge_date`}
              label="Discharge date (optional)"
              type="date"
              value={c.discharge_date}
              onChange={setRow(i, 'discharge_date')}
              error={errors[`containers.${i}.discharge_date`]}
            />
            <button
              type="button"
              className="underline"
              onClick={() =>
                setDraft({ ...draft, containers: draft.containers.filter((_, j) => j !== i) })
              }
            >
              Remove container {i + 1}
            </button>
          </fieldset>
        ))}
        <button
          type="button"
          className="underline"
          onClick={() =>
            setDraft({
              ...draft,
              containers: [...draft.containers, { number: '', iso_type: '', discharge_date: '' }],
            })
          }
        >
          Add a container
        </button>
        <div>
          <button
            type="submit"
            disabled={confirm.isPending}
            className="rounded bg-blue-700 px-3 py-2 text-white disabled:opacity-60"
          >
            {confirm.isPending ? 'Saving…' : 'Confirm and create shipment'}
          </button>
        </div>
      </form>
    </div>
  )
}

function Failed({ job }: { job: Job }) {
  const retry = useRetry(job.id)
  const navigate = useNavigate()
  return (
    <div className="mt-4 space-y-3">
      <p role="alert">{job.message}</p>
      <FormError error={retry.error} />
      <div className="flex gap-4">
        <button
          className="rounded bg-blue-700 px-3 py-2 text-white disabled:opacity-60"
          disabled={retry.isPending}
          onClick={() => retry.mutate(undefined, { onSuccess: (j) => navigate(`/jobs/${j.id}`) })}
        >
          Try again
        </button>
        <Link className="rounded border border-gray-500 px-3 py-2" to="/shipments/new">
          Enter by hand
        </Link>
      </div>
    </div>
  )
}

export default function JobPage() {
  const { id = '' } = useParams()
  const job = useJob(id)
  return (
    <main>
      <h1 className="mt-6 text-2xl font-semibold">Review extraction</h1>
      {job.isPending && <p role="status">Loading…</p>}
      {job.isError && (
        <p role="alert">
          {job.error instanceof ApiError && job.error.status === 404
            ? 'Not found.'
            : job.error.message}
        </p>
      )}
      {job.data && (
        <>
          <p role="status">Status: {STATUS_WORDS[job.data.status]}</p>
          {job.data.status === 'needs_review' && <Review key={job.data.id} job={job.data} />}
          {job.data.status === 'failed' && <Failed job={job.data} />}
          {job.data.status === 'confirmed' && (
            <p className="mt-4">
              This B/L is confirmed.{' '}
              <Link className="underline" to="/shipments">
                See shipments
              </Link>
            </p>
          )}
        </>
      )}
    </main>
  )
}
