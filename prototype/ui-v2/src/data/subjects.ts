import type { SubjectId } from './types.ts'
// Màu theo môn: nền đặc + chữ; mọi cặp đạt ≥ 4,5:1 (kiểm bằng scripts/a11y.mjs).
export const SUBJECTS: Record<SubjectId, { name: string; short: string; bg: string; fg: string }> = {
  toan: { name: 'Toán', short: 'Toán', bg: '#8EB8FF', fg: '#0A1F4D' },
  van: { name: 'Ngữ văn', short: 'Văn', bg: '#FF9EB5', fg: '#4A0720' },
  anh: { name: 'Tiếng Anh', short: 'Anh', bg: '#FFD25E', fg: '#3D2A00' },
  khtn: { name: 'Khoa học tự nhiên', short: 'KHTN', bg: '#5FE0B0', fg: '#00362A' },
  sudia: { name: 'Lịch sử và Địa lí', short: 'Sử–Địa', bg: '#FFB07A', fg: '#4A1C00' },
  gdcd: { name: 'Giáo dục công dân', short: 'GDCD', bg: '#C4A8FF', fg: '#2A0F66' },
  gdtc: { name: 'Giáo dục thể chất', short: 'Thể dục', bg: '#9CE24F', fg: '#1C3300' },
  nt: { name: 'Nghệ thuật', short: 'N.thuật', bg: '#F59AF0', fg: '#4A0847' },
  cn: { name: 'Công nghệ', short: 'C.nghệ', bg: '#5FD3F0', fg: '#00323F' },
  tin: { name: 'Tin học', short: 'Tin', bg: '#7FA0FF', fg: '#0C1B5C' },
  hdtn: { name: 'Hoạt động trải nghiệm, hướng nghiệp', short: 'HĐTN', bg: '#E9D26B', fg: '#3A3000' },
  shdc: { name: 'Sinh hoạt dưới cờ', short: 'Chào cờ', bg: '#D5DBE6', fg: '#1B2433' },
  ndgd: { name: 'Nội dung giáo dục địa phương', short: 'NDGDĐP', bg: '#FFA9A0', fg: '#4D0F08' },
}
export const NONLESSON = {
  selfstudy: { label: 'Tự học', bg: '#E6EAF2', fg: '#1B2433' },
  review: { label: 'Ôn HSG', bg: '#E6EAF2', fg: '#1B2433' },
  sinh_hoat: { label: 'Chào cờ', bg: '#D5DBE6', fg: '#1B2433' },
  other: { label: 'Hoạt động', bg: '#E6EAF2', fg: '#1B2433' },
  free: { label: '', bg: 'transparent', fg: '#1B2433' },
}
