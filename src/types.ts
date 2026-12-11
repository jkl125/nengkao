export type NodeStatus = 'untested' | 'needs_hint' | 'mastered'

export type PointId = 'read-coords' | 'slope' | 'intercept' | 'two-point-form'

export type StepKey = 'slope' | 'intercept' | 'intercept_isolated' | 'exercise'

export interface NodeState {
  status: NodeStatus
  evidence: string
  errorPattern?: string
}

export type SlopeVerdict = 'correct' | 'inconsistent_order' | 'other_error' | 'unparsable'

export interface SlopeJudgement {
  expr: string
  numericValue: number | null
  numericCorrect: boolean
  orderConsistent: boolean
  coordinatesRead: boolean
  verdict: SlopeVerdict
  message: string
}

export interface AttemptLog {
  id: number
  step: StepKey
  pointId: PointId
  expr: string
  usedHint: boolean
  correct: boolean
  summary: string
  at: number
}

export interface AppState {
  nodes: Record<PointId, NodeState>
  logs: AttemptLog[]
  budget: 15 | 10
}