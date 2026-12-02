import { buildPackage } from '../src/data/planner.ts'
import { T } from '../src/data/school.ts'
const pk = buildPackage('gv21', 2)
console.log(pk.length, 'tiết')
for (const p of pk) console.log(p.key, p.cell.subject, '→', p.recommended, '|', p.plans.map((x) => `${x.kind}:${T.get(x.who)?.alias}`).join(' · '), '| cand', p.candidates.slice(0, 3).map((c) => `${T.get(c.id)?.alias}(${c.score})`).join(','))
import { COVER_REQ, HEAD, TODAY_ABSENT, TODAY_PKG } from '../src/data/scenario.ts'
console.log('coverReq', T.get(COVER_REQ.from)?.alias, COVER_REQ.cell.class, 'head', T.get(HEAD)?.alias, 'todayAbsent', T.get(TODAY_ABSENT)?.alias, TODAY_PKG.map(p => p.key + ':' + p.recommended))
