const LABELS: Record<string, string> = {
  untested: '未测',
  unverified: '待独立验证',
  needs_improvement: '待加强',
  needs_hint: '待加强',
  incorrect: '待加强',
  mastering: '正在掌握',
  proficient: '较熟练',
  mastered: '已掌握'
}

const RULES: Record<string, string> = {
  untested: '无作答→未测',
  unverified: '仅有提示/重做或历史未区分正确→待独立验证；不计入独立掌握',
  needs_improvement: '最近一次答错，或错误后只答对旧题/辅助作答→待加强；需在新不同题目上独立答对才恢复',
  needs_hint: '需要提示或答错→待加强',
  incorrect: '答错→待加强',
  mastering: '不同题目独立答对1–2道→正在掌握（提示/重做不计入）',
  proficient: '不同题目独立答对≥3道→较熟练（提示/重做不计入）',
  mastered: '已独立做对→已掌握'
}

export function statusLabel(status?: string | null): string {
  if (!status) return '未测'
  return LABELS[status] || status
}

export function statusClass(status?: string | null): string {
  return `status-${status || 'untested'}`
}

export function statusRule(status?: string | null): string {
  if (!status) return RULES.untested
  return RULES[status] || ''
}