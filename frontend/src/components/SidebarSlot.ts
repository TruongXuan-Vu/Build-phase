import { createContext, useContext } from 'react'

/** Chỗ trong thanh bên để trang đang mở gắn nội dung riêng (Trợ lý gắn danh sách luồng). */
export const SidebarSlotContext = createContext<HTMLElement | null>(null)

/** Đóng ngăn kéo thanh bên trên điện thoại (chọn xong một luồng thì trả màn hình lại cho thẻ). */
export const SidebarCloseContext = createContext<() => void>(() => {})

export function useSidebarSlot(): HTMLElement | null {
  return useContext(SidebarSlotContext)
}

export function useCloseSidebar(): () => void {
  return useContext(SidebarCloseContext)
}
