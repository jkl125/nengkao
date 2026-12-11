const mem: Record<string, string> = {}
;(globalThis as any).localStorage = {
  getItem: (k: string) => (k in mem ? mem[k] : null),
  setItem: (k: string, v: string) => {
    mem[k] = v
  },
  removeItem: (k: string) => {
    delete mem[k]
  }
}

const { useNengkao } = await import('./src/composables/useNengkao')
const { judgeSlope } = await import('./src/logic/slopeJudge')
const { buildPlan } = await import('./src/logic/planEngine')

const ctx = useNengkao()
const ids = ['read-coords', 'slope', 'intercept', 'two-point-form']
const label: Record<string, string> = {
  untested: '未测',
  needs_hint: '需要提示',
  mastered: '独立做对'
}

function dump(title: string) {
  const s = ctx.state
  console.log('\n=== ' + title + ' ===')
  for (const id of ids) {
    const n = (s.nodes as any)[id]
    console.log(`  地图 · ${id}: ${label[n.status]}${n.errorPattern ? '（' + n.errorPattern + '）' : ''}`)
  }
  const p = buildPlan(s.nodes, s.budget)
  console.log(`  计划（${s.budget} 分钟，合计 ${p.total}）:`)
  p.fitted.forEach((t: any) => console.log(`    · ${t.title} [${t.minutes}′] → ${t.pointName}`))
  p.deferred.forEach((d: any) => console.log(`    ↷ 顺延 ${d.title}：${d.reason}`))
  p.exempted.forEach((e: any) => console.log(`    ✓ 免修 ${e.pointName}：${e.reason}`))
}

ctx.reset()
const j1 = judgeSlope('(3-7)/(3-1)')
console.log('[判分] (3-7)/(3-1) =>', j1.verdict, '数值=', j1.numericValue, '顺序一致=', j1.orderConsistent)
ctx.submitSlope('(3-7)/(3-1)', false)
dump('场景1：斜率算式取点顺序不一致')
ctx.submitInterceptIsolated(1, false)
dump('场景1b：随后单独测截距（给正确 k=2）')

ctx.reset()
const j2 = judgeSlope('(7-3)/(3-1)')
console.log('\n[判分] (7-3)/(3-1) =>', j2.verdict, '数值=', j2.numericValue)
ctx.submitSlope('(7-3)/(3-1)', false)
ctx.submitIntercept(2, false)
dump('场景2：斜率正确但截距错误')

ctx.reset()
const j3 = judgeSlope('(3-7)/(1-3)')
console.log('\n[判分] (3-7)/(1-3) =>', j3.verdict, '数值=', j3.numericValue, '顺序一致=', j3.orderConsistent)
ctx.submitSlope('(3-7)/(1-3)', false)
ctx.submitIntercept(1, false)
dump('场景3：分子分母同时反向且结果正确（应判对）')

ctx.reset()
ctx.submitSlope('(7-3)/(3-1)', false)
ctx.submitIntercept(2, false)
ctx.setBudget(10)
dump('场景2 的预算改为 10 分钟（看任务取舍）')

console.log('\n断言：')
function assert(cond: boolean, msg: string) {
  if (!cond) throw new Error('断言失败：' + msg)
  console.log('  ✓ ' + msg)
}
assert(j1.verdict === 'inconsistent_order', '顺序不一致 -> 归为 inconsistent_order')
assert(j1.numericValue === -2, '顺序不一致时数值为 -2')
assert(j3.verdict === 'correct' && j3.orderConsistent, '同时反向 (3-7)/(1-3) -> 判对')
assert(j3.numericValue === 2, '同时反向数值仍为 2')
console.log('\n全部断言通过 ✅')