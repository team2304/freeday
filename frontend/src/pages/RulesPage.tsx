import { useState, type FormEvent } from 'react'
import { useRules, useWrite } from '../api/data'
import { toInt } from '../api/numbers'
import type { Rule } from '../api/types'
import Field from '../components/Field'
import FormError from '../components/FormError'

type TierDraft = { from_day: string; to_day: string; daily_rate: string }
type Draft = {
  carrier: string
  port_code: string
  equipment_type: string
  free_days: string
  count_from: string
  currency: string
  tiers: TierDraft[]
}

const emptyDraft = (): Draft => ({
  carrier: '',
  port_code: '',
  equipment_type: '',
  free_days: '',
  count_from: 'discharge_day',
  currency: 'USD',
  tiers: [{ from_day: '1', to_day: '', daily_rate: '' }],
})

const toDraft = (rule: Rule): Draft => ({
  carrier: rule.carrier ?? '',
  port_code: rule.port_code ?? '',
  equipment_type: rule.equipment_type ?? '',
  free_days: String(rule.free_days),
  count_from: rule.count_from,
  currency: rule.currency,
  tiers: rule.tiers.map((t) => ({
    from_day: String(t.from_day),
    to_day: t.to_day === null ? '' : String(t.to_day),
    daily_rate: t.daily_rate,
  })),
})

const orNull = (value: string) => (value.trim() === '' ? null : value)

const toBody = (d: Draft) => ({
  carrier: orNull(d.carrier),
  port_code: orNull(d.port_code),
  equipment_type: orNull(d.equipment_type),
  free_days: toInt(d.free_days),
  count_from: d.count_from,
  currency: d.currency,
  // Money stays a string all the way to the server.
  tiers: d.tiers.map((t) => ({
    from_day: toInt(t.from_day),
    to_day: toInt(t.to_day),
    daily_rate: t.daily_rate,
  })),
})

function RuleForm({ rule, onDone }: { rule?: Rule; onDone: () => void }) {
  const [draft, setDraft] = useState(() => (rule ? toDraft(rule) : emptyDraft()))
  const save = useWrite<Draft, Rule>(
    rule ? 'PATCH' : 'POST',
    () => (rule ? `/rules/${rule.id}` : '/rules'),
    { body: toBody },
  )
  const fields = save.error?.fields ?? {}
  const prefix = rule ? `r${rule.id}-` : 'new-'
  const set = (name: keyof Omit<Draft, 'tiers'>) => (value: string) =>
    setDraft({ ...draft, [name]: value })
  const setTier = (index: number, name: keyof TierDraft, value: string) =>
    setDraft({
      ...draft,
      tiers: draft.tiers.map((t, i) => (i === index ? { ...t, [name]: value } : t)),
    })

  function addTier() {
    const last = draft.tiers.at(-1)
    const next = last && /^\d+$/.test(last.to_day) ? String(Number(last.to_day) + 1) : ''
    setDraft({ ...draft, tiers: [...draft.tiers, { from_day: next, to_day: '', daily_rate: '' }] })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate(draft, {
      onSuccess: () => {
        if (!rule) setDraft(emptyDraft())
        onDone()
      },
    })
  }

  // A problem with one tier arrives as "tiers.<index>.<field>"; name the tier as people count.
  const tierError = (index: number, name: keyof TierDraft) => {
    const message = fields[`tiers.${index}.${name}`]
    return message && `Tier ${index + 1}: ${message}`
  }
  const tierErrors = [
    fields.tiers,
    ...draft.tiers.map((_, index) => {
      const message = fields[`tiers.${index}`]
      return message && `Tier ${index + 1}: ${message}`
    }),
  ].filter(Boolean)
  return (
    <form onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-3">
      <div className="space-y-3 sm:col-span-3">
        <FormError error={save.error} />
        <p className="muted">
          Leave carrier, port and equipment empty for your default rule. A port needs a carrier, and
          equipment needs both.
        </p>
      </div>
      <Field
        name={`${prefix}carrier`}
        label="Carrier"
        value={draft.carrier}
        onChange={set('carrier')}
        error={fields.carrier}
      />
      <Field
        name={`${prefix}port_code`}
        label="Port (5-letter code)"
        value={draft.port_code}
        onChange={set('port_code')}
        error={fields.port_code}
      />
      <Field
        name={`${prefix}equipment_type`}
        label="Equipment type (for example 22G1)"
        value={draft.equipment_type}
        onChange={set('equipment_type')}
        error={fields.equipment_type}
      />
      <Field
        name={`${prefix}free_days`}
        label="Free days"
        inputMode="numeric"
        value={draft.free_days}
        onChange={set('free_days')}
        error={fields.free_days}
        required
      />
      <Field
        name={`${prefix}count_from`}
        label="Free days start"
        value={draft.count_from}
        onChange={set('count_from')}
        error={fields.count_from}
      >
        <option value="discharge_day">On the discharge day</option>
        <option value="next_day">The day after discharge</option>
      </Field>
      <Field
        name={`${prefix}currency`}
        label="Currency (3 letters)"
        value={draft.currency}
        onChange={set('currency')}
        error={fields.currency}
        required
      />

      <fieldset className="mt-2 space-y-3 sm:col-span-3">
        <legend className="eyebrow mb-2">Daily rate per chargeable day</legend>
        {draft.tiers.map((tier, index) => (
          <div key={index} className="grid grid-cols-3 gap-3 border-l-2 border-signal/60 pl-3">
            <Field
              name={`${prefix}tier${index}-from`}
              label={`Tier ${index + 1} from day`}
              inputMode="numeric"
              value={tier.from_day}
              onChange={(v) => setTier(index, 'from_day', v)}
              error={tierError(index, 'from_day')}
            />
            <Field
              name={`${prefix}tier${index}-to`}
              label={`Tier ${index + 1} to day`}
              inputMode="numeric"
              value={tier.to_day}
              onChange={(v) => setTier(index, 'to_day', v)}
              hint="Empty: no end"
              error={tierError(index, 'to_day')}
            />
            <Field
              name={`${prefix}tier${index}-rate`}
              label={`Tier ${index + 1} rate`}
              inputMode="decimal"
              value={tier.daily_rate}
              onChange={(v) => setTier(index, 'daily_rate', v)}
              error={tierError(index, 'daily_rate')}
            />
          </div>
        ))}
        {tierErrors.length > 0 && (
          <p role="alert" className="text-sm font-medium text-red-800">
            {tierErrors.join(' ')}
          </p>
        )}
        <div className="flex gap-4">
          <button type="button" className="btn-link" onClick={addTier}>
            Add tier
          </button>
          {draft.tiers.length > 1 && (
            <button
              type="button"
              className="btn-link"
              onClick={() => setDraft({ ...draft, tiers: draft.tiers.slice(0, -1) })}
            >
              Remove last tier
            </button>
          )}
        </div>
      </fieldset>

      <div className="flex items-center gap-4 sm:col-span-3">
        <button type="submit" disabled={save.isPending} className="btn btn-primary">
          {save.isPending ? 'Saving…' : rule ? 'Save rule' : 'Add rule'}
        </button>
        {rule && (
          <button type="button" className="btn-link" onClick={onDone}>
            Cancel
          </button>
        )}
      </div>
    </form>
  )
}

function scopeText(rule: Rule) {
  const parts = [rule.carrier, rule.port_code, rule.equipment_type].filter(Boolean)
  return parts.length ? parts.join(' / ') : 'Default rule (any carrier)'
}

function RuleItem({ rule }: { rule: Rule }) {
  const [editing, setEditing] = useState(false)
  const remove = useWrite<void>('DELETE', () => `/rules/${rule.id}`)
  if (editing) {
    return (
      <li className="card">
        <RuleForm rule={rule} onDone={() => setEditing(false)} />
      </li>
    )
  }
  const label = scopeText(rule)
  return (
    <li className="card">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-mono font-semibold tracking-wide">{label}</p>
          <p className="muted mt-1">
            {rule.free_days} free days, counted from{' '}
            {rule.count_from === 'discharge_day' ? 'the discharge day' : 'the day after discharge'}
          </p>
        </div>
        <p className="font-display text-4xl leading-none font-extrabold">
          {rule.free_days}
          <span className="eyebrow ml-1 align-middle">free days</span>
        </p>
      </div>
      <ul className="mt-3 divide-y divide-rule border-y border-rule font-mono text-sm">
        {rule.tiers.map((t) => (
          <li key={t.from_day} className="py-1.5">
            Day {t.from_day}
            {t.to_day === null ? ' onwards' : ` to ${t.to_day}`}: {t.daily_rate} {rule.currency} per
            day
          </li>
        ))}
      </ul>
      <FormError error={remove.error} />
      <div className="mt-3 flex gap-4">
        <button
          className="btn-link"
          aria-label={`Edit rule ${label}`}
          onClick={() => setEditing(true)}
        >
          Edit
        </button>
        <button
          className="btn-link"
          aria-label={`Delete rule ${label}`}
          onClick={() => window.confirm(`Delete the rule "${label}"?`) && remove.mutate()}
        >
          Delete
        </button>
      </div>
    </li>
  )
}

export default function RulesPage() {
  const rules = useRules()
  return (
    <main>
      <p className="eyebrow mt-8">Tariff</p>
      <h1 className="page-title mt-1">Free-time rules</h1>
      <p className="lead">
        Free days and daily rates come from your carrier's tariff or contract. The most specific
        rule wins: carrier, port and equipment, then carrier and port, then carrier, then your
        default. Sample values here are yours to enter; nothing is guessed.
      </p>
      {rules.isPending && (
        <p role="status" className="muted mt-6">
          Loading…
        </p>
      )}
      {rules.isError && (
        <p role="alert" className="alert-error mt-6">
          {rules.error.message}
        </p>
      )}
      {rules.data?.length === 0 && <p className="card mt-6 border-dashed">No rules yet.</p>}
      <ul className="mt-6 space-y-3">
        {rules.data?.map((rule) => (
          <RuleItem key={rule.id} rule={rule} />
        ))}
      </ul>
      <section className="card mt-10 border-dashed">
        <h2 className="section-title mb-3">Add a rule</h2>
        <RuleForm onDone={() => undefined} />
      </section>
    </main>
  )
}
