import assert from 'node:assert/strict'
import { test } from 'node:test'
import { passwordProblem } from '../src/data/password.ts'

const ok = { current: 'mat-khau-cu', next: 'mat-khau-moi', again: 'mat-khau-moi' }

test('đủ ba ô, đủ dài, khác mật khẩu cũ và gõ lại giống nhau thì gửi được', () => {
  assert.equal(passwordProblem(ok), '')
})

test('mỗi lỗi một câu, báo lỗi người dùng cần sửa trước', () => {
  assert.match(passwordProblem({ ...ok, current: '' }), /mật khẩu hiện tại/)
  assert.match(passwordProblem({ ...ok, next: 'chin-ky-t', again: 'khac' }), /ít nhất 10 ký tự/)
  assert.match(passwordProblem({ ...ok, next: ok.current, again: ok.current }), /khác mật khẩu hiện tại/)
  assert.match(passwordProblem({ ...ok, again: 'mat-khau-moj' }), /chưa giống nhau/)
})

test('đếm ký tự như máy chủ, một biểu tượng là một ký tự', () => {
  assert.match(passwordProblem({ ...ok, next: '😀😀😀😀😀', again: '😀😀😀😀😀' }), /ít nhất 10 ký tự/)
})
