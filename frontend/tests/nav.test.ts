import assert from 'node:assert/strict'
import { test } from 'node:test'
import { phoneNav, rolesWith } from '../src/state/nav.ts'

test('trang Tài khoản chỉ có ở quản trị, trên điện thoại nằm ngay thanh dưới', () => {
  assert.deepEqual(rolesWith('accounts'), ['admin'])
  const { bar, rest } = phoneNav('admin')
  assert.ok(bar.some((x) => x.v === 'accounts'))
  assert.ok(bar.length <= 3 && rest.length > 0)
})
