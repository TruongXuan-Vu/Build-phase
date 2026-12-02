import { PACKAGE } from '../src/data/scenario.ts'
import { T } from '../src/data/school.ts'
for (const p of PACKAGE) { console.log(p.key, 'subj', p.cell.subject, 'co?', p.cell.teachers.length)
  for (const pl of p.plans) console.log('  ', pl.kind, T.get(pl.who)?.alias, '|', pl.reasons.join(' / '), '| W:', pl.warnings.join(','))
  console.log('  cand', p.candidates.slice(0,4).map(c=>T.get(c.id)!.alias+':'+c.warnings.join(';')).join(' , ')) }
