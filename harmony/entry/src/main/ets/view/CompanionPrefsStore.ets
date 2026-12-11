import { common } from '@kit.AbilityKit';
import { preferences } from '@kit.ArkData';

// 伙伴位置按“账号+服务+本设备”本地保存。新格式存归一化比例，旧 x/y 仍按绝对 vp 兼容。
export interface CompanionPosition {
  nx?: number;
  ny?: number;
  x?: number;
  y?: number;
}

export class CompanionPrefsStore {
  private static key(identity: string, base: string): string {
    return 'position|' + base + '|' + identity;
  }

  static async loadPosition(ctx: common.UIAbilityContext, identity: string, base: string): Promise<CompanionPosition | undefined> {
    try {
      const store = await preferences.getPreferences(ctx, 'nengkao-companion');
      const raw = store.getSync(CompanionPrefsStore.key(identity, base), '') as string;
      if (!raw) { return undefined; }
      const value = JSON.parse(raw) as CompanionPosition;
      if (typeof value.nx === 'number' && typeof value.ny === 'number') {
        return { nx: value.nx, ny: value.ny };
      }
      if (typeof value.x === 'number' && typeof value.y === 'number') {
        return { x: value.x, y: value.y };
      }
      return undefined;
    } catch (e) {
      return undefined;
    }
  }

  static async savePosition(ctx: common.UIAbilityContext, identity: string, base: string, nx: number, ny: number): Promise<void> {
    try {
      const store = await preferences.getPreferences(ctx, 'nengkao-companion');
      store.putSync(CompanionPrefsStore.key(identity, base), JSON.stringify({ nx: nx, ny: ny }));
      await store.flush();
    } catch (e) {
      // 位置仅是显示偏好，落盘失败不阻断陪伴功能。
    }
  }
}