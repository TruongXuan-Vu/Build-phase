const COLORS: [test: RegExp, short: string, bg: string][] = [
  [/^toán/, 'Toán', '#7FA8E8'],
  [/văn/, 'Văn', '#E891A8'],
  [/anh/, 'Anh', '#E9C46A'],
  [/khoa học tự nhiên|khtn/, 'KHTN', '#5BC4A0'],
  [/lịch sử|địa lí|địa lý/, 'Sử–Địa', '#E8A87C'],
  [/công dân|gdcd/, 'GDCD', '#A78BFA'],
  [/thể chất|thể dục|gdtc/, 'Thể dục', '#8FBF6B'],
  [/nghệ thuật|âm nhạc|mĩ thuật/, 'N.thuật', '#DB8FD0'],
  [/công nghệ/, 'C.nghệ', '#5BB8D9'],
  [/tin học|^tin/, 'Tin', '#6E96E8'],
  [/trải nghiệm|hđtn/, 'HĐTN', '#D4BC6B'],
  [/dưới cờ|chào cờ/, 'Chào cờ', '#B9C2CC'],
  [/địa phương/, 'GDĐP', '#E89590'],
]

export function subjectLook(name: string): { short: string; dot: string } {
  const hit = COLORS.find(([re]) => re.test(name.trim().toLowerCase()))
  return hit ? { short: hit[1], dot: hit[2] } : { short: name, dot: '#B9C0BC' }
}
