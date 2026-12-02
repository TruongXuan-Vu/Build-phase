// Lấy OpenAPI từ app Python rồi sinh src/api/schema.ts, không cần chạy máy chủ.
// Đặt PYTHON khi repo không có .venv (ví dụ trong git worktree).
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'
import openapiTS, { astToString } from 'openapi-typescript'

const root = fileURLToPath(new URL('../../..', import.meta.url))
const venv = `${root}.venv/bin/python`
const python = process.env.PYTHON ?? (fs.existsSync(venv) ? venv : 'python3')
const MARK = '<<<openapi>>>'
const stdout = execFileSync(python, ['-c', `import json\nfrom src.main import app\nprint("${MARK}" + json.dumps(app.openapi()))`], { cwd: root, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 })
const spec = JSON.parse(stdout.slice(stdout.indexOf(MARK) + MARK.length))
fs.writeFileSync(new URL('../src/api/schema.ts', import.meta.url), `// Sinh bởi npm run gen:api, không sửa tay.\n${astToString(await openapiTS(spec))}`)
console.log(`src/api/schema.ts: ${Object.keys(spec.paths).length} đường dẫn`)
