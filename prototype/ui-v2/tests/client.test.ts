import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ApiError, createClient } from '../src/api/client.ts'

const user = { id: 'u1', role: 'teacher', roles: [] }
const reply = (status: number, body: unknown) => new Response(body === undefined ? null : JSON.stringify(body), { status })

function server({ refresh = () => reply(200, { access_token: 'new', user }) } = {}) {
  let valid = 'old'
  const calls: string[] = []
  const client = createClient(async (input, init) => {
    const url = String(input)
    calls.push(url)
    const token = new Headers(init?.headers).get('Authorization')
    if (url.endsWith('/auth/login')) return reply(200, { access_token: 'old', user })
    if (url.endsWith('/auth/refresh')) {
      await new Promise((r) => setTimeout(r, 5))
      const res = refresh()
      if (res.ok) valid = 'new'
      return res
    }
    if (token !== `Bearer ${valid}`) return reply(401, { error: { code: 'unauthorized', message: 'Phiên hết hạn' } })
    return reply(200, [])
  })
  return { client, calls, expire: () => { valid = 'new' } }
}

test('nhiều lời gọi cùng gặp 401 chỉ làm mới phiên một lần rồi gọi lại', async () => {
  const { client, calls, expire } = server()
  await client.login('a', 'b')
  expire()
  const all = await Promise.all([client.get('/api/v1/threads'), client.get('/api/v1/cases'), client.get('/api/v1/cover/todo')])
  assert.deepEqual(all, [[], [], []])
  assert.equal(calls.filter((c) => c.endsWith('/auth/refresh')).length, 1)
})

test('hết phiên thật thì báo đăng xuất và trả lỗi của máy chủ', async () => {
  const { client, expire } = server({ refresh: () => reply(401, { error: { code: 'unauthorized', message: 'x' } }) })
  const seen: unknown[] = []
  client.onSession((s) => seen.push(s))
  await client.login('a', 'b')
  expire()
  await assert.rejects(client.get('/api/v1/threads'), (e: ApiError) => e.status === 401 && e.message === 'Phiên hết hạn')
  assert.equal(seen.at(-1), null)
})

test('máy chủ lỗi lúc làm mới phiên thì không đăng xuất người dùng', async () => {
  const { client, expire } = server({ refresh: () => reply(503, undefined) })
  const seen: unknown[] = []
  client.onSession((s) => seen.push(s))
  await client.login('a', 'b')
  expire()
  await assert.rejects(client.get('/api/v1/threads'), (e: ApiError) => e.status === 503)
  assert.equal(seen.length, 1)
})
