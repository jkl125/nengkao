// 仅服务原文页的请求生命周期守卫。
// 页码/材料/账号/可见性变化都会使旧请求失效；PixelMap 是否可应用也由同一守卫判定。

export interface SourceRequestToken {
  seq: number;
  materialId: string;
  pageNo: number;
  authGen: number;
}

export class SourceRequestGuard {
  private seq: number = 0;
  private current: SourceRequestToken | undefined = undefined;

  // 开始一次真实请求，返回本次请求令牌；新请求自动使旧令牌失效。
  begin(materialId: string, pageNo: number, authGen: number): SourceRequestToken {
    this.seq = this.seq + 1;
    const token: SourceRequestToken = {
      seq: this.seq,
      materialId: materialId,
      pageNo: pageNo,
      authGen: authGen
    };
    this.current = token;
    return token;
  }

  // 页码/材料/账号/可见性变化时调用：旧请求的 success/catch/finally 都不能再写状态。
  invalidate(): void {
    this.seq = this.seq + 1;
    this.current = undefined;
  }

  isCurrent(token: SourceRequestToken, materialId: string, pageNo: number, authGen: number, disposed: boolean): boolean {
    if (disposed || !this.current) {
      return false;
    }
    if (token.seq !== this.current.seq) {
      return false;
    }
    if (token.materialId !== materialId || token.pageNo !== pageNo || token.authGen !== authGen) {
      return false;
    }
    return true;
  }
}

// SourceTab 的成功、失败与收尾共用此判定，避免 catch/finally 污染新身份/新页。
export function sourceResultCurrent(
  guard: SourceRequestGuard,
  token: SourceRequestToken,
  materialId: string,
  pageNo: number,
  authGen: number,
  disposed: boolean
): boolean {
  return guard.isCurrent(token, materialId, pageNo, authGen, disposed);
}