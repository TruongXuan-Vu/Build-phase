const COLORS: [test: RegExp, short: string, bg: string][] = [
  [/^toán/, 'Toán', '#8EB8FF'],
  [/văn/, 'Văn', '#FF9EB5'],
  [/anh/, 'Anh', '#FFD25E'],
  [/khoa học tự nhiên|khtn/, 'KHTN', '#5FE0B0'],
  [/lịch sử|địa lí|địa lý/, 'Sử–Địa', '#FFB07A'],
  [/công dân|gdcd/, 'GDCD', '#C4A8FF'],
  [/thể chất|thể dục|gdtc/, 'Thể dục', '#9CE24F'],
  [/nghệ thuật|âm nhạc|mĩ thuật/, 'N.thuật', '#F59AF0'],
  [/công nghệ/, 'C.nghệ', '#5FD3F0'],
  [/tin học|^tin/, 'Tin', '#7FA0FF'],
  [/trải nghiệm|hđtn/, 'HĐTN', '#E9D26B'],
  [/dưới cờ|chào cờ/, 'Chào cờ', '#D5DBE6'],
  [/địa phương/, 'GDĐP', '#FFA9A0'],
]

export function subjectLook(name: string): { short: string; dot: string } {
  const hit = COLORS.find(([re]) => re.test(name.trim().toLowerCase()))
  return hit ? { short: hit[1], dot: hit[2] } : { short: name, dot: '#B9C0BC' }
}
