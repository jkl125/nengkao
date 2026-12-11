import { common } from '@kit.AbilityKit';
import { preferences } from '@kit.ArkData';
import { StudyApi, ApiError } from './StudyApi';
import { SecureSessionStore, AssetKitBackend, normalizeHttpOrigin, isValidSessionCookie } from './SecureSessionStore';

// 全局应用状态（进程内）。Preferences 只持久化非敏感的服务地址与“已退出/切服”标记；
// 登录会话 Cookie 只保存到系统关键资产存储（Asset Store Kit），不保存密码，不使用明文或硬编码密钥。
// authGen：认证代次。所有异步请求在返回时比对代次，旧代次（隐藏页/旧身份）的迟到响应必须丢弃。
// sessionEpoch：会话归属代次。退出/切服/账号切换时推进，使在途恢复、连接与安全保存结果不能复活旧登录。

export interface DeepLink { materialId: string; nodeId: string; courseId: string; examId: string; tab: string; }

export interface ConnectResult {
  mode: string; // restored | guest | offline | superseded
  message: string;
}

class AppStoreClass {
  api: StudyApi | undefined = undefined;
  server: string = '';
  identity: string = '访客';
  loggedIn: boolean = false;
  sessionStarted: boolean = false;
  authGen: number = 0;
  companionGen: number = 0;
  simQuiet: boolean = false;
  pendingDeepLink: DeepLink | undefined = undefined;
  sessionEpoch: number = 0;
  restoreState: string = 'idle';
  restoreMessage: string = '';
  private prefLoaded: boolean = false;
  private logoutMark: boolean = false;
  private ctx: common.UIAbilityContext | undefined = undefined;
  private restoreTask: Promise<void> | undefined = undefined;
  private restoreKey: string = '';
  private restoreToken: number = 0;
  private secure: SecureSessionStore = new SecureSessionStore(new AssetKitBackend());

  async loadServer(ctx: common.UIAbilityContext): Promise<string> {
    this.ctx = ctx;
    if (this.prefLoaded) { return this.server; }
    try {
      const p = await preferences.getPreferences(ctx, 'nengkao-native');
      this.server = (p.getSync('server', '') as string) || '';
      this.logoutMark = p.getSync('sessionRevoked', false) as boolean;
      this.prefLoaded = true;
    } catch (e) {
      this.server = '';
    }
    if (this.restoreState === 'idle') {
      this.setRestore('idle', '');
    }
    return this.server;
  }

  async saveServer(ctx: common.UIAbilityContext, server: string): Promise<void> {
    this.server = server;
    try {
      const p = await preferences.getPreferences(ctx, 'nengkao-native');
      p.putSync('server', server);
      await p.flush();
    } catch (e) {
      // 偏好落盘失败不阻断主流程；服务地址仍保留在内存
    }
  }

  private async saveLogoutMark(ctx: common.UIAbilityContext, revoked: boolean, expectedEpoch: number): Promise<boolean> {
    if (expectedEpoch !== this.sessionEpoch) {
      return false;
    }
    try {
      const p = await preferences.getPreferences(ctx, 'nengkao-native');
      if (expectedEpoch !== this.sessionEpoch) {
        return false;
      }
      p.putSync('sessionRevoked', revoked);
      this.logoutMark = revoked;
      await p.flush();
      return true;
    } catch (e) {
      // 落盘失败时保留内存状态；重启后最坏多一次恢复尝试与清理，不会回退明文。
      return false;
    }
  }

  private setRestore(state: string, message: string): void {
    this.restoreState = state;
    this.restoreMessage = message;
    AppStorage.setOrCreate('sessionRestore', state);
    AppStorage.setOrCreate('sessionRestoreMsg', message);
  }

  // 只有显式 connect/beginServer 成功后才有实例；不能用 server 偏好自动复活未连接态。
  ensureApi(): StudyApi | undefined {
    return this.api;
  }

  // 推进认证代次并广播：页面据此清个人缓存、按新身份重载；旧代次迟到响应被丢弃。
  bumpAuth(): void {
    this.authGen = this.authGen + 1;
    AppStorage.setOrCreate('authGen', this.authGen);
  }

  bumpCompanion(): void {
    this.companionGen = this.companionGen + 1;
    AppStorage.setOrCreate('companionVersion', this.companionGen);
  }

  setSimQuiet(quiet: boolean): void {
    this.simQuiet = quiet;
    AppStorage.setOrCreate('simQuiet', quiet);
  }

  private resetIdentity(): void {
    this.identity = '访客';
    this.loggedIn = false;
    this.sessionStarted = false;
  }

  // 页面在请求返回后用它确认“请求发出的会话仍是当前会话”，防止旧响应把新身份/新地址标成旧账号。
  sessionStill(api: StudyApi | undefined, epoch: number): boolean {
    return api !== undefined && this.api === api && this.sessionEpoch === epoch;
  }

  private isAuthFailure(e: Error): boolean {
    const ae = e as ApiError;
    return ae.kind === 'auth';
  }

  // 登录会话的安全保存：只在仍是当前会话（代次一致）且已登录时写入；失败绝不回退明文。
  private async persistSession(epoch: number, origin: string, cookie: string): Promise<boolean> {
    if (epoch !== this.sessionEpoch || !this.loggedIn || origin.length === 0 || !isValidSessionCookie(cookie)) {
      return false;
    }
    const result = await this.secure.save(origin, cookie, this.secure.currentEpoch());
    if (!result.persisted) {
      if (result.detail !== 'stale' && epoch === this.sessionEpoch) {
        this.setRestore('unavailable', '系统安全存储暂不可用：本次登录仅本次会话有效，重启后需重新登录。');
      }
      return false;
    }
    if (epoch === this.sessionEpoch) {
      const ctx = this.ctx;
      if (ctx !== undefined) {
        await this.saveLogoutMark(ctx, false, epoch);
      }
    }
    return true;
  }

  private bindCookieObserver(api: StudyApi, epoch: number, origin: string): void {
    api.setCookieObserver((cookie: string): void => {
      if (epoch !== this.sessionEpoch) { return; }
      if (this.api !== api || !this.loggedIn) { return; }
      this.persistSession(epoch, origin, cookie);
    });
  }

  // 退出/切服：先记“已退出”标记，再清安全凭据；标记先落盘可保证即使清理失败，重启也不会自动登录旧账号。
  // 退出/切服：先记“已退出”标记，再清安全凭据；每一步 await 后核对会话代次，
  // 已被新操作取代时立即停手，避免旧清理删除新登录凭据。
  private async markRevokedAndClear(expectedEpoch: number): Promise<boolean> {
    if (expectedEpoch !== this.sessionEpoch) {
      return false;
    }
    this.logoutMark = true;
    const ctx = this.ctx;
    if (ctx !== undefined) {
      await this.saveLogoutMark(ctx, true, expectedEpoch);
    }
    if (expectedEpoch !== this.sessionEpoch) {
      return false;
    }
    const result = await this.secure.clear();
    if (expectedEpoch !== this.sessionEpoch) {
      return false;
    }
    if (result.cleared && ctx !== undefined) {
      // 确认删除后再撤掉标记；若删除失败则保留标记，下次启动仍不会自动恢复。
      await this.saveLogoutMark(ctx, false, expectedEpoch);
    }
    return result.cleared;
  }

  private forgetStoredSession(): void {
    this.markRevokedAndClear(this.sessionEpoch);
  }

  // 启动恢复：同服务地址下读取安全凭据，先向 auth/status 与需要凭据的接口核验，再公布登录身份。
  // 同一会话只跑一次并行恢复；身份/地址变化后旧结果按代次丢弃。
  restoreSession(ctx: common.UIAbilityContext): Promise<void> {
    this.ctx = ctx;
    const key = this.sessionEpoch.toString() + '|' + this.server;
    if (this.restoreTask !== undefined && this.restoreKey === key) {
      return this.restoreTask;
    }
    this.restoreKey = key;
    const token = this.restoreToken + 1;
    this.restoreToken = token;
    // 同步捕获会话代次：此后任何 connect/logout/切服都会使本次恢复结果失效。
    const epoch = this.sessionEpoch;
    const task = this.runRestore(ctx, epoch);
    this.restoreTask = task;
    const done = (): void => {
      if (this.restoreToken === token) {
        this.restoreTask = undefined;
      }
    };
    task.then(done, done);
    return task;
  }

  private async runRestore(ctx: common.UIAbilityContext, epoch: number): Promise<void> {
    if (!this.prefLoaded) {
      await this.loadServer(ctx);
    }
    const server = this.server;
    try {
      await this.doRestore(ctx, epoch, server);
    } catch (e) {
      if (epoch === this.sessionEpoch) {
        this.setRestore('offline', '恢复登录失败：' + (e as Error).message + '。可重试。');
      }
    }
  }

  private async doRestore(ctx: common.UIAbilityContext, epoch: number, server: string): Promise<void> {
    if (server.length === 0) {
      if (epoch === this.sessionEpoch) { this.setRestore('idle', ''); }
      return;
    }
    const origin = normalizeHttpOrigin(server);
    if (origin.length === 0) {
      if (epoch === this.sessionEpoch) { this.setRestore('offline', '已保存的服务地址无效，请重新连接。'); }
      return;
    }
    if (this.logoutMark) {
      const cleared = await this.secure.clear();
      if (epoch !== this.sessionEpoch) { return; }
      if (cleared.cleared && ctx !== undefined) {
        await this.saveLogoutMark(ctx, false, epoch);
        if (epoch !== this.sessionEpoch) { return; }
      }
      this.setRestore('anonymous', cleared.cleared
        ? '本机已退出登录，不会自动恢复。'
        : '本机已退出登录；系统安全存储暂不可用，未能确认清除旧凭据，但不会自动恢复。');
      return;
    }
    this.setRestore('restoring', '正在核验已保存的登录状态…');
    const loaded = await this.secure.load();
    if (epoch !== this.sessionEpoch || this.server !== server) { return; }
    if (loaded.state === 'unavailable') {
      this.setRestore('unavailable', '系统安全存储暂不可用；未恢复登录，也不会退回明文保存。');
      return;
    }
    if (loaded.state === 'corrupt') {
      this.setRestore('expired', '本机保存的登录凭据不可用，请重新登录。');
      return;
    }
    if (loaded.state !== 'ok' || loaded.session === undefined) {
      this.setRestore('idle', '');
      return;
    }
    const session = loaded.session;
    if (session.origin !== origin) {
      // Cookie 严格绑定规范化 origin：不属于当前地址的凭据既不能使用，也不留在本机。
      await this.secure.clear();
      if (epoch !== this.sessionEpoch) { return; }
      this.setRestore('idle', '已保存的登录凭据不属于当前服务地址；请重新登录。');
      return;
    }
    const api = new StudyApi(server);
    if (!api.restoreSessionCookie(session.cookie)) {
      await this.secure.clear();
      if (epoch !== this.sessionEpoch) { return; }
      this.setRestore('expired', '本机保存的登录凭据格式无效，请重新登录。');
      return;
    }
    try {
      const a = await api.authStatus();
      if (epoch !== this.sessionEpoch || this.server !== server) { return; }
      if (!a.authenticated) {
        await this.secure.clear();
        if (epoch !== this.sessionEpoch) { return; }
        this.setRestore('expired', '登录已过期或被撤销，请重新登录。');
        return;
      }
      // auth/status 之外再用需要凭据的接口确认服务真正可达，避免把缓存式的本地状态当成登录成功。
      await api.exams();
      if (epoch !== this.sessionEpoch || this.server !== server) { return; }
      this.api = api;
      this.identity = a.username ? a.username : '访客';
      this.loggedIn = true;
      this.sessionStarted = false;
      this.bindCookieObserver(api, epoch, origin);
      this.bumpAuth();
      await this.persistSession(epoch, origin, api.sessionCookie());
      if (epoch !== this.sessionEpoch) { return; }
      if (this.restoreState !== 'unavailable') {
        this.setRestore('restored', '已恢复登录：' + this.identity);
      }
    } catch (e) {
      if (epoch !== this.sessionEpoch || this.server !== server) { return; }
      if (this.isAuthFailure(e as Error)) {
        await this.secure.clear();
        if (epoch !== this.sessionEpoch) { return; }
        this.setRestore('expired', '登录已过期或被撤销，请重新登录。');
        return;
      }
      // 暂时断网：保留安全凭据，只提示连接未恢复，不假称登录成功。
      this.setRestore('offline', '连接未恢复：已保留安全保存的登录凭据，联网后可重试。');
    }
  }

  // 连接/切换服务地址。同源且已有登录态时先核对 auth/status 的 authenticated 字段再用受保护接口确认；
  // 任一步被新操作取代（会话代次变化）立即停手，旧失败不清除新凭据、不改新身份。
  async connect(ctx: common.UIAbilityContext, address: string): Promise<ConnectResult> {
    this.ctx = ctx;
    const origin = normalizeHttpOrigin(address);
    if (origin.length === 0) {
      throw new Error('请填写以 http:// 或 https:// 开头的能考地址；本地调试用 http://局域网IP:18080。');
    }
    this.sessionEpoch = this.sessionEpoch + 1;
    const epoch = this.sessionEpoch;
    const prevOrigin = this.server.length > 0 ? normalizeHttpOrigin(this.server) : '';
    if (prevOrigin.length > 0 && prevOrigin !== origin) {
      // 切服：旧地址的登录凭据立即失效，不允许在新地址或旧地址复活。
      await this.markRevokedAndClear(epoch);
      if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
      this.api = undefined;
      this.resetIdentity();
      this.bumpAuth();
    }
    let expiredNotice = false;
    if (this.api !== undefined && this.loggedIn && prevOrigin === origin) {
      const currentApi = this.api;
      // 代次推进后按新代次重绑观察者，否则后续换发的 Cookie 会被旧代次拒绝保存。
      this.bindCookieObserver(currentApi, epoch, origin);
      try {
        const a = await currentApi.authStatus();
        if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
        if (!a.authenticated) {
          // 200/authenticated=false 同样是过期确证，按退出处理并落到访客连接。
          await this.markRevokedAndClear(epoch);
          if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
          if (this.api === currentApi) {
            this.api = undefined;
            this.resetIdentity();
            this.bumpAuth();
          }
          expiredNotice = true;
        } else {
          await currentApi.exams();
          if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
          await this.saveServer(ctx, address);
          if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
          this.setRestore('restored', '已恢复登录：' + this.identity);
          return { mode: 'restored', message: '' };
        }
      } catch (e) {
        if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
        if (this.isAuthFailure(e as Error)) {
          await this.markRevokedAndClear(epoch);
          if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
          if (this.api === currentApi) {
            this.api = undefined;
            this.resetIdentity();
            this.bumpAuth();
          }
          expiredNotice = true;
        } else {
          this.setRestore('offline', '连接未恢复：已保留安全登录凭据，可重试。');
          return { mode: 'offline', message: '连接未恢复：已保留安全登录凭据，可重试。' };
        }
      }
    }
    if (this.logoutMark) {
      const cleared = await this.secure.clear();
      if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
      if (cleared.cleared && ctx !== undefined) {
        await this.saveLogoutMark(ctx, false, epoch);
        if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
      }
    }
    if (!this.logoutMark) {
      const loaded = await this.secure.load();
      if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
      if (loaded.state === 'unavailable') {
        this.setRestore('unavailable', '系统安全存储暂不可用：登录仅本次会话有效，不会退回明文保存。');
      } else if (loaded.state === 'ok' && loaded.session !== undefined && loaded.session.origin === origin) {
        const candidate = new StudyApi(address);
        if (candidate.restoreSessionCookie(loaded.session.cookie)) {
          try {
            const a = await candidate.authStatus();
            if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
            if (!a.authenticated) {
              await this.secure.clear();
              if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
              expiredNotice = true;
            } else {
              await candidate.exams();
              if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
              this.api = candidate;
              this.server = address;
              this.identity = a.username ? a.username : '访客';
              this.loggedIn = true;
              this.sessionStarted = false;
              this.bindCookieObserver(candidate, epoch, origin);
              await this.saveServer(ctx, address);
              if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
              this.bumpAuth();
              await this.persistSession(epoch, origin, candidate.sessionCookie());
              if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
              if (this.restoreState !== 'unavailable') {
                this.setRestore('restored', '已恢复登录：' + this.identity);
              }
              return { mode: 'restored', message: '' };
            }
          } catch (e) {
            if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
            if (this.isAuthFailure(e as Error)) {
              await this.secure.clear();
              if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
              expiredNotice = true;
            } else {
              this.setRestore('offline', '连接未恢复：已保留安全登录凭据，可重试连接。');
              return { mode: 'offline', message: '连接未恢复：已保留安全登录凭据，可重试连接。' };
            }
          }
        }
      } else if (loaded.state === 'ok' && loaded.session !== undefined) {
        // 保存的凭据属于其它 origin：严格绑定要求不跨地址复用，直接清除。
        await this.secure.clear();
        if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
      }
    }
    // 访客连接（不保存访客 Cookie，重启后不会凭它公布任何账号身份）。
    const api = new StudyApi(address);
    try {
      await api.guest();
      await api.exams();
      if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
      this.api = api;
      await this.saveServer(ctx, address);
      if (epoch !== this.sessionEpoch) { return { mode: 'superseded', message: '' }; }
      this.finishConnect();
      this.setRestore('guest', expiredNotice ? '已连接；原登录已过期，请重新登录。' : '已连接，当前为访客。');
      return { mode: 'guest', message: expiredNotice ? '原登录已过期，请重新登录。' : '' };
    } catch (e) {
      if (epoch === this.sessionEpoch) {
        this.api = undefined;
        this.failConnect();
        this.setRestore('offline', '连接失败：' + (e as Error).message);
      }
      throw e as Error;
    }
  }

  // 切换/新建服务地址：丢弃旧实例（含旧凭据）、清身份、推进代次（触发页面清缓存）。
  setServer(server: string): void {
    this.server = server;
    this.api = undefined;
    this.resetIdentity();
    this.sessionEpoch = this.sessionEpoch + 1;
    this.forgetStoredSession();
    this.bumpAuth();
    this.setRestore('anonymous', '服务地址已切换，旧登录凭据不会在新地址恢复。');
  }

  // 连接流程：先建立实例（不立即清缓存），成功后 finishConnect 统一清缓存并广播。
  beginServer(server: string): StudyApi {
    this.server = server;
    this.api = new StudyApi(server);
    return this.api;
  }

  finishConnect(): void {
    this.resetIdentity();
    this.bumpAuth();
  }

  // 连接失败：丢弃实例（含可能残留凭据）、清身份、广播清缓存。
  failConnect(): void {
    this.api = undefined;
    this.resetIdentity();
    this.bumpAuth();
  }

  clearLearningState(): void {
    this.sessionStarted = false;
  }

  // 登录成功或账号切换：推进代次，清个人缓存，并把当前服务端换发的 Cookie 安全保存（失败不回退明文）。
  async markLoggedIn(identity: string): Promise<void> {
    this.sessionEpoch = this.sessionEpoch + 1;
    const epoch = this.sessionEpoch;
    this.identity = identity;
    this.loggedIn = true;
    this.sessionStarted = false;
    this.bumpAuth();
    const origin = this.server.length > 0 ? normalizeHttpOrigin(this.server) : '';
    const api = this.api;
    if (api !== undefined && origin.length > 0) {
      this.bindCookieObserver(api, epoch, origin);
      await this.persistSession(epoch, origin, api.sessionCookie());
      if (epoch !== this.sessionEpoch) { return; }
      if (this.restoreState !== 'unavailable') {
        this.setRestore('restored', '已登录：' + identity);
      }
    } else {
      this.setRestore('restored', '已登录：' + identity);
    }
  }

  // 退出：进入时同步捕获旧 API 与会话代次并立即解除旧身份/实例、广播清理；此后的安全存储清理
  // 与网络撤销都不允许再修改可能已经建立的新会话。
  async logout(): Promise<void> {
    const oldApi = this.api;
    const epoch = this.sessionEpoch + 1;
    this.sessionEpoch = epoch;
    this.logoutMark = true;
    this.api = undefined;
    this.resetIdentity();
    this.bumpAuth();
    this.setRestore('anonymous', '正在退出登录，本机安全凭据正在清除…');
    const ctx = this.ctx;
    if (ctx !== undefined) {
      await this.saveLogoutMark(ctx, true, epoch);
    }
    let cleared = false;
    if (epoch === this.sessionEpoch) {
      const result = await this.secure.clear();
      cleared = result.cleared;
    }
    if (epoch === this.sessionEpoch && cleared && ctx !== undefined) {
      await this.saveLogoutMark(ctx, false, epoch);
    }
    let revokeFailed = false;
    if (oldApi !== undefined) {
      try {
        await oldApi.logout();
      } catch (e) {
        revokeFailed = true;
      }
    }
    const localPart = cleared
      ? '本机已清除安全保存的登录凭据'
      : '本机未能确认删除安全保存的登录凭据（系统安全存储暂不可用或退出期间已建立新会话），但已标记为不自动恢复';
    if (epoch !== this.sessionEpoch) {
      // 退出期间已建立新会话：只报告旧账号撤销结果，不触碰新会话。
      if (revokeFailed) {
        throw new Error('旧账号的服务端撤销登录未得到确认（网络不可用或服务异常）。本机已不再使用旧凭据，当前新会话不受影响。');
      }
      return;
    }
    if (revokeFailed) {
      this.setRestore('anonymous', '已退出登录；' + localPart + '。');
      throw new Error('服务端撤销登录未得到确认（网络不可用或服务异常）。' + localPart + '、请求实例与个人缓存，不会再以旧账号发起请求；但服务端旧会话尚未确认撤销，可能仍然有效直至其自身到期。请联网后重新连接。');
    }
    this.setRestore('anonymous', cleared
      ? '已退出登录，本机安全凭据已清除。'
      : '已退出登录；本机未能确认清除安全保存的登录凭据，但已标记为不自动恢复。');
  }
}

export const AppStore: AppStoreClass = new AppStoreClass();

// 导航参数：用稳定 materialId/nodeId 作为深链键，并携带来源以便返回栈恢复。
export interface StudyParam {
  materialId: string;
  nodeId: string;
  nodeTitle?: string;
  pageNo?: number;
  tab?: string;
  courseId?: string;
  examId?: string;
  source?: string;
  personal?: boolean;
}

export interface MapParam {
  source: string; // personal | courses | exam
  courseId?: string;
  examId?: string;
  materialId?: string;
}

export interface EmptyParam { from?: string; }
export interface ExamEditParam { examId?: string; from?: string; }
export interface MockParam { examId: string; }

export function makeEmpty(from: string): EmptyParam {
  const p: EmptyParam = { from: from };
  return p;
}

// 状态中文标签与颜色（与后端 status 枚举一致）
export function statusLabel(status: string | undefined): string {
  if (status === 'proficient') { return '较熟练'; }
  if (status === 'mastering') { return '正在掌握'; }
  if (status === 'needs_improvement') { return '待加强'; }
  if (status === 'unverified') { return '待独立验证'; }
  return '未测';
}

export function statusColor(status: string | undefined): string {
  if (status === 'proficient') { return '#157F63'; }
  if (status === 'mastering') { return '#2F7E9A'; }
  if (status === 'needs_improvement') { return '#AF5B4A'; }
  if (status === 'unverified') { return '#B07A2A'; }
  return '#748B7A';
}
