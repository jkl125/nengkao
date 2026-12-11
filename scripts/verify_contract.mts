import fs from 'node:fs'
import { judgeSlope } from '../src/logic/slopeJudge'
import { buildPlan } from '../src/logic/planEngine'

const cases = JSON.parse(fs.readFileSync('contracts/cases.json', 'utf-8'))

let failures = 0
function check(cond, msg) {
  if (!cond) {
    failures++
    console.log('  ✗ ' + msg)
  } else {
    console.log('  ✓ ' + msg)
  }
}

for (const c of cases.slope) {
  const j = judgeSlope(c.expr)
  check(j.verdict === c.verdict, `slope ${c.expr} verdict=${j.verdict}`)
  check(j.orderConsistent === c.orderConsistent, `slope ${c.expr} orderConsistent`)
  if (c.numericValue !== null) check(Math.abs(j.numericValue - c.numericValue) < 1e-9, `slope ${c.expr} value=${j.numericValue}`)
}

const POINTS = ['read-coords', 'slope', 'intercept', 'two-point-form']
for (const c of cases.plans) {
  const nodes = {}
  for (const p of POINTS) nodes[p] = { status: 'untested', evidence: '' }
  for (const [p, st] of Object.entries(c.nodes)) nodes[p] = { status: st.status, evidence: '' }
  const plan = buildPlan(nodes, c.budget)
  const titles = plan.fitted.map((t) => t.title)
  check(JSON.stringify(titles) === JSON.stringify(c.expectFitTitles), `${c.name} fitTitles`)
  check(plan.total === c.total, `${c.name} total=${plan.total}`)
  const names = plan.deferred.map((d) => d.pointName)
  for (const n of c.expectDeferPointNames || []) check(names.includes(n), `${c.name} defer has ${n}`)
  if (c.expectDeferContainsTitle) {
    const dts = plan.deferred.map((d) => d.title)
    check(dts.includes(c.expectDeferContainsTitle), `${c.name} defer has ${c.expectDeferContainsTitle}`)
  }
}

if (failures) {
  console.log(`\n前端契约校验失败：${failures} 项`)
  process.exit(1)
}
console.log('\n前端契约校验通过 ✅（与 contracts/cases.json 一致）')