import { useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api/client.ts'
import type { Card, CardAction } from '../api/types.ts'
import { Button, Dialog } from '../ui/kit'
import { CardView } from './CardView'
import { fillBody, initialValues, missingInputs, type Values } from './fill'
import { InputField } from './Inputs'
import { useWrite } from './useWrite'

const isCard = (v: unknown): v is Card => typeof v === 'object' && v !== null && 'blocks' in v && 'actions' in v

export function ActionDialog({ action, busy, error, onRun, onClose, children, extra }: { action: CardAction; busy: boolean; error: string; onRun: (v: Values) => void; onClose: () => void; children?: ReactNode; extra?: ReactNode }) {
  const [values, setValues] = useState(() => initialValues(action.inputs))
  const [tried, setTried] = useState(false)
  const missing = missingInputs(action.inputs, values)
  const submit = () => {
    setTried(true)
    if (!missing.length) onRun(values)
  }
  return createPortal(
    <Dialog title={action.confirm?.title ?? action.label} onClose={onClose} actions={<>
      {extra}
      <Button onClick={onClose} disabled={busy}>Để sau</Button>
      <Button v={action.kind === 'danger' ? 'danger' : 'primary'} disabled={busy} data-action={`${action.id}_run`} onClick={submit}>{busy ? 'Đang lưu…' : action.label}</Button>
    </>}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); submit() }}>
        {action.confirm && <p>{action.confirm.consequence}</p>}
        {children}
        {(action.inputs ?? []).map((i) => (
          <InputField key={i.name} input={i} value={values[i.name]} invalid={tried && missing.includes(i)} onChange={(v) => setValues((x) => ({ ...x, [i.name]: v }))} />
        ))}
        {tried && missing.length > 0 && <p role="alert" className="text-[14px] font-semibold text-danger">Còn thiếu: {missing.map((i) => i.label).join('; ')}.</p>}
        {error && <p role="alert" className="text-[14px] font-semibold text-danger">{error}</p>}
      </form>
    </Dialog>, document.body)
}

export function useCardActions(card?: Card, onDone?: (data: unknown, action: CardAction) => void) {
  const { busy, write } = useWrite()
  const [open, setOpen] = useState<CardAction | null>(null)
  const [running, setRunning] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [result, setResult] = useState<Card | null>(null)
  const run = async (action: CardAction, values: Values) => {
    setRunning(action.id)
    setError('')
    const r = await write(() => api.json(action.method, action.path, { json: fillBody(action, values), headers: action.headers ?? undefined }), action.id === 'handover' ? null : `Đã xong: ${action.label}.`, card)
    setRunning(null)
    if (!r.ok) {
      if (r.stale) setOpen(null)
      else setError(r.error)
      return
    }
    setOpen(null)
    if (isCard(r.data)) setResult(r.data)
    onDone?.(r.data, action)
  }
  const start = (action: CardAction) => {
    setError('')
    if (action.inputs?.length || action.confirm) setOpen(action)
    else void run(action, {})
  }
  const dialogs = (
    <>
      {open && <ActionDialog action={open} busy={busy} error={error} onRun={(v) => void run(open, v)} onClose={() => setOpen(null)} />}
      {result && createPortal(<Dialog wide title={result.title} onClose={() => setResult(null)}><CardView card={result} bare onDone={() => setResult(null)} /></Dialog>, document.body)}
      {!open && error && <p role="alert" className="text-[14px] font-semibold text-danger">{error}</p>}
    </>
  )
  return { start, busy, running, dialogs }
}

export function ActionBar({ card, actions = card?.actions ?? [], onDone, className = '' }: { card?: Card; actions?: CardAction[]; onDone?: (data: unknown, action: CardAction) => void; className?: string }) {
  const { start, busy, running, dialogs } = useCardActions(card, onDone)
  if (!actions.length) return null
  const reasons = [...new Set(actions.flatMap((a) => (a.disabled_reason ? [a.disabled_reason] : [])))]
  return (
    <div className={`space-y-2 ${className}`}>
      <div className="flex flex-wrap gap-2">
        {actions.map((a) => (
          <Button key={a.id} v={a.kind} data-action={a.id} disabled={busy || !!a.disabled_reason} title={a.disabled_reason ?? undefined} onClick={() => start(a)}>{running === a.id ? 'Đang lưu…' : a.label}</Button>
        ))}
      </div>
      {reasons.map((r) => <p key={r} className="text-[13px] text-ink-2">{actions.filter((a) => a.disabled_reason === r).map((a) => a.label).join(', ')}: {r}.</p>)}
      {dialogs}
    </div>
  )
}
