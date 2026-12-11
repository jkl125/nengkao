import { DIAGNOSTIC } from '../data/catalog'
import type { SlopeJudgement } from '../types'

const PAIR_RE =
  /\(\s*(-?\d+(?:\.\d+)?)\s*[-−]\s*(-?\d+(?:\.\d+)?)\s*\)\s*\/\s*\(\s*(-?\d+(?:\.\d+)?)\s*[-−]\s*(-?\d+(?:\.\d+)?)\s*\)/

export function judgeSlope(input: string): SlopeJudgement {
  const A = DIAGNOSTIC.A
  const B = DIAGNOSTIC.B
  const expr = (input.split('=')[0] ?? '').trim()
  const m = expr.match(PAIR_RE)

  if (!m) {
    return {
      expr,
      numericValue: null,
      numericCorrect: false,
      orderConsistent: false,
      coordinatesRead: false,
      verdict: 'unparsable',
      message: '没能识别算式。请按 (y2-y1)/(x2-x1) 的格式填写，例如 (7-3)/(3-1)。'
    }
  }

  const numA = Number(m[1])
  const numB = Number(m[2])
  const denA = Number(m[3])
  const denB = Number(m[4])

  const numIsY = (numA === A.y && numB === B.y) || (numA === B.y && numB === A.y)
  const denIsX = (denA === A.x && denB === B.x) || (denA === B.x && denB === A.x)
  const coordinatesRead = numIsY && denIsX
  const denDiff = denA - denB
  const numericValue = denDiff === 0 ? null : (numA - numB) / denDiff
  const numericCorrect =
    numericValue !== null && Math.abs(numericValue - DIAGNOSTIC.kCorrect) < 1e-9

  if (!coordinatesRead) {
    return {
      expr,
      numericValue,
      numericCorrect,
      orderConsistent: false,
      coordinatesRead,
      verdict: 'other_error',
      message: '算式应当是「纵坐标之差 ÷ 横坐标之差」。检查是否把横、纵坐标的位置放反了。'
    }
  }

  const numReverse = numA === B.y
  const denReverse = denA === B.x
  const orderConsistent = numReverse === denReverse

  if (numericCorrect && orderConsistent) {
    return {
      expr,
      numericValue,
      numericCorrect,
      orderConsistent,
      coordinatesRead,
      verdict: 'correct',
      message: '取点顺序一致、结果正确。分子分母同向相减（同时正向或同时反向都算对）。'
    }
  }

  if (!orderConsistent) {
    return {
      expr,
      numericValue,
      numericCorrect,
      orderConsistent,
      coordinatesRead,
      verdict: 'inconsistent_order',
      message:
        '分子和分母使用了不一致的取点顺序：一个是 A→B、另一个是 B→A。请让分子分母同向相减。'
    }
  }

  return {
    expr,
    numericValue,
    numericCorrect,
    orderConsistent,
    coordinatesRead,
    verdict: 'other_error',
    message: '取点顺序一致，但数值结果不正确，请检查计算。'
  }
}