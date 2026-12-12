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
import { JOB_STYLE } from '../components/status'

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
    <div className="mt-6 grid gap-8 sm:grid-cols-2">
      <section aria-label="Document" className="sm:sticky sm:top-4 sm:self-start">
        <a className="btn-link" href={pdf} target="_blank" rel="noreferrer">
          Open the PDF
        </a>
        <iframe
          title="Uploaded B/L"
          src={pdf}
          className="mt-3 hidden h-[75vh] w-full rounded-sm border border-rule bg-white shadow-[6px_6px_0_var(--color-rule)] sm:block"
        />
      </section>
      <form onSubmit={submit} noValidate className="space-y-4">
        <p className="muted">
          Read by {job.model} ({job.prompt_version}). Check every field against the PDF: nothing is
          saved until you confirm.
        </p>
        {job.warnings && job.warnings.length > 0 && (
          <div role="status" className="alert-warn">
            <p className="font-semibold">Please check:</p>
            <ul className="mt-1 list-disc pl-5 text-sm">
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
        <h2 className="section-title pt-4">Containers</h2>
        {draft.containers.length === 0 && <p className="muted">No containers.</p>}
        {draft.containers.map((c, i) => (
          <fieldset key={i} className="card space-y-3">
            <legend className="eyebrow bg-paper px-2">Container {i + 1}</legend>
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
              className="btn-link"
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
          className="btn-link"
          onClick={() =>
            setDraft({
              ...draft,
              containers: [...draft.containers, { number: '', iso_type: '', discharge_date: '' }],
            })
          }
        >
          Add a container
        </button>
        <div className="border-t border-rule pt-4">
          <button type="submit" disabled={confirm.isPending} className="btn btn-primary">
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
    <div className="mt-6 max-w-xl space-y-4">
      <p role="alert" className="alert-error">
        {job.message}
      </p>
      <FormError error={retry.error} />
      <div className="flex flex-wrap gap-3">
        <button
          className="btn btn-primary"
          disabled={retry.isPending}
          onClick={() => retry.mutate(undefined, { onSuccess: (j) => navigate(`/jobs/${j.id}`) })}
        >
          Try again
        </button>
        <Link className="btn btn-secondary" to="/shipments/new">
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
      <p className="eyebrow mt-8">Bill of Lading</p>
      <h1 className="page-title mt-1">Review extraction</h1>
      {job.isPending && (
        <p role="status" className="muted mt-6">
          Loading…
        </p>
      )}
      {job.isError && (
        <p role="alert" className="alert-error mt-6">
          {job.error instanceof ApiError && job.error.status === 404
            ? 'Not found.'
            : job.error.message}
        </p>
      )}
      {job.data && (
        <>
          <p
            role="status"
            className={`mt-4 inline-block rounded-sm border px-3 py-1 text-xs font-bold tracking-wider uppercase ${JOB_STYLE[job.data.status]}`}
          >
            Status: {STATUS_WORDS[job.data.status]}
          </p>
          {job.data.status === 'needs_review' && <Review key={job.data.id} job={job.data} />}
          {job.data.status === 'failed' && <Failed job={job.data} />}
          {job.data.status === 'confirmed' && (
            <p className="card mt-6">
              This B/L is confirmed.{' '}
              <Link className="link" to="/shipments">
                See shipments
              </Link>
            </p>
          )}
        </>
      )}
    </main>
  )
}
