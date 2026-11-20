import { APP_NAME } from '../lib/config.ts'

/** Biểu tượng bốn ô của ứng dụng: hai ô đậm, hai ô nhạt, trong khung viền mảnh. */
export function Logo({ size = 20 }: { size?: number }) {
  return (
    <span
      aria-hidden="true"
      style={{ width: size, height: size }}
      className="grid flex-none grid-cols-2 gap-0.5 rounded border border-border bg-background p-0.5"
    >
      <span className="rounded-[2px] bg-foreground" />
      <span className="rounded-[2px] bg-input/50" />
      <span className="rounded-[2px] bg-input/50" />
      <span className="rounded-[2px] bg-foreground" />
    </span>
  )
}

/** Logo cùng tên ứng dụng. */
export function Brand({ className = '' }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2.5 font-display text-sm font-semibold tracking-tight text-foreground ${className}`}>
      <Logo />
      {APP_NAME}
    </span>
  )
}
