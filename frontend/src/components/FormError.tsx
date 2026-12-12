import type { ApiError } from '../api/client'

/** The message for a failed save that does not belong to one field (409, network, 500). */
export default function FormError({ error }: { error: ApiError | null }) {
  if (!error) return null
  return (
    <p role="alert" className="alert-error">
      {error.message}
    </p>
  )
}
