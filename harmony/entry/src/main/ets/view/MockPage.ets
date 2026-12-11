import { UiTheme } from './UiTheme';
import { AppStore, MockParam } from '../common/AppStore';
import { common } from '@kit.AbilityKit';
import { SimulationCreateIntent } from './SimulationCreateIntent';
import { StudyApi, Paper, ApiError } from '../common/StudyApi';
import { MockExamGuard, mockCanAnswer, mockQuietFor, mockSeqCurrent, mockShouldAutoSubmit, mockViewMatches } from './mockExamGuard';

// 模拟考场（NavDestination 根）。恢复显示时先向服务端拉取剩余时间与状态再启停计时；
// 本地每秒仅做显示递减，隐藏/销毁清理计时器；到期只尝试一次提交，离线不无限重试；模拟中召唤安静。
// 恢复原则：
// 1) 所有“拉取”响应必须通过 MockExamGuard；写请求（作答/开始/交卷/补题/打开/创建）在途或开始后，
//    旧的校准 GET 不得回填，避免未提交成功的选择被重新拉卷的旧快照覆盖；多个校验 GET 只接受最新一次。
// 2) 所有异步响应同时校验认证代次与 disposed，身份切换/销毁后的迟到响应直接丢弃，不回填。
// 3) 到期自动交卷只触发一次；失败显示明确“重试交卷”，交卷接口幂等，重试不会重复建卷或重复计分。
@Component
export struct MockPage {
  stack: NavPathStack = new NavPathStack();
  param: MockParam = { examId: '' };
  @State examId: string = '';
  @State examName: string = '';
  @State papers: Paper[] = [];
  @State paper: Paper | undefined = undefined;
  @State count: number = 3;
  @State duration: number = 10;
  @State itemIndex: number = 0;
  @State remaining: number = 0;
  @State msg: string = '';
  @State busy: boolean = false;
  @State resyncFailed: boolean = false;
  @State submitFailed: boolean = false;
  @StorageLink('appForeground') @Watch('onAppForeground') appForeground: boolean = true;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private clock: number = -1;
  private tick: number = 0;
  private submitAttempted: boolean = false;
  private disposed: boolean = false;
  private visible: boolean = true;
  private needResync: boolean = false;
  private shownOnce: boolean = false;
  private loadSeq: number = 0;
  private viewGen: number = 0;
  private guard: MockExamGuard = new MockExamGuard();
  private creationIntent: SimulationCreateIntent = new SimulationCreateIntent();

  aboutToAppear(): void {
    this.disposed = false;
    this.visible = true;
    this.examId = this.param.examId ? this.param.examId : '';
    this.load();
  }

  aboutToDisappear(): void {
    this.disposed = true;
    this.visible = false;
    this.stopClock();
    AppStore.setSimQuiet(false);
  }

  onAuthChange(): void {
    // 身份切换：旧代次的在途响应一律丢弃；旧计时、静默、选中卷与考试范围都不能带到新身份。
    this.stopClock();
    this.guard = new MockExamGuard();
    this.loadSeq = this.loadSeq + 1;
    this.papers = [];
    this.paper = undefined;
    this.examId = '';
    this.examName = '';
    this.itemIndex = 0;
    this.remaining = 0;
    this.submitAttempted = false;
    this.resyncFailed = false;
    this.submitFailed = false;
    this.needResync = false;
    this.viewGen = this.viewGen + 1;
    this.busy = false;
    this.msg = '';
    AppStore.setSimQuiet(false);
    this.load();
  }

  onAppForeground(): void {
    if (!this.appForeground) { this.stopClock(); return; }
    if (this.disposed || !this.visible || !this.appForeground) { return; }
    if (this.paper) { this.resync(); } else { this.load(); }
  }

  private correctAnswerLabel(): string {
    if (!this.paper || !this.paper.items[this.itemIndex]) { return '未提供'; }
    const index = this.paper.items[this.itemIndex].correct_index;
    return index !== undefined && index >= 0 && index < 4 ? String.fromCharCode(65 + index) : '未提供';
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  // 拉取考试与模拟卷列表。成功后清除旧提示。
  // examId 只在两次响应都通过代次/序号校验后落地，旧身份的迟到 exams 响应不能回填。
  private async load(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务。';
      return;
    }
    const gen = AppStore.authGen;
    const seq = this.loadSeq + 1;
    this.loadSeq = seq;
    try {
      const ex = await api.exams();
      if (gen !== AppStore.authGen || this.disposed || !mockSeqCurrent(seq, this.loadSeq)) {
        return;
      }
      let eid = this.examId;
      if (!eid) {
        eid = ex.current_exam_id ? ex.current_exam_id : (ex.exams.length > 0 ? ex.exams[0].id : '');
      }
      let ename = '';
      for (let i = 0; i < ex.exams.length; i++) {
        if (ex.exams[i].id === eid) {
          ename = ex.exams[i].name;
          break;
        }
      }
      const ps = await api.papers();
      if (gen !== AppStore.authGen || this.disposed || !mockSeqCurrent(seq, this.loadSeq)) {
        return;
      }
      this.examId = eid;
      this.examName = ename;
      this.papers = ps.simulations;
      this.msg = '';
    } catch (e) {
      // 旧加载的失败也不能覆盖后发加载的状态（成功/失败都按序号丢弃）。
      if (gen === AppStore.authGen && !this.disposed && mockSeqCurrent(seq, this.loadSeq)) {
        this.msg = (e as Error).message;
      }
    }
  }

  // 仅刷新列表（创建失败后确认是否已落库）；失败保留调用方提示，等待用户手动重试。
  private async refreshListOnly(gen: number): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    const seq = this.loadSeq + 1;
    this.loadSeq = seq;
    try {
      const ps = await api.papers();
      if (gen !== AppStore.authGen || this.disposed || !mockSeqCurrent(seq, this.loadSeq)) {
        return;
      }
      this.papers = ps.simulations;
    } catch (e) {
      // 保留创建失败的提示
    }
  }

  private stopClock(): void {
    if (this.clock >= 0) {
      clearInterval(this.clock);
      this.clock = -1;
    }
  }

  // 写请求结束：释放 busy；若期间页面请求过校准但被跳过，此刻可见且空闲就补一次。
  private endBusy(gen: number): void {
    if (gen !== AppStore.authGen || this.disposed) {
      return;
    }
    this.busy = false;
    if (this.needResync && this.visible && this.appForeground) {
      this.needResync = false;
      this.resync();
    }
  }

  // 恢复显示时：先向服务端校准剩余时间与状态，再决定是否启停计时。
  // 有写请求在途时本轮跳过并标记，待写请求结束后补一次校准（页面可见时），避免计时长期停摆。
  // 响应回来时若已有更新的写请求或更新的 GET，直接丢弃旧快照。
  private async resync(): Promise<void> {
    const api = this.api();
    const paperRef = this.paper;
    if (!api || !paperRef || this.disposed || !this.visible || !this.appForeground) {
      return;
    }
    if (this.busy) {
      this.needResync = true;
      return;
    }
    const guard = this.guard;
    const stamp = guard.beginFetch();
    if (!stamp) {
      return;
    }
    this.needResync = false;
    const gen = AppStore.authGen;
    try {
      const p = await api.paper(paperRef.id);
      if (gen !== AppStore.authGen || this.disposed || !this.visible || !this.appForeground || !guard.acceptFetch(stamp)) {
        return;
      }
      if (!this.paper || this.paper.id !== paperRef.id) {
        return;
      }
      this.paper = p;
      this.remaining = p.remaining_seconds;
      if (this.itemIndex >= p.items.length && p.items.length > 0) {
        this.itemIndex = p.items.length - 1;
      }
      const wasCalibError = this.resyncFailed;
      this.resyncFailed = false;
      if (wasCalibError) {
        // 只清除“校准失败”提示，保留其它业务错误（如作答/交卷失败）供用户处理。
        this.msg = '';
      }
      if (p.status === 'draft') {
        this.submitAttempted = false;
        AppStore.setSimQuiet(this.visible && this.appForeground && mockQuietFor(p.status));
        this.startClock();
      } else {
        this.stopClock();
        AppStore.setSimQuiet(this.visible && this.appForeground && mockQuietFor(p.status));
        this.submitAttempted = false;
        this.submitFailed = false;
      }
    } catch (e) {
      // 旧校准的失败同样要过时序/卷判定：不能把已经过时或已被新操作取代的失败提示写到当前状态。
      if (gen === AppStore.authGen && !this.disposed && this.visible && this.appForeground && this.paper && this.paper.id === paperRef.id && guard.acceptFetch(stamp)) {
        this.resyncFailed = true;
        this.msg = '暂时无法校准考试剩余时间；联网后点“重试校准”，或返回本页会自动重试。';
      }
    }
  }

  private startClock(): void {
    this.stopClock();
    if (!this.visible || !this.appForeground || this.disposed) {
      return;
    }
    this.tick = 0;
    this.clock = setInterval(() => {
      if (!this.paper || this.paper!.status !== 'draft' || this.disposed) {
        return;
      }
      this.remaining = Math.max(0, this.remaining - 1);
      this.tick = this.tick + 1;
      if (mockShouldAutoSubmit(this.paper!.status, this.remaining, this.busy, this.submitAttempted)) {
        // 到期自动交卷只尝试一次；失败后由“重试交卷”或每 30 秒的服务端校准恢复，不无限重试。
        this.submitAttempted = true;
        this.submitPaper();
      } else if (this.tick % 30 === 0 && !this.busy) {
        this.refreshPaper();
      }
    }, 1000);
  }

  // 每 30 秒服务端校准；只允许在无写请求在途时发出，且只接受最新一次校准响应。
  private async refreshPaper(): Promise<void> {
    const api = this.api();
    const paperRef = this.paper;
    if (!api || !paperRef || this.busy || this.disposed) {
      return;
    }
    const guard = this.guard;
    const stamp = guard.beginFetch();
    if (!stamp) {
      return;
    }
    const gen = AppStore.authGen;
    try {
      const p = await api.paper(paperRef.id);
      if (gen !== AppStore.authGen || this.disposed || !this.visible || !this.appForeground || !guard.acceptFetch(stamp)) {
        return;
      }
      if (!this.paper || this.paper.id !== paperRef.id) {
        return;
      }
      this.paper = p;
      this.remaining = p.remaining_seconds;
      if (this.itemIndex >= p.items.length && p.items.length > 0) {
        this.itemIndex = p.items.length - 1;
      }
      this.resyncFailed = false;
      if (p.status !== 'draft') {
        this.stopClock();
        AppStore.setSimQuiet(false);
        this.submitAttempted = false;
        this.submitFailed = false;
      } else {
        AppStore.setSimQuiet(true);
        if (p.remaining_seconds > 0) {
          this.submitAttempted = false;
        }
        if (this.clock < 0) {
          this.startClock();
        }
      }
    } catch (e) {
      // 保留本地显示；返回本页或“重试校准”时再校准
    }
  }

  private async createPaper(): Promise<void> {
    if (this.busy) {
      return;
    }
    const api = this.api();
    if (!api) {
      return;
    }
    if (!this.examId) {
      this.msg = '请先选择考试';
      return;
    }
    this.busy = true;
    const guard = this.guard;
    guard.beginMutation();
    const gen = AppStore.authGen;
    const eid = this.examId;
    const count = this.count;
    const duration = this.duration;
    const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
    let requestId: string = '';
    try {
      const signature = JSON.stringify([api.base, AppStore.identity, eid, count.toString(), duration.toString()]);
      const intent = await this.creationIntent.begin(ctx, signature);
      requestId = intent.requestId;
      if (gen !== AppStore.authGen || this.disposed) { return; }
      const p = await api.createPaper(eid, count, duration, requestId);
      if (gen !== AppStore.authGen || this.disposed) {
        return;
      }
      await this.creationIntent.finish(ctx, requestId);
      if (gen !== AppStore.authGen || this.disposed) { return; }
      this.paper = p;
      this.viewGen = this.viewGen + 1;
      this.submitFailed = false;
      this.itemIndex = 0;
      this.remaining = p.remaining_seconds;
      this.msg = '';
      AppStore.setSimQuiet(this.visible && this.appForeground && mockQuietFor(p.status));
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed) {
        const error = e as ApiError;
        if (error.status >= 400 && error.status < 500 && requestId) {
          await this.creationIntent.finish(ctx, requestId);
          if (gen !== AppStore.authGen || this.disposed) { return; }
          this.msg = error.message;
        } else {
          this.msg = (e as Error).message + '；重试将沿用本次创建标识，服务端会恢复同一份试卷。';
        }
        this.refreshListOnly(gen);
      }
    } finally {
      guard.endMutation();
      this.endBusy(gen);
    }
  }

  private async openPaper(id: string): Promise<void> {
    if (this.busy) {
      return;
    }
    const api = this.api();
    if (!api) {
      return;
    }
    this.busy = true;
    this.stopClock();
    const guard = this.guard;
    guard.beginMutation();
    const gen = AppStore.authGen;
    try {
      const p = await api.paper(id);
      if (gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.paper = p;
      this.viewGen = this.viewGen + 1;
      this.submitFailed = false;
      this.remaining = p.remaining_seconds;
      this.itemIndex = 0;
      this.msg = '';
      this.resyncFailed = false;
      AppStore.setSimQuiet(this.visible && this.appForeground && mockQuietFor(p.status));
      if (p.status === 'draft') {
        this.submitAttempted = false;
        this.startClock();
      }
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed) {
        this.msg = (e as Error).message;
      }
    } finally {
      guard.endMutation();
      this.endBusy(gen);
    }
  }

  private async fillPaper(): Promise<void> {
    if (this.busy) {
      return;
    }
    const api = this.api();
    if (!api || !this.paper || this.paper!.status !== 'preparing') {
      return;
    }
    this.busy = true;
    const guard = this.guard;
    guard.beginMutation();
    const gen = AppStore.authGen;
    const pid = this.paper!.id;
    const viewGen = this.viewGen;
    try {
      const r = await api.fillPaper(pid);
      if (gen !== AppStore.authGen || this.disposed || !mockViewMatches(viewGen, this.viewGen, pid, this.paper ? this.paper!.id : '')) {
        return;
      }
      this.paper = r.paper;
      this.remaining = r.paper.remaining_seconds;
      this.msg = this.paper!.missing_count ? '本次保存了部分题目，可继续补齐缺口。' : '试卷准备好了，点击开始才会计时。';
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed && mockViewMatches(viewGen, this.viewGen, pid, this.paper ? this.paper!.id : '')) {
        this.msg = (e as Error).message;
      }
    } finally {
      guard.endMutation();
      this.endBusy(gen);
    }
  }

  private async beginPaper(): Promise<void> {
    if (this.busy) {
      return;
    }
    const api = this.api();
    if (!api || !this.paper || this.paper!.status !== 'ready') {
      return;
    }
    this.busy = true;
    const guard = this.guard;
    guard.beginMutation();
    const gen = AppStore.authGen;
    const pid = this.paper!.id;
    const viewGen = this.viewGen;
    try {
      const p = await api.startPaper(pid);
      if (gen !== AppStore.authGen || this.disposed || !mockViewMatches(viewGen, this.viewGen, pid, this.paper ? this.paper!.id : '')) {
        return;
      }
      this.paper = p;
      this.submitFailed = false;
      this.remaining = p.remaining_seconds;
      this.msg = '';
      this.submitAttempted = false;
      AppStore.setSimQuiet(this.visible && this.appForeground && mockQuietFor(p.status));
      if (p.status === 'draft') {
        this.startClock();
      }
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed && mockViewMatches(viewGen, this.viewGen, pid, this.paper ? this.paper!.id : '')) {
        this.msg = (e as Error).message;
      }
    } finally {
      guard.endMutation();
      this.endBusy(gen);
    }
  }

  private async paperAnswer(index: number): Promise<void> {
    const status = this.paper ? this.paper!.status : '';
    if (!mockCanAnswer(status, this.remaining, this.busy)) {
      return;
    }
    const api = this.api();
    if (!api || !this.paper) {
      return;
    }
    const paperRef = this.paper!;
    const item = paperRef.items[this.itemIndex];
    if (!item) {
      return;
    }
    this.busy = true;
    const guard = this.guard;
    guard.beginMutation();
    const gen = AppStore.authGen;
    const viewGen = this.viewGen;
    try {
      const r = await api.savePaperAnswer(paperRef.id, item.id, index);
      if (gen !== AppStore.authGen || this.disposed || !mockViewMatches(viewGen, this.viewGen, paperRef.id, this.paper ? this.paper!.id : '')) {
        return;
      }
      this.paper = r.paper;
      this.remaining = r.paper.remaining_seconds;
      this.resyncFailed = false;
      if (r.paper.status !== 'draft') {
        // 服务端判定已到期并完成交卷：立即切到结果视图，不再允许作答。
        this.stopClock();
        AppStore.setSimQuiet(false);
        this.submitAttempted = false;
      } else if (r.paper.remaining_seconds > 0) {
        this.msg = '';
      }
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed && mockViewMatches(viewGen, this.viewGen, paperRef.id, this.paper ? this.paper!.id : '')) {
        this.msg = '答案没有保存成功：' + (e as Error).message + '；请重新选择，联网后可再试。';
      }
    } finally {
      guard.endMutation();
      this.endBusy(gen);
    }
  }

  // 交卷幂等：失败可安全重试，不会重复建卷或重复计分；自动交卷失败与手动重试共用此入口。
  private async submitPaper(): Promise<void> {
    if (this.busy) {
      return;
    }
    const api = this.api();
    if (!api || !this.paper) {
      if (this.paper && this.paper!.status === 'draft') {
        this.submitFailed = true;
        this.msg = '网络未连接，暂时无法交卷；恢复后点“重试交卷”。已保存的作答不会丢失。';
      }
      return;
    }
    this.busy = true;
    const guard = this.guard;
    guard.beginMutation();
    const gen = AppStore.authGen;
    const pid = this.paper!.id;
    const viewGen = this.viewGen;
    try {
      const p = await api.submitPaper(pid);
      if (gen !== AppStore.authGen || this.disposed || !mockViewMatches(viewGen, this.viewGen, pid, this.paper ? this.paper!.id : '')) {
        return;
      }
      this.paper = p;
      this.remaining = p.remaining_seconds;
      this.stopClock();
      AppStore.setSimQuiet(false);
      this.submitAttempted = false;
      this.submitFailed = false;
      this.resyncFailed = false;
      this.msg = '';
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed && mockViewMatches(viewGen, this.viewGen, pid, this.paper ? this.paper!.id : '')) {
        // 失败也按视图判定：已返回列表/已换卷时不把旧卷失败写进当前状态。
        this.submitFailed = true;
        const prefix = this.remaining <= 0 ? '时间已到，自动交卷未成功：' : '交卷未成功：';
        this.msg = prefix + (e as Error).message + '；可点“重试交卷”，已保存的作答不会丢失。';
      }
    } finally {
      guard.endMutation();
      this.endBusy(gen);
    }
  }

  private label(s: string): string {
    if (s === 'submitted') {
      return '已交卷';
    }
    if (s === 'draft') {
      return '答题中';
    }
    if (s === 'ready') {
      return '已准备好';
    }
    return '准备中';
  }

  private hasItem(): boolean {
    const p = this.paper;
    return !!p && p.items.length > 0 && this.itemIndex >= 0 && this.itemIndex < p.items.length;
  }

  private optionBg(index: number): string {
    if (!this.hasItem()) {
      return '#FFFFFF';
    }
    const p = this.paper!;
    const it = p.items[this.itemIndex];
    if (p.status === 'submitted') {
      if (index === it.correct_index) {
        return '#E4F2EA';
      }
      if (it.selected_index === index) {
        if (it.correct === false) { return '#FBEAEA'; }
        if (it.correct === true) { return '#E4F2EA'; }
        return '#E8EFF9';
      }
      return '#FFFFFF';
    }
    return it.selected_index === index ? '#365FC1' : '#FFFFFF';
  }

  private optionFg(index: number): string {
    if (!this.hasItem()) {
      return '#26344B';
    }
    const p = this.paper!;
    const it = p.items[this.itemIndex];
    if (p.status === 'submitted') {
      return '#26344B';
    }
    return it.selected_index === index ? '#FFFFFF' : '#26344B';
  }

  private timeText(): string {
    const m = Math.floor(this.remaining / 60);
    const s = this.remaining % 60;
    return m.toString() + ':' + s.toString().padStart(2, '0');
  }

  private resultItemLabel(): string {
    if (!this.paper || !this.paper.items[this.itemIndex]) { return '判题结果暂不可用'; }
    const item = this.paper.items[this.itemIndex];
    if (item.answered === false) { return '本题未作答'; }
    if (item.answered !== true || item.correct === undefined) { return '判题结果暂不可用'; }
    return item.correct === true ? '本题答对' : '本题未答对';
  }

  private resultBreakdown(): string {
    if (!this.paper || this.paper.status !== 'submitted') { return ''; }
    let correct = 0;
    let wrong = 0;
    let unanswered = 0;
    let unknown = 0;
    for (let i = 0; i < this.paper.items.length; i++) {
      const item = this.paper.items[i];
      if (item.answered === false) { unanswered++; }
      else if (item.answered === true && item.correct === true) { correct++; }
      else if (item.answered === true && item.correct === false) { wrong++; }
      else { unknown++; }
    }
    return '答对 ' + correct.toString() + ' · 答错 ' + wrong.toString() + ' · 未答 ' + unanswered.toString()
      + (unknown > 0 ? ' · 结果未提供 ' + unknown.toString() : '');
  }

  build() {
    NavDestination() {
      Column() {
        Row({ space: 10 }) {
          Button('← 返回', { type: ButtonType.Normal }).fontSize(14).height(44)
            .backgroundColor(Color.Transparent).fontColor('#26344B').onClick(() => { this.stopClock(); this.stack.pop(); })
          Text('模拟考场').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#26344B').layoutWeight(1);
        }.width('100%').padding({ left: 20, right: 20, top: 12, bottom: 12 }).backgroundColor(UiTheme.header('mock'))
        if (this.msg) {
          Row({ space: 8 }) {
            Text(this.msg).fontSize(14).fontColor('#AF5B4A').lineHeight(21).layoutWeight(1);
            if (!this.paper && !this.busy) {
              Button('重试加载', { type: ButtonType.Normal }).fontSize(14).height(44)
                .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.load(); });
            } else if (this.paper && this.paper!.status === 'draft' && this.resyncFailed && !this.busy) {
              Button('重试校准', { type: ButtonType.Normal }).fontSize(14).height(44)
                .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.resync(); });
            }
          }.width('100%').padding({ left: 20, right: 20 })
        }
        Scroll() {
          Column({ space: 12 }) {
            if (!this.paper) {
              Column({ space: 4 }) {
                Text('当前考试').fontSize(13).fontColor(UiTheme.muted).width('100%');
                Text(this.examName ? this.examName : (this.examId ? '已选择' : '未选择')).fontSize(20)
                  .fontWeight(FontWeight.Bold).fontColor(this.examId ? '#26344B' : '#9A6200')
                  .width('100%');
                if (!this.examId) {
                  Text('请先在“资料”或课程里选择当前考试，再准备模拟卷。').fontSize(13).lineHeight(20)
                    .fontColor(UiTheme.muted).width('100%');
                }
              }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')

              Column({ space: 10 }) {
                Text('试卷设置').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
                Row() {
                  Text('题数').fontSize(15).fontColor('#26344B').layoutWeight(1);
                  Counter() {
                    Text(this.count.toString()).fontSize(16);
                  }.onInc(() => { this.count = Math.min(20, this.count + 1); }).onDec(() => { this.count = Math.max(1, this.count - 1); })
                }.width('100%')
                Row() {
                  Text('时长（分钟）').fontSize(15).fontColor('#26344B').layoutWeight(1);
                  Counter() {
                    Text(this.duration.toString()).fontSize(16);
                  }.onInc(() => { this.duration = Math.min(120, this.duration + 5); }).onDec(() => { this.duration = Math.max(5, this.duration - 5); })
                }.width('100%')
                Text('题数 1–20，时长 5–120 分钟；准备期间不计时。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
                Button(this.busy ? '正在准备…' : '准备模拟卷', { type: ButtonType.Normal }).height(46).padding({left:20,right:20})
                  .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
                  .enabled(!this.busy && !!this.examId).onClick(() => { this.createPaper(); });
              }.padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')

              Row() {
                Text('已有模拟卷').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').layoutWeight(1);
                Text(this.papers.length.toString() + ' 份').fontSize(13).fontColor(UiTheme.muted);
              }.width('100%')
              if (this.papers.length === 0) {
                Text('还没有模拟卷。设置题数与时长后，点“准备模拟卷”开始。').fontSize(14).lineHeight(21)
                  .fontColor(UiTheme.muted).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%');
              }
              ForEach(this.papers, (p: Paper) => {
                Row({ space: 12 }) {
                  Column({ space: 6 }) {
                    Text(p.title).fontSize(15).lineHeight(22).fontColor('#26344B').width('100%');
                    Text(this.label(p.status) + ' · ' + p.question_count + ' 题').fontSize(13).fontColor(UiTheme.muted);
                  }.alignItems(HorizontalAlign.Start).layoutWeight(1)
                  Button('打开', { type: ButtonType.Normal }).height(44).fontSize(14)
                    .backgroundColor(Color.Transparent).fontColor('#365FC1')
                    .enabled(!this.busy).onClick(() => { this.openPaper(p.id); });
                }.width('100%').padding(14).backgroundColor('#FFFFFF').borderRadius(12)
              }, (p: Paper) => p.id)
            } else {
              Row({ space: 10 }) {
                Text(this.paper!.title).fontSize(20).fontWeight(FontWeight.Bold).fontColor('#26344B')
                  .layoutWeight(1);
                Text(this.label(this.paper!.status)).fontSize(13).fontColor('#365FC1');
              }.width('100%')
              if (this.paper!.status === 'preparing') {
                Column({ space: 8 }) {
                  Text('正在准备试卷').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
                  Text('已准备 ' + this.paper!.question_count + ' / ' + this.paper!.target_count + ' 题；准备期间不计时。')
                    .fontSize(14).lineHeight(21).fontColor(UiTheme.muted).width('100%');
                  Button(this.busy ? '正在补齐…' : '生成缺少的题目（每次 1 题）', { type: ButtonType.Normal }).height(46).width('100%')
                    .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
                    .enabled(!this.busy).onClick(() => { this.fillPaper(); });
                }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
              }
              if (this.paper!.status === 'ready') {
                Column({ space: 8 }) {
                  Text('模拟卷已准备好').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
                  Text('点击“开始考试”才会计时；开始后关闭提示与陪伴互动。').fontSize(14).lineHeight(21)
                    .fontColor(UiTheme.muted).width('100%');
                  Button('开始考试', { type: ButtonType.Normal }).height(46).padding({left:24,right:24})
                    .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
                    .enabled(!this.busy).onClick(() => { this.beginPaper(); });
                }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
              }
              if (this.paper!.status === 'draft' || this.paper!.status === 'submitted') {
                if (this.paper!.status === 'draft') {
                  if (this.remaining > 0) {
                    Column({ space: 4 }) {
                      Text('剩余时间').fontSize(13).fontColor(UiTheme.muted).width('100%');
                      Text(this.timeText()).fontSize(34).fontWeight(FontWeight.Bold)
                        .fontColor(this.remaining <= 60 ? '#AF5B4A' : '#365FC1').width('100%');
                      Text(this.remaining <= 60 ? '最后 1 分钟，请及时交卷。' : '答案自动保存；考试中关闭提示与陪伴互动。')
                        .fontSize(13).lineHeight(20).fontColor(this.remaining <= 60 ? '#AF5B4A' : UiTheme.muted).width('100%');
                    }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
                  } else {
                    Column({ space: 8 }) {
                      Text('时间已到').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#AF5B4A').width('100%');
                      Text(this.busy ? '正在向服务端交卷…' : '自动交卷未成功，已保存的作答不会丢失。').fontSize(14).lineHeight(21)
                        .fontColor(UiTheme.muted).width('100%');
                      Button(this.busy ? '正在交卷…' : '重试交卷', { type: ButtonType.Normal }).height(46).width('100%')
                        .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
                        .enabled(!this.busy).onClick(() => { this.submitPaper(); });
                    }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
                  }
                } else {
                  Column({ space: 4 }) {
                    Text('本次得分').fontSize(13).fontColor(UiTheme.muted).width('100%');
                    Text((this.paper!.score !== undefined ? this.paper!.score.toString() : '—') + ' 分')
                      .fontSize(30).fontWeight(FontWeight.Bold).fontColor('#365FC1').width('100%');
                    Text('已交卷 · 共 ' + this.paper!.items.length + ' 题').fontSize(13).fontColor(UiTheme.muted).width('100%');
                    Text(this.resultBreakdown()).fontSize(14).lineHeight(22).fontColor(UiTheme.ink).width('100%');
                  }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
                }
                if (this.paper!.items.length > 0) {
                  Column({ space: 10 }) {
                    Row() {
                      Text('第 ' + (this.itemIndex + 1) + ' / ' + this.paper!.items.length + ' 题')
                        .fontSize(14).fontWeight(FontWeight.Bold).fontColor('#26344B').layoutWeight(1);
                      Text('单选题').fontSize(12).fontColor(UiTheme.muted);
                    }.width('100%')
                    Text(this.paper!.items[this.itemIndex].stem).fontSize(17).lineHeight(26)
                      .fontColor('#26344B').width('100%');
                    ForEach(this.paper!.items[this.itemIndex].options, (opt: string, index: number) => {
                      if (this.paper!.status === 'submitted') {
                        // Results are readable static content, not disabled system buttons.
                        Row({ space: 10 }) {
                          Text(String.fromCharCode(65 + index)).fontSize(13).fontWeight(FontWeight.Bold)
                            .fontColor(this.optionFg(index)).width(22).textAlign(TextAlign.Center);
                          Text(opt).fontSize(15).lineHeight(23).fontColor(this.optionFg(index))
                            .layoutWeight(1).textAlign(TextAlign.Start);
                        }.width('100%').padding({ left: 14, right: 14, top: 11, bottom: 11 })
                          .alignItems(VerticalAlign.Top).constraintSize({ minHeight: 46 }).borderRadius(10)
                          .backgroundColor(this.optionBg(index)).id('mock-result-option-' + index.toString())
                      } else {
                        Button({ type: ButtonType.Normal }) {
                          Row({ space: 10 }) {
                            Text(String.fromCharCode(65 + index)).fontSize(13).fontWeight(FontWeight.Bold)
                              .fontColor(this.optionFg(index)).width(22).textAlign(TextAlign.Center);
                            Text(opt).fontSize(15).lineHeight(23).fontColor(this.optionFg(index))
                              .layoutWeight(1).textAlign(TextAlign.Start);
                          }.width('100%').padding({ left: 14, right: 14, top: 11, bottom: 11 }).alignItems(VerticalAlign.Top)
                        }
                        .width('100%').constraintSize({ minHeight: 46 }).borderRadius(10)
                        .backgroundColor(this.optionBg(index))
                        .enabled(mockCanAnswer(this.paper!.status, this.remaining, this.busy))
                        .onClick(() => { this.paperAnswer(index); });
                      }
                    }, (opt: string, index: number) => index.toString())
                  }.padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
                  Row({ space: 12 }) {
                    Button('上一题', { type: ButtonType.Normal }).height(44).layoutWeight(1).fontSize(14)
                      .backgroundColor(Color.Transparent)
                      .fontColor(this.itemIndex > 0 ? '#365FC1' : '#A9B0BE')
                      .enabled(this.itemIndex > 0).onClick(() => { this.itemIndex = this.itemIndex - 1; });
                    Button('下一题', { type: ButtonType.Normal }).height(44).layoutWeight(1).fontSize(14)
                      .backgroundColor(Color.Transparent)
                      .fontColor(this.itemIndex < this.paper!.items.length - 1 ? '#365FC1' : '#A9B0BE')
                      .enabled(this.itemIndex < this.paper!.items.length - 1).onClick(() => { this.itemIndex = this.itemIndex + 1; });
                  }.width('100%')
                  if (this.paper!.status === 'submitted') {
                    Column({ space: 6 }) {
                      Text(this.resultItemLabel()).fontSize(15).fontWeight(FontWeight.Bold)
                        .fontColor(this.paper!.items[this.itemIndex].correct === true ? UiTheme.action
                          : this.paper!.items[this.itemIndex].correct === false && this.paper!.items[this.itemIndex].answered === true ? '#AF5B4A' : UiTheme.muted).width('100%');
                      Text('正确答案：' + this.correctAnswerLabel())
                        .fontSize(14).lineHeight(21).fontColor('#26344B').width('100%');
                      Text('解析：' + (this.paper!.items[this.itemIndex].explanation
                        ? this.paper!.items[this.itemIndex].explanation : '暂无解析'))
                        .fontSize(15).lineHeight(25).fontColor('#26344B').width('100%');
                      Text('出处：第 ' + this.paper!.items[this.itemIndex].page_no + ' 页 · '
                        + this.paper!.items[this.itemIndex].evidence_quote)
                        .fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
                    }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
                  }
                } else {
                  Text('这份模拟卷暂时没有题目，可返回列表重新准备。').fontSize(13).lineHeight(20)
                    .fontColor(UiTheme.muted).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%');
                }
                if (this.paper!.status === 'draft' && this.remaining > 0 && this.paper!.items.length > 0) {
                  if (this.submitFailed) {
                    // 手动交卷失败后入口与提示保持一致：直接重试交卷（接口幂等）。
                    Button(this.busy ? '正在交卷…' : '重试交卷', { type: ButtonType.Normal }).height(46).width('100%')
                      .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
                      .enabled(!this.busy).onClick(() => { this.submitPaper(); });
                  } else {
                    Button('交卷并查看结果', { type: ButtonType.Normal }).height(46).width('100%')
                      .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
                      .enabled(!this.busy).onClick(() => {
                        this.getUIContext().showAlertDialog({
                          title: '现在交卷？',
                          message: '未作答题目将按未答记录。',
                          primaryButton: { value: '继续答题', action: () => {} },
                          secondaryButton: { value: '确认交卷', action: () => { this.submitPaper(); } }
                        });
                      });
                  }
                }
              }
              Row() {
                Button('返回列表', { type: ButtonType.Normal }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor(UiTheme.muted).onClick(() => {
                    // 视图代次前进：此后旧卷的作答/交卷迟到响应一律丢弃，不会把旧卷重新塞回列表。
                    this.stopClock();
                    AppStore.setSimQuiet(false);
                    this.submitAttempted = false;
                    this.resyncFailed = false;
                    this.submitFailed = false;
                    this.viewGen = this.viewGen + 1;
                    this.paper = undefined;
                    this.msg = '';
                    this.load();
                  });
              }.width('100%')
            }
          }.width('100%').padding({ left: 20, right: 20, top: 8, bottom: 24 })
        }.layoutWeight(1).scrollBar(BarState.Off).align(Alignment.Top)
      }.width('100%').height('100%').backgroundColor(UiTheme.page('mock'))
    }
    .hideTitleBar(true)
    .onShown(() => {
      this.visible = true;
      if (this.disposed) {
        return;
      }
      if (this.paper) {
        this.resync();
      } else if (this.shownOnce) {
        // 返回列表/回到本页时刷新列表状态，避免显示过期的卷状态。
        this.load();
      }
      this.shownOnce = true;
    })
    .onHidden(() => { this.visible = false; this.stopClock(); AppStore.setSimQuiet(false); })
  }
}
