import type { ReactNode } from 'react'

type Props = {
  name: string
  label: string
  value: string
  onChange: (value: string) => void
  error?: string
  type?: string
  autoComplete?: string
  required?: boolean
  hint?: string
  list?: string
  inputMode?: 'numeric' | 'decimal'
  children?: ReactNode // options, which turns the input into a select
}

/** A labelled input (or select) with its error message tied to it for screen readers. */
export default function Field({
  name,
  label,
  error,
  onChange,
  hint,
  children,
  type = 'text',
  required,
  ...input
}: Props) {
  const describedBy = [error && `${name}-error`, hint && `${name}-hint`].filter(Boolean).join(' ')
  const common = {
    id: name,
    name,
    required,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': describedBy || undefined,
    className: 'w-full rounded border border-gray-400 px-3 py-2',
  }
  return (
    <div>
      <label htmlFor={name} className="block font-medium">
        {label}
      </label>
      {children ? (
        <select {...common} value={input.value} onChange={(e) => onChange(e.target.value)}>
          {children}
        </select>
      ) : (
        <input {...common} {...input} type={type} onChange={(e) => onChange(e.target.value)} />
      )}
      {hint && (
        <p id={`${name}-hint`} className="text-sm text-gray-600">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${name}-error`} className="text-sm text-red-700">
          {error}
        </p>
      )}
    </div>
  )
}
