import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { ApiError, api } from '../lib/api.ts'
import { fillBody, initialValues, missingInputs, type InputValues } from './fill.ts'
import { InputField } from './Inputs.tsx'
import { BTN } from './styles.ts'
import type { CardAction } from './types.ts'

/**
 * Thanh nút của một thẻ (HITL): server quyết định nút nào có và bấm được (docs/card-schema.md mục 4).
 * Bấm: (nhập liệu nếu có) -> (hộp xác nhận nếu có `confirm`) -> "Đang lưu…" và khóa mọi nút -> thành công thì giữ khóa
 * và báo cha tải lại luồng; 409 thì hiện cảnh báo người khác đã xử lý trước kèm nút tải lại; lỗi khác thì mở khóa và báo lỗi.
 *
 * Bàn phím: mở biểu mẫu hoặc hộp xác nhận thì focus chuyển vào đó, Esc hoặc "Quay lại" đóng và trả focus về nút vừa bấm.
 * Khi biểu mẫu hoặc hộp xác nhận đang mở, hàng nút ẩn đi để không có hai bản của cùng một nút cho trình đọc màn hình.
 */

type Phase =
  | { k: 'idle' }
  | { k: 'form'; id: string }
  | { k: 'confirm'; id: string }
  | { k: 'saving'; id: string }
  | { k: 'done'; id: string }
  | { k: 'conflict'; message: string }
  | { k: 'error'; id: string; message: string }

export interface ActionResult {
  action: CardAction
  data: unknown
}

/** Server đã tự thêm "Không hoàn tác được." vào `consequence` thì không nối lần nữa. */
function consequenceText(consequence: string, irreversible: boolean): string {
  if (!irreversible || /không hoàn tác/i.test(consequence)) return consequence
  return `${consequence} Không hoàn tác được.`.trim()
}

export default function ActionBar({
  actions,
  onDone,
  onReload,
  footnote,
  extra,
  locked = false,
  reasonsInRows = [],
}: {
  actions: CardAction[]
  /** Ghi thành công: cha tải lại luồng (thẻ mới thay thẻ này). */
  onDone: (r: ActionResult) => void
  /** 409 version_conflict: tải lại luồng để thấy phân công hiện tại. */
  onReload: () => void
  footnote?: string
  /** Nút phụ không gọi API (vd "Sửa từng tiết" của period_plan), đặt sau các nút của server. */
  extra?: ReactNode
  /** Cha đang ở chế độ khác (vd đang sửa bảng) và muốn khóa các nút không liên quan. */
  locked?: boolean
  /** Nút mà lý do khóa đã hiện ngay trên từng dòng của thẻ: không in lại lần nữa dưới thanh nút (vẫn đọc được qua aria). */
  reasonsInRows?: string[]
}) {
  const [phase, setPhase] = useState<Phase>({ k: 'idle' })
  const [values, setValues] = useState<Record<string, InputValues>>({})
  const rootRef = useRef<HTMLDivElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const returnTo = useRef<string | null>(null)
  const uid = useId()

  const panelOpen = phase.k === 'form' || phase.k === 'confirm'
  const panelKey = panelOpen ? `${phase.k}:${phase.id}` : null

  // Mở biểu mẫu/hộp xác nhận: đưa focus vào đó. Đóng: trả focus về nút đã mở nó.
  useEffect(() => {
    if (panelKey) {
      ;(panelRef.current ?? formRef.current)?.focus()
    } else if (returnTo.current) {
      const id = returnTo.current
      returnTo.current = null
      rootRef.current?.querySelector<HTMLElement>(`[data-action="${id}"]`)?.focus()
    }
  }, [panelKey])

  if (actions.length === 0 && !extra) return null
  const valuesOf = (a: CardAction) => values[a.id] ?? initialValues(a.inputs)
  const current = 'id' in phase ? actions.find((a) => a.id === phase.id) : undefined
  const busy = phase.k === 'saving' || phase.k === 'done' || phase.k === 'conflict'

  async function run(a: CardAction) {
    returnTo.current = null
    setPhase({ k: 'saving', id: a.id })
    try {
      const data = await api.cardAction(a, fillBody(a, valuesOf(a)))
      // Nút chỉ soạn bản nháp (trả về một thẻ handover_draft, chưa ghi gì) thì mở khóa ngay: thẻ này không đổi sau đó.
      const isDraft = (data as { type?: string } | null)?.type === 'handover_draft'
      setPhase(isDraft ? { k: 'idle' } : { k: 'done', id: a.id })
      onDone({ action: a, data })
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.code === 'version_conflict') {
        setPhase({ k: 'conflict', message: err.message })
      } else {
        setPhase({ k: 'error', id: a.id, message: err instanceof ApiError ? err.message : 'Không lưu được, vui lòng thử lại' })
      }
    }
  }

  function next(a: CardAction, from: 'click' | 'form') {
    if (from === 'click') returnTo.current = a.id
    if (from === 'click' && a.inputs.length > 0) return setPhase({ k: 'form', id: a.id })
    if (a.confirm) return setPhase({ k: 'confirm', id: a.id })
    returnTo.current = null
    void run(a)
  }

  function back() {
    setPhase({ k: 'idle' })
  }

  function onPanelKey(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.stopPropagation()
      back()
    }
  }

  const missing = current && phase.k === 'form' ? missingInputs(current.inputs, valuesOf(current)) : []
  const titleId = `${uid}-t`
  const bodyId = `${uid}-b`

  return (
    <div ref={rootRef} className="border-t border-border px-4 py-3">
      {phase.k === 'conflict' && (
        <div role="alert" className="mb-3 flex flex-wrap items-start gap-3 rounded-md border border-waiting bg-waiting/10 p-3">
          <span className="min-w-0 flex-1">
            <strong className="block font-medium">Người khác đã xử lý trước bạn</strong>
            <span className="text-muted-foreground">
              {phase.message} Thao tác của bạn chưa được ghi, không có gì bị ghi đè.
            </span>
          </span>
          <button type="button" className={BTN.secondary} onClick={onReload}>
            Tải lại
          </button>
        </div>
      )}
      {phase.k === 'error' && (
        <p role="alert" className="mb-3 rounded-md border border-destructive/40 bg-destructive/5 p-2 text-destructive-text">
          {phase.message}
        </p>
      )}

      {current && phase.k === 'form' && (
        <form
          ref={formRef}
          tabIndex={-1}
          aria-labelledby={titleId}
          className="flex flex-col gap-3 rounded-md border border-border bg-muted p-3 outline-none"
          onKeyDown={onPanelKey}
          onSubmit={(e) => {
            e.preventDefault()
            if (missing.length === 0) next(current, 'form')
          }}
        >
          <p id={titleId} className="m-0 font-medium">
            {current.label}
          </p>
          {current.inputs.map((i) => (
            <InputField
              key={i.name}
              input={i}
              value={valuesOf(current)[i.name]}
              onChange={(v) => setValues({ ...values, [current.id]: { ...valuesOf(current), [i.name]: v } })}
            />
          ))}
          {missing.length > 0 && (
            <p role="status" className="m-0 text-sm text-muted-foreground">
              Cần nhập: {missing.map((m) => m.label).join(', ')}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <button type="submit" className={BTN.primary} disabled={missing.length > 0}>
              Tiếp tục
            </button>
            <button type="button" className={BTN.secondary} onClick={back}>
              Quay lại
            </button>
          </div>
        </form>
      )}

      {current?.confirm && phase.k === 'confirm' && (
        <div
          ref={panelRef}
          role="alertdialog"
          aria-labelledby={titleId}
          aria-describedby={bodyId}
          tabIndex={-1}
          onKeyDown={onPanelKey}
          className="rounded-md border border-foreground p-3 outline-none"
        >
          <p id={titleId} className="m-0 font-semibold">
            {current.confirm.title}
          </p>
          <p id={bodyId} className="m-0 mt-1 text-muted-foreground">
            {consequenceText(current.confirm.consequence, current.confirm.irreversible)}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className={current.kind === 'danger' ? BTN.danger : BTN.primary} onClick={() => void run(current)}>
              {current.label}
            </button>
            <button type="button" className={BTN.secondary} onClick={back}>
              Quay lại
            </button>
          </div>
        </div>
      )}

      {!panelOpen && (
        <div className="flex flex-wrap items-center gap-2">
          {actions.map((a) => {
            const saving = phase.k === 'saving' && phase.id === a.id
            const disabled = a.disabled_reason !== null || busy || locked
            return (
              <button
                key={a.id}
                type="button"
                data-action={a.id}
                className={BTN[a.kind] ?? BTN.secondary}
                disabled={disabled}
                aria-busy={saving || undefined}
                aria-describedby={a.disabled_reason && !reasonsInRows.includes(a.id) ? `${uid}-why-${a.id}` : undefined}
                aria-description={a.disabled_reason && reasonsInRows.includes(a.id) ? a.disabled_reason : undefined}
                onClick={() => next(a, 'click')}
              >
                {saving ? 'Đang lưu…' : phase.k === 'done' && phase.id === a.id ? 'Đã lưu' : a.label}
              </button>
            )
          })}
          {extra}
          {footnote && <span className="ml-auto text-sm text-muted-foreground">{footnote}</span>}
        </div>
      )}
      {!panelOpen &&
        actions
          .filter((a) => a.disabled_reason && !reasonsInRows.includes(a.id))
          .map((a) => (
            <p key={a.id} id={`${uid}-why-${a.id}`} className="m-0 mt-2 text-sm text-muted-foreground">
              <span className="font-medium">{a.label}:</span> {a.disabled_reason}
            </p>
          ))}
    </div>
  )
}
