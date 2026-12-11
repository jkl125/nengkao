// 仅服务知识点页与助手页的页码、错误恢复与迟到响应守卫。
// 不改变 StudyApi 路径：权限与共享页码仍由服务端校验，本模块只防止客户端把失败显示成空白/假成功。

// 物理页码：缺省、NaN、0、负数都回到第 1 页，避免请求 /pages/0 或显示“第 0 页”。
export function normalizePageNo(pageNo: number | undefined): number {
  if (typeof pageNo !== 'number' || !Number.isFinite(pageNo)) {
    return 1;
  }
  const n = Math.floor(pageNo);
  return n > 0 ? n : 1;
}

// 引用页码：没有有效物理页码时返回 0，调用方不得打开原页，也不能伪造页码。
export function citationPageNo(pageNo: number | undefined): number {
  if (typeof pageNo !== 'number' || !Number.isFinite(pageNo)) {
    return 0;
  }
  const n = Math.floor(pageNo);
  return n > 0 ? n : 0;
}

// 同一页面身份：材料 + 节点。异步返回时必须比对，迟到响应不得覆盖新页面。
export function samePageIdentity(mid: string, nid: string, curMid: string, curNid: string): boolean {
  return mid === curMid && nid === curNid;
}

// 保留服务端原文，补充可执行的下一步；不把 401/403/404 或无原件变成空白。
export function recoveryText(message: string): string {
  const text = (message ? message : '').trim();
  if (!text) {
    return '请求失败，请重试。';
  }
  const isParam401 = text.indexOf('NetworkKit') >= 0 && text.indexOf('401') >= 0;
  if (text.indexOf('登录已过期') >= 0 || (text.indexOf('401') >= 0 && !isParam401)) {
    return text + '（可先重试一次；仍失败请回“我的”重新连接/登录。）';
  }
  if (text.indexOf('404') >= 0 && text.indexOf('原页') >= 0) {
    return text + '（原件或该页暂不可用，请材料所有者核对原件与物理页码。）';
  }
  if (text.indexOf('403') >= 0 || text.indexOf('不在共享范围') >= 0 || text.indexOf('原页不可用') >= 0) {
    return text + '（请确认该页已共享并有权访问，或换一页。）';
  }
  if (text.indexOf('404') >= 0 || text.indexOf('已被删除') >= 0 || text.indexOf('不再属于') >= 0) {
    return text + '（材料或知识点可能已删除，请返回目录重新选择。）';
  }
  return text;
}

// 引用行文案：页码缺失时明确说明，不显示“第 undefined 页”。
export function citationText(pageNo: number | undefined, quote: string): string {
  const page = citationPageNo(pageNo);
  const body = quote ? quote : '（无引用文本）';
  if (page > 0) {
    return '第 ' + page + ' 页：“' + body + '”';
  }
  return '页码缺失：“' + body + '”';
}