export type CompanionPlacement = 'global' | 'ocean' | 'hidden'

export interface CompanionPlacementOption {
  value: CompanionPlacement
  label: string
  summary: string
}

export const COMPANION_PLACEMENTS: CompanionPlacementOption[] = [
  {
    value: 'global',
    label: '各页面陪伴',
    summary: '在能考的所有页面跟随，可拖动；只在网页内出现，不覆盖其他软件。'
  },
  {
    value: 'ocean',
    label: '仅小考的海',
    summary: '其他学习页保持安静，只在“小考的海”里见到小考。'
  },
  {
    value: 'hidden',
    label: '隐藏',
    summary: '所有页面都收起小考；随时可以在这里恢复。'
  }
]

interface CompanionLike {
  prefs?: Record<string, unknown> | null
  hidden?: boolean | null
}

export function isCompanionPlacement(value: unknown): value is CompanionPlacement {
  return value === 'global' || value === 'ocean' || value === 'hidden'
}

/**
 * 老数据没有 placement 时：曾主动 hidden 的账号继续隐藏，其余默认各页面陪伴。
 * 它只决定界面范围，不会写入任何学习记录。
 */
export function resolvePlacement(companion: CompanionLike | null | undefined): CompanionPlacement {
  const saved = companion?.prefs?.placement
  if (isCompanionPlacement(saved)) return saved
  return companion?.hidden ? 'hidden' : 'global'
}

export function placementLabel(placement: CompanionPlacement): string {
  return COMPANION_PLACEMENTS.find((item) => item.value === placement)?.label || '各页面陪伴'
}

export function companionIsHidden(
  companion: CompanionLike | null | undefined,
  placement = resolvePlacement(companion)
): boolean {
  return placement === 'hidden' || Boolean(companion?.hidden)
}

const DEVICE_KEY = 'nengkao:device-id'
const SERVICE = 'web'

function localStore(): Storage | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

function makeDeviceId(): string {
  try {
    const existing = localStore()?.getItem(DEVICE_KEY)
    if (existing) return existing
    const next =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID()
        : `dev-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
    localStore()?.setItem(DEVICE_KEY, next)
    return next
  } catch {
    return 'device'
  }
}

/** 账号 + 服务 + 设备，避免切换账号后复用上一个人的位置。 */
export function companionPositionKey(account: string): string {
  return `nengkao:companion-pos:${SERVICE}:${encodeURIComponent(account || 'guest')}:${makeDeviceId()}`
}

export interface NormalizedPosition {
  x: number
  y: number
}

export function loadCompanionPosition(account: string): NormalizedPosition | null {
  try {
    const raw = localStore()?.getItem(companionPositionKey(account))
    if (!raw) return null
    const value = JSON.parse(raw) as NormalizedPosition
    if (!Number.isFinite(value?.x) || !Number.isFinite(value?.y)) return null
    return {
      x: Math.max(0, Math.min(1, value.x)),
      y: Math.max(0, Math.min(1, value.y))
    }
  } catch {
    return null
  }
}

export function saveCompanionPosition(account: string, position: NormalizedPosition): void {
  try {
    localStore()?.setItem(
      companionPositionKey(account),
      JSON.stringify({
        x: Math.max(0, Math.min(1, position.x)),
        y: Math.max(0, Math.min(1, position.y))
      })
    )
  } catch {
    /* 本地存储不可用时，鱼仍可拖动，只是不记住位置 */
  }
}

export interface ClampBox {
  width: number
  height: number
  top?: number
  bottom?: number
  margin?: number
}

/** 让鲸鱼和面板始终留在可视区，并给底部导航留出空间。 */
export function clampCompanionPoint(
  x: number,
  y: number,
  viewportWidth: number,
  viewportHeight: number,
  box: ClampBox
): NormalizedPosition {
  const margin = box.margin ?? 8
  const top = box.top ?? 70
  const bottom = box.bottom ?? 12
  const maxX = Math.max(margin, viewportWidth - box.width - margin)
  const maxY = Math.max(top, viewportHeight - box.height - bottom)
  return {
    x: Math.max(margin, Math.min(maxX, x)),
    y: Math.max(top, Math.min(maxY, y))
  }
}
