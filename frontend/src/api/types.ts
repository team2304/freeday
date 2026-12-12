export type Status =
  'overdue' | 'at_risk' | 'needs_discharge_date' | 'needs_rule' | 'safe' | 'closed'

export type Port = { code: string; name: string; timezone: string }

/** Dates are YYYY-MM-DD strings and money is a decimal string: never converted to Date or number. */
export type ContainerRow = {
  id: number
  number: string
  iso_type: string | null
  discharge_date: string | null
  gate_out_date: string | null
  free_days_override: number | null
  shipment_id: number
  bl_number: string
  carrier: string
  vessel: string | null
  pod_code: string | null
  status: Status
  free_days: number | null
  free_days_source: 'user' | 'rule' | null
  last_free_day: string | null
  days_left: number | null
  chargeable_days: number | null
  cost: string | null
  currency: string | null
  today: string
  timezone_assumed: boolean
}

export type Container = {
  id: number
  shipment_id: number
  number: string
  iso_type: string | null
  discharge_date: string | null
  gate_out_date: string | null
  free_days_override: number | null
}

export type Shipment = {
  id: number
  carrier: string
  bl_number: string
  vessel: string | null
  voyage: string | null
  pol_code: string | null
  pod_code: string | null
  eta: string | null
  incoterm: string | null
}

export type ShipmentDetail = Shipment & { containers: Container[]; document_id: number | null }

export type Tier = { from_day: number; to_day: number | null; daily_rate: string }

export type Rule = {
  id: number
  carrier: string | null
  port_code: string | null
  equipment_type: string | null
  free_days: number
  count_from: 'discharge_day' | 'next_day'
  currency: string
  tiers: Tier[]
}
