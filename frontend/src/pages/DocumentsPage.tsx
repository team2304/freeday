import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { useMe } from '../api/auth'
import { STATUS_WORDS, useDocuments, useRedeemInvite, useUpload } from '../api/extraction'
import Field from '../components/Field'
import FormError from '../components/FormError'

const SAMPLES = ['bl-1.pdf', 'bl-2.pdf', 'bl-3-scanned.pdf']

function InviteForm() {
  const [code, setCode] = useState('')
  const redeem = useRedeemInvite()
  function submit(event: FormEvent) {
    event.preventDefault()
    redeem.mutate(code)
  }
  return (
    <form
      onSubmit={submit}
      noValidate
      className="mt-3 space-y-3 rounded border border-gray-300 p-3"
    >
      <p>
        Reading B/Ls with the LLM needs an invite code, because the free tier allows only a few
        documents a day. You can still add shipments by hand.
      </p>
      <FormError error={redeem.error} />
      <Field name="invite" label="Invite code" value={code} onChange={setCode} />
      <button
        type="submit"
        disabled={redeem.isPending || !code.trim()}
        className="rounded bg-blue-700 px-3 py-2 text-white disabled:opacity-60"
      >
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
    <form
      onSubmit={submit}
      noValidate
      className="mt-3 space-y-3 rounded border border-gray-300 p-3"
    >
      <FormError error={upload.error} />
      <div>
        <label htmlFor="file" className="block font-medium">
          Bill of Lading
        </label>
        <input
          id="file"
          name="file"
          type="file"
          accept="application/pdf"
          aria-describedby="file-hint"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <p id="file-hint" className="text-sm text-gray-600">
          PDF up to 2 MB, 3 pages. Use sample or redacted documents: the free LLM tier may use
          content to improve Google's models.
        </p>
      </div>
      <button
        type="submit"
        disabled={upload.isPending || !file}
        className="rounded bg-blue-700 px-3 py-2 text-white disabled:opacity-60"
      >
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
      <h1 className="mt-6 text-2xl font-semibold">Documents</h1>
      {me.data?.can_extract ? <UploadForm /> : <InviteForm />}
      <p className="mt-3 text-sm">
        Sample B/Ls (fictional):{' '}
        {SAMPLES.map((name, i) => (
          <span key={name}>
            {i > 0 && ', '}
            <a className="underline" href={`/api/samples/${name}`} download>
              {name}
            </a>
          </span>
        ))}
      </p>
      <h2 className="mt-6 text-xl font-semibold">My documents</h2>
      {documents.isPending && <p role="status">Loading…</p>}
      {documents.isError && <p role="alert">{documents.error.message}</p>}
      {documents.data?.length === 0 && <p>No documents yet.</p>}
      <ul className="mt-2 space-y-2">
        {documents.data?.map((d) => (
          <li key={d.id} className="rounded border border-gray-300 p-3">
            <p className="font-medium break-all">{d.filename}</p>
            <p className="text-sm text-gray-700">
              {d.status ? STATUS_WORDS[d.status] : 'No extraction'}
              {d.job_id && (
                <>
                  {' · '}
                  <Link className="underline" to={`/jobs/${d.job_id}`}>
                    Open
                  </Link>
                </>
              )}
            </p>
          </li>
        ))}
      </ul>
    </main>
  )
}
