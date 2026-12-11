// 仅服务 MockPage 的纯逻辑模块（无 UI、无全局状态，可单独转译执行验证）。
// 目的：把“恢复时重新拉卷不得覆盖更新的本地操作”变成可测试的时序规则。
//
// 规则：
// 1. 任何写请求（作答/开始/交卷/补题/打开/创建）开始时记账，使此前发出的 GET 结果全部失效；
//    写请求在途期间不允许发起新的校验 GET，避免服务端处理顺序与响应到达顺序不一致造成旧快照回填。
// 2. 同时只接受最新一次 GET 的响应，较早的 GET 即使后到也不回填。
// 3. 身份切换时由页面整体替换本对象，旧实例上未完成的写请求不会影响新身份的计数。

export interface MockFetchStamp {
  vet: number;
  mut: number;
}

export class MockExamGuard {
  private fetchSeq: number = 0;
  private mutSeq: number = 0;
  private pending: number = 0;

  // 写请求开始时调用；递增代数使所有在途 GET 失效。
  beginMutation(): void {
    this.mutSeq = this.mutSeq + 1;
    this.pending = this.pending + 1;
  }

  // 写请求结束（无论成功/失败）时调用。
  endMutation(): void {
    if (this.pending > 0) {
      this.pending = this.pending - 1;
    }
  }

  // 校验 GET 开始前调用；有写请求在途时返回 undefined，调用方不得发出也不得应用该结果。
  beginFetch(): MockFetchStamp | undefined {
    if (this.pending > 0) {
      return undefined;
    }
    this.fetchSeq = this.fetchSeq + 1;
    const stamp: MockFetchStamp = { vet: this.fetchSeq, mut: this.mutSeq };
    return stamp;
  }

  // 收到 GET 响应后调用；只有“没有更新写请求、且是最新一次 GET”时才允许回填页面状态。
  acceptFetch(stamp: MockFetchStamp): boolean {
    return this.pending === 0 && stamp.vet === this.fetchSeq && stamp.mut === this.mutSeq;
  }
}

// 只有服务端确认仍是 draft、本地显示时间未到、且没有请求在途时才允许继续作答。
// 本地时钟只做展示；remaining 由服务端 remaining_seconds 校准，到期即停止作答入口。
export function mockCanAnswer(status: string, remaining: number, busy: boolean): boolean {
  return status === 'draft' && remaining > 0 && !busy;
}

// 模拟静默只对答题中的卷成立；准备中、已交卷、身份切换后都必须解除。
export function mockQuietFor(status: string): boolean {
  return status === 'draft';
}

// 到期自动交卷只在“服务端仍为 draft、本地显示已到 0、无请求在途、且本轮尚未自动尝试过”时触发一次。
// 失败后的重试由用户“重试交卷”或每 30 秒的服务端校准恢复，不自动无限重试。
export function mockShouldAutoSubmit(status: string, remaining: number, busy: boolean, attempted: boolean): boolean {
  return status === 'draft' && remaining <= 0 && !busy && !attempted;
}

// 列表加载的序号判定：旧请求的成功或失败都不得覆盖后发请求的状态。
export function mockSeqCurrent(seqAtIssue: number, currentSeq: number): boolean {
  return seqAtIssue === currentSeq;
}

// 视图判定：离开当前卷（返回列表/换卷/身份切换）后，旧卷的迟到响应不得回填列表或试卷。
export function mockViewMatches(viewGenAtIssue: number, currentViewGen: number, paperIdAtIssue: string, currentPaperId: string): boolean {
  return viewGenAtIssue === currentViewGen && paperIdAtIssue === currentPaperId;
}
