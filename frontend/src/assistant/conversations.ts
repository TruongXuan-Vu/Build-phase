import { createContext, useContext, useState, type Dispatch, type SetStateAction } from 'react'
import type { Conversation } from './chat.ts'

/** Các cuộc trò chuyện với Trợ lý, theo id luồng đang mở (hoặc khóa của cuộc trò chuyện mới). */
export type Conversations = Record<string, Conversation>
export type ConversationsState = [Conversations, Dispatch<SetStateAction<Conversations>>]

/**
 * Giữ hội thoại ở khung chung (Layout) thay vì trong trang Trợ lý: sang Nhật ký hoặc Ủy quyền rồi quay lại thì tin nhắn
 * và bản nháp chưa lưu vẫn còn. Chỉ nằm trong bộ nhớ của trang (tải lại là mất, như phiên đăng nhập); Layout dựng lại
 * khi đổi người dùng hoặc đổi vai trò để không ai thấy hội thoại và thẻ của vai trò trước.
 */
export const ConversationsContext = createContext<ConversationsState | null>(null)

/** Trang Trợ lý dùng hook này; không có khung chung (test dựng riêng trang) thì giữ tạm trong chính trang. */
export function useConversations(): ConversationsState {
  const shared = useContext(ConversationsContext)
  const local = useState<Conversations>({})
  return shared ?? local
}
