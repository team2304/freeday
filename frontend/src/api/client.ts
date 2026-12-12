export class ApiError extends Error {
  status: number
  /**
   * Validation messages from a 422 response, by field name ("daily_rate") and by full path
   * inside the body ("tiers.1.daily_rate"), so a form can mark the right row of a list.
   */
  fields: Record<string, string>

  constructor(status: number, message: string, fields: Record<string, string> = {}) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

type Detail = string | { loc: (string | number)[]; msg: string }[]

const UNREACHABLE = 'Cannot reach the server.'
// A proxy answers these itself when the app behind it is down or still waking up (D64).
const GATEWAY = new Set([502, 503, 504])

function fieldErrors(detail: { loc: (string | number)[]; msg: string }[]) {
  const fields: Record<string, string> = {}
  for (const { loc, msg } of detail) {
    const path = (loc[0] === 'body' ? loc.slice(1) : loc).join('.')
    fields[String(loc.at(-1))] = msg
    fields[path] = msg
  }
  return fields
}

function toApiError(status: number, detail: Detail | undefined): ApiError {
  if (typeof detail === 'string') return new ApiError(status, detail)
  if (Array.isArray(detail)) {
    return new ApiError(status, 'Please check the highlighted fields.', fieldErrors(detail))
  }
  // The server answered, but not with our JSON (a plain-text error page, for example).
  if (GATEWAY.has(status)) return new ApiError(status, UNREACHABLE)
  return new ApiError(status, `The server answered with an error (${status}).`)
}

/** Call the API. The session cookie is sent by the browser because it is the same origin. */
export async function api<T>(
  path: string,
  { method = 'GET', body }: { method?: string; body?: unknown } = {},
): Promise<T> {
  const headers: Record<string, string> = {}
  // The server rejects state-changing requests without this header (CSRF protection).
  if (method !== 'GET') headers['X-FreeDay-CSRF'] = '1'
  // A file upload goes as multipart form data: the browser sets that Content-Type itself.
  const isForm = body instanceof FormData
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, UNREACHABLE)
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => undefined)
  if (!response.ok) throw toApiError(response.status, data?.detail)
  return data as T
}
