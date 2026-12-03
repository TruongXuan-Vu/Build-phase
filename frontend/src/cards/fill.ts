import type { ActionInput, CardAction } from '../api/types.ts'

export type InputValue = string | string[]
export type Values = Record<string, InputValue>

const PLACEHOLDER = /^\{\{(\w+)\}\}$/
const isEmpty = (v: InputValue | undefined) => v === undefined || (Array.isArray(v) ? v.length === 0 : v.trim() === '')

export function initialValues(inputs: ActionInput[] = []): Values {
  return Object.fromEntries(
    inputs.map((i) => [i.name, i.kind === 'period_selection' ? (Array.isArray(i.default) ? i.default.map(String) : []) : i.default == null ? '' : String(i.default)]),
  )
}

export const missingInputs = (inputs: ActionInput[] = [], values: Values) => inputs.filter((i) => i.required && isEmpty(values[i.name]))

export function fillBody(action: CardAction, values: Values): Record<string, unknown> | undefined {
  if (!action.body_template) return undefined
  const out: Record<string, unknown> = {}
  for (const [key, raw] of Object.entries(action.body_template)) {
    const name = typeof raw === 'string' ? PLACEHOLDER.exec(raw)?.[1] : undefined
    if (!name) out[key] = raw
    else if (!isEmpty(values[name])) out[key] = values[name]
    else if (action.inputs?.find((i) => i.name === name)?.required) out[key] = values[name] ?? ''
  }
  return out
}
