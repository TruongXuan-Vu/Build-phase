// Fixture thẻ dùng chung với backend: tests/fixtures/cards/*.json (cùng file mà test backend đối chiếu với card builder).
// Dùng làm dữ liệu mock để dựng giao diện thẻ mà không cần backend; KHÔNG tự suy quyền: nút nào bấm được đã có sẵn trong fixture.
// Mỗi file có đúng hình dạng của GET /threads/{id} (ThreadDetail).

import type { CardType, ThreadDetail } from './types.ts'

const modules = import.meta.glob('../../../tests/fixtures/cards/*.json', { eager: true, import: 'default' }) as Record<
  string,
  ThreadDetail
>

/** Tên fixture (không có .json) -> luồng. */
export const cardFixtures: Readonly<Record<string, ThreadDetail>> = Object.fromEntries(
  Object.entries(modules).map(([path, detail]) => [path.split('/').at(-1)!.replace(/\.json$/, ''), detail]),
)

export function loadCardFixture(name: string): ThreadDetail {
  const detail = cardFixtures[name]
  if (!detail) throw new Error(`Không có fixture thẻ "${name}"; có: ${Object.keys(cardFixtures).join(', ')}`)
  return structuredClone(detail)
}

/** Các fixture có chứa thẻ thuộc loại `type`. */
export function fixturesOfType(type: CardType): string[] {
  return Object.entries(cardFixtures)
    .filter(([, detail]) => detail.cards.some((c) => c.type === type))
    .map(([name]) => name)
}
