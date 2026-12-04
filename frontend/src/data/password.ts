const MIN_LENGTH = 10

export function passwordProblem({ current, next, again }: { current: string; next: string; again: string }): string {
  if (!current) return 'Bạn nhập mật khẩu hiện tại.'
  if ([...next].length < MIN_LENGTH) return `Mật khẩu mới cần ít nhất ${MIN_LENGTH} ký tự.`
  if (next === current) return 'Mật khẩu mới phải khác mật khẩu hiện tại.'
  if (next !== again) return 'Hai lần nhập mật khẩu mới chưa giống nhau.'
  return ''
}
