export function ChatPanel({ className = '' }: { className?: string; onClose?: () => void }) {
  return <aside aria-label="Trò chuyện với trợ lý" className={`glass-light rounded-[20px] ${className}`} />
}
