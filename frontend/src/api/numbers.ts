/**
 * Whole numbers typed into text boxes. Anything that is not plain digits is sent as typed, so the
 * server rejects it with a message instead of the value silently becoming null (NaN in JSON).
 */
export function toInt(value: string): number | string | null {
  const trimmed = value.trim()
  if (trimmed === '') return null
  return /^\d+$/.test(trimmed) ? Number(trimmed) : trimmed
}
