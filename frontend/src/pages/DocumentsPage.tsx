import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { useMe } from '../api/auth'
import { STATUS_WORDS, useDocuments, useRedeemInvite, useUpload } from '../api/extraction'
import Field from '../components/Field'
import FormError from '../components/FormError'
import { JOB_STYLE } from '../components/status'

const SAMPLES = ['bl-1.pdf', 'bl-2.pdf', 'bl-3-scanned.pdf']

function InviteForm() {
  const [code, setCode] = useState('')
  const redeem = useRedeemInvite()
  function submit(event: FormEvent) {
    event.preventDefault()
    redeem.mutate(code)
  }
  return (
    <form onSubmit={submit} noValidate className="card mt-6 max-w-xl space-y-4">
      <p>
        Reading B/Ls with the LLM needs an invite code, because the free tier allows only a few
        documents a day. You can still add shipments by hand.
      </p>
      <FormError error={redeem.error} />
      <Field name="invite" label="Invite code" value={code} onChange={setCode} />
      <button type="submit" disabled={redeem.isPending || !code.trim()} className="btn btn-primary">
        Use invite code
      </button>
    </form>
  )
}

function UploadForm() {
  const [file, setFile] = useState<File | null>(null)
  const upload = useUpload()
  const navigate = useNavigate()
  function submit(event: FormEvent) {
    event.preventDefault()
    if (file) upload.mutate(file, { onSuccess: (r) => navigate(`/jobs/${r.job_id}`) })
  }
  return (
    <form onSubmit={submit} noValidate className="mt-6 space-y-4">
      <FormError error={upload.error} />
      <div className="rounded-sm border-2 border-dashed border-ink-soft/40 bg-sheet p-6 transition-colors hover:border-signal sm:p-8">
        <label htmlFor="file" className="section-title block">
          Bill of Lading
        </label>
        <input
          id="file"
          name="file"
          type="file"
          accept="application/pdf"
          aria-describedby="file-hint"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="mt-3 block w-full text-sm text-ink-soft file:mr-4 file:cursor-pointer file:rounded-sm file:border file:border-ink file:bg-paper file:px-4 file:py-2 file:text-sm file:font-semibold file:tracking-wide file:text-ink file:uppercase hover:file:bg-ink hover:file:text-paper"
        />
        <p id="file-hint" className="muted mt-3 max-w-xl">
          PDF up to 2 MB, 3 pages. Use sample or redacted documents: the free LLM tier may use
          content to improve Google's models.
        </p>
      </div>
      <button type="submit" disabled={upload.isPending || !file} className="btn btn-primary">
        {upload.isPending ? 'Uploading…' : 'Upload and read'}
      </button>
    </form>
  )
}

export default function DocumentsPage() {
  const me = useMe()
  const documents = useDocuments()
  return (
    <main>
      <p className="eyebrow mt-8">Paperwork</p>
      <h1 className="page-title mt-1">Documents</h1>
      {me.data?.can_extract ? <UploadForm /> : <InviteForm />}
      <p className="muted mt-4">
        Sample B/Ls (fictional):{' '}
        {SAMPLES.map((name, i) => (
          <span key={name}>
            {i > 0 && ', '}
            <a className="link font-mono" href={`/api/samples/${name}`} download>
              {name}
            </a>
          </span>
        ))}
      </p>
      <h2 className="section-title mt-10">My documents</h2>
      {documents.isPending && (
        <p role="status" className="muted mt-3">
          Loading…
        </p>
      )}
      {documents.isError && (
        <p role="alert" className="alert-error mt-3">
          {documents.error.message}
        </p>
      )}
      {documents.data?.length === 0 && <p className="muted mt-3">No documents yet.</p>}
      {documents.data && documents.data.length > 0 && (
        <ul className="mt-3 divide-y divide-rule overflow-hidden rounded-sm border border-rule bg-sheet">
          {documents.data.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <p className="font-mono text-sm font-semibold break-all">{d.filename}</p>
              <p className="flex items-center gap-3 text-sm">
                <span
                  className={`rounded-sm border px-2 py-0.5 text-xs font-bold tracking-wider uppercase ${
                    d.status ? JOB_STYLE[d.status] : JOB_STYLE.queued
                  }`}
                >
                  {d.status ? STATUS_WORDS[d.status] : 'No extraction'}
                </span>
                {d.job_id && (
                  <Link className="btn-link" to={`/jobs/${d.job_id}`}>
                    Open
                  </Link>
                )}
              </p>
            </li>
          ))}
        </ul>
      )}
    </main>
  )
}
