import { useEffect, useState } from 'react'

/** Giờ hiện tại trong ngày (phút từ 00:00). Ngày vẫn là ngày demo đóng băng; chỉ giờ chạy theo đồng hồ thật.
 *  ?now=HH:MM cố định giờ (ảnh chụp, kiểm thử). Cập nhật mỗi 20 giây. */
const fixed = (() => {
  const m = /^(\d{1,2}):(\d{2})$/.exec(new URLSearchParams(location.search).getAll('now').at(-1) ?? '')
  return m ? Number(m[1]) * 60 + Number(m[2]) : null
})()
/** Giờ hiện tại không qua hook, cho hàm thuần như lời chào của trợ lý. */
export const nowMinutes = () => fixed ?? read()
const read = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes() }
export function useNow(): number {
  const [m, setM] = useState(() => fixed ?? read())
  useEffect(() => {
    if (fixed !== null) return
    const id = setInterval(() => setM(read()), 20_000)
    return () => clearInterval(id)
  }, [])
  return m
}
