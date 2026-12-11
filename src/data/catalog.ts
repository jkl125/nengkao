import type { PointId } from '../types'

export const POINT_ORDER: PointId[] = ['read-coords', 'slope', 'intercept', 'two-point-form']

export interface PointMeta {
  name: string
  material: string
  example: string
}

export const POINT_META: Record<PointId, PointMeta> = {
  'read-coords': {
    name: '读坐标',
    material: '坐标平面上的点用有序数对 (x, y) 表示：x 是横坐标（向右为正），y 是纵坐标（向上为正）。',
    example: '点 A(1, 3)：横坐标为 1，纵坐标为 3；点 B(3, 7)：横坐标为 3，纵坐标为 7。'
  },
  slope: {
    name: '求斜率',
    material: '已知两点 A(x1, y1)、B(x2, y2)，斜率 k = (y2 - y1) / (x2 - x1)。分子、分母必须使用一致的取点顺序。',
    example: 'A(1,3)、B(3,7)：k = (7-3)/(3-1) = 4/2 = 2；同时反向 (3-7)/(1-3) = (-4)/(-2) = 2 也对。'
  },
  intercept: {
    name: '代入求截距',
    material: '已知斜率 k 和直线上一点 (x0, y0)，代入 y = kx + b 得 b = y0 - k·x0（先乘后减）。',
    example: 'k=2、过 (1,3)：b = 3 - 2×1 = 1。'
  },
  'two-point-form': {
    name: '由两点求解析式',
    material: '先由两点求斜率 k，再代入一点求截距 b，最后写出 y = kx + b。',
    example: '过 (1,3)、(3,7)：k=2、b=1，所以 y = 2x + 1。'
  }
}

export interface Edge {
  from: PointId
  to: PointId
}

export const EDGES: Edge[] = [
  { from: 'read-coords', to: 'slope' },
  { from: 'read-coords', to: 'intercept' },
  { from: 'slope', to: 'two-point-form' },
  { from: 'intercept', to: 'two-point-form' }
]

export const DIAGNOSTIC = {
  stem: '直线经过 (1, 3) 和 (3, 7)，求它的解析式 y = kx + b。',
  A: { x: 1, y: 3 },
  B: { x: 3, y: 7 },
  kCorrect: 2,
  bCorrect: 1,
  slopeOptions: [
    { expr: '(7-3)/(3-1)', note: '分子 A→B，分母 A→B' },
    { expr: '(3-7)/(3-1)', note: '分子 B→A，分母 A→B' },
    { expr: '(7-3)/(1-3)', note: '分子 A→B，分母 B→A' },
    { expr: '(3-7)/(1-3)', note: '分子 B→A，分母 B→A' }
  ]
}

export interface Exercise {
  pointId: PointId
  stem: string
  answer: number
  hint: string
}

export const EXERCISES: Record<PointId, Exercise> = {
  'read-coords': {
    pointId: 'read-coords',
    stem: '点 P(2, 5) 的纵坐标 y 是多少？',
    answer: 5,
    hint: '有序数对 (x, y) 中，后一个数是纵坐标。'
  },
  slope: {
    pointId: 'slope',
    stem: '直线经过 (2, 5) 和 (4, 9)，求斜率 k。',
    answer: 2,
    hint: 'k = (9-5)/(4-2)，注意分子分母同向相减。'
  },
  intercept: {
    pointId: 'intercept',
    stem: '已知斜率 k = 2，直线经过点 (1, 3)，求截距 b。',
    answer: 1,
    hint: 'b = y0 - k·x0 = 3 - 2×1。'
  },
  'two-point-form': {
    pointId: 'two-point-form',
    stem: '直线经过 (0, 1) 和 (2, 5)，求解析式 y=kx+b 中的截距 b。',
    answer: 1,
    hint: '先求 k=(5-1)/(2-0)=2，再代 (0,1) 得 b=1。'
  }
}