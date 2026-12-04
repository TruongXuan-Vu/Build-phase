import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { test } from 'node:test'

const SRC = path.join(import.meta.dirname, '../src')
const BAD = /(?<![\w-])(text-\[[\d.]+(px|rem)\]|text-(lg|2xl|[4-9]xl)|uppercase)(?![\w-])/g

test('chỉ dùng cỡ chữ khai báo trong tokens.css, không viết hoa cả dòng', () => {
  const files = fs.readdirSync(SRC, { recursive: true, encoding: 'utf8' }).filter((f) => f.endsWith('.tsx'))
  assert.ok(files.length > 20)
  const hits = files.flatMap((f) => [...fs.readFileSync(path.join(SRC, f), 'utf8').matchAll(BAD)].map((m) => `${f}: ${m[0]}`))
  assert.deepEqual(hits, [])
})
