import type { NodeState, PointId } from '../types'

export const POINT_NAMES: Record<PointId, string> = {
  'read-coords': '读坐标',
  slope: '求斜率',
  intercept: '代入求截距',
  'two-point-form': '由两点求解析式'
}

const PREREQ: Record<PointId, PointId[]> = {
  'read-coords': [],
  slope: ['read-coords'],
  intercept: ['read-coords'],
  'two-point-form': ['slope', 'intercept']
}

export interface PlanTask {
  key: string
  title: string
  minutes: number
  pointId: PointId
  pointName: string
  basis: string
}

export interface PlanDeferred {
  key: string
  title: string
  pointName: string
  reason: string
}

export interface PlanExempt {
  pointName: string
  reason: string
}

export interface PlanResult {
  fitted: PlanTask[]
  deferred: PlanDeferred[]
  exempted: PlanExempt[]
  total: number
  budget: number
}

interface TaskTemplate {
  key: string
  title: string
  minutes: number
  pointId: PointId
  basis: string
}

const TEMPLATES: Record<string, TaskTemplate[]> = {
  'slope:needs_hint': [
    {
      key: 'slope-teach',
      title: '斜率公式纠错讲解（示例讲解）',
      minutes: 5,
      pointId: 'slope',
      basis:
        '错误模式为「分子和分母使用了不一致的取点顺序」，先纠正公式理解：k=(y2-y1)/(x2-x1)，分子分母必须使用一致的取点顺序'
    },
    {
      key: 'slope-drill-1',
      title: '斜率顺序对比变式题（第1题）',
      minutes: 4,
      pointId: 'slope',
      basis: '针对「分子分母取点顺序不一致」做正反顺序对比练习，第 1 题'
    },
    {
      key: 'slope-drill-2',
      title: '斜率顺序对比变式题（第2题）',
      minutes: 4,
      pointId: 'slope',
      basis: '针对「分子分母取点顺序不一致」做正反顺序对比练习，第 2 题'
    },
    {
      key: 'slope-check',
      title: '公式复述与自我检查',
      minutes: 2,
      pointId: 'slope',
      basis: '养成「分子分母取点顺序一致」的检查习惯，考前 30 秒可完成自检'
    }
  ],
  'intercept:needs_hint': [
    {
      key: 'intercept-teach',
      title: '代入法求截距讲解（示例讲解）',
      minutes: 4,
      pointId: 'intercept',
      basis: '把已知点代入 y=kx+b 求截距时算错，重讲 b=y0-k·x0 的代入书写步骤（先乘后减）'
    },
    {
      key: 'intercept-drill-1',
      title: '代入求截距变式题（第1题）',
      minutes: 4,
      pointId: 'intercept',
      basis: '针对代入计算错误做专项变式，第 1 题，固定「先乘后减」的书写步骤'
    },
    {
      key: 'intercept-drill-2',
      title: '代入求截距变式题（第2题）',
      minutes: 4,
      pointId: 'intercept',
      basis: '针对代入计算错误做专项变式，第 2 题，固定「先乘后减」的书写步骤'
    }
  ],
  'two-point-form:chain': [
    {
      key: 'twopoint-chain',
      title: '两点求解析式完整题×1',
      minutes: 3,
      pointId: 'two-point-form',
      basis: '斜率已独立掌握、截距本次已补弱，用完整题串联「求斜率→求截距→写解析式」全流程，直击三天后考点'
    }
  ]
}

const DEFERRED_REASONS: Partial<Record<PointId, string>> = {
  intercept:
    '斜率算错时代入值无效，无法判断截距掌握情况（未测）；今晚预算已用于斜率专项，建议明天先用 1 道代入题补测'
}

export function buildPlan(nodes: Record<PointId, NodeState>, budget: number, daysToExam = 3): PlanResult {
  const ids = Object.keys(nodes) as PointId[]
  const weak = ids.filter((p) => nodes[p].status === 'needs_hint')
  const untested = ids.filter((p) => nodes[p].status === 'untested')
  const mastered = ids.filter((p) => nodes[p].status === 'mastered')

  const selected: PlanTask[] = []
  for (const pid of weak) {
    for (const t of TEMPLATES[`${pid}:needs_hint`] ?? []) {
      selected.push({ ...t, pointName: POINT_NAMES[t.pointId] })
    }
  }

  const tfPrereq = PREREQ['two-point-form']
  const tfReady = tfPrereq.every((p) => nodes[p].status === 'mastered' || weak.includes(p))
  if (tfReady && nodes['two-point-form'].status !== 'mastered') {
    for (const t of TEMPLATES['two-point-form:chain']) {
      selected.push({ ...t, pointName: POINT_NAMES[t.pointId] })
    }
  }

  let used = 0
  const fitted: PlanTask[] = []
  const deferred: PlanDeferred[] = []
  const blockedPoints = new Set<PointId>()
  for (const task of selected) {
    if (used + task.minutes <= budget) {
      fitted.push(task)
      used += task.minutes
    } else {
      blockedPoints.add(task.pointId)
      deferred.push({
        key: task.key,
        title: task.title,
        pointName: task.pointName,
        reason: `超出今晚 ${budget} 分钟预算（已排满 ${used} 分钟）`
      })
    }
  }

  const covered = new Set<PointId>([...fitted.map((t) => t.pointId), ...blockedPoints])
  for (const pid of untested) {
    if (covered.has(pid)) continue
    if (DEFERRED_REASONS[pid]) {
      deferred.push({
        key: `defer-${pid}`,
        title: `${POINT_NAMES[pid]}专项练习`,
        pointName: POINT_NAMES[pid],
        reason: DEFERRED_REASONS[pid] as string
      })
    } else {
      const prereqWeak = PREREQ[pid]
        .filter((p) => nodes[p].status === 'needs_hint' || nodes[p].status === 'untested')
        .map((p) => POINT_NAMES[p])
      const reason =
        prereqWeak.length > 0
          ? `先修「${prereqWeak.join('、')}」未稳固，先补先修；距考试还有 ${daysToExam} 天，建议最晚第 ${
              daysToExam - 1
            } 天补上`
          : `超出今晚 ${budget} 分钟预算`
      deferred.push({
        key: `defer-${pid}`,
        title: `${POINT_NAMES[pid]}专项练习`,
        pointName: POINT_NAMES[pid],
        reason
      })
    }
  }

  const exempted: PlanExempt[] = mastered.map((pid) => ({
    pointName: POINT_NAMES[pid],
    reason: nodes[pid].evidence || '已独立做对'
  }))

  const total = fitted.reduce((s, t) => s + t.minutes, 0)
  return { fitted, deferred, exempted, total, budget }
}