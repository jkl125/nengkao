import { UiTheme } from './UiTheme';
import { AppStore, EmptyParam } from '../common/AppStore';
import systemDateTime from '@ohos.systemDateTime';

import { StudyApi, FocusCategory, FocusTask, FocusSession, FocusCurrent, FocusStats, FocusDayStat, FocusCategoryStat, CountdownExam } from '../common/StudyApi';

interface FocusStatRowArgs { label: string; detail: string; }
interface FocusTaskGroup { name: string; color: string; tasks: FocusTask[]; }

// D：专注页。服务端计时为准，暂停不计时，倒计时不多算；
// onShown/前后台回来重新校准，不用 setInterval 次数代表真实时长。
@Component
export struct FocusPage {
  stack: NavPathStack = new NavPathStack();
  @State connected: boolean = false;
  @State msg: string = '';
  @State okMsg: string = '';
  @State busy: boolean = false;
  @State categories: FocusCategory[] = [];
  @State tasks: FocusTask[] = [];
  @State current: FocusCurrent | undefined = undefined;
  @State stats: FocusStats | undefined = undefined;
  @State countdown: CountdownExam | undefined = undefined;
  @State currentExamName: string = '';
  @State mode: string = 'countdown';
  @State minutes: number = 25;
  @State selectedTaskId: string = '';
  @State selectedCategoryId: string = '';
  @State taskTitle: string = '';
  @State taskMinutes: string = '25';
  @State categoryName: string = '';
  @State categoryColor: string = 'blue';
  @State tick: number = 0;
  @State view: string = 'home';
  @State timerCollapsed: boolean = false;
  @State setupExpanded: boolean = false;
  @State statDetailsExpanded: boolean = false;
  @State weekStart: string = '';
  @State settleTried: string = '';
  @State settleError: string = '';
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private timer: number = -1;
  private anchorUptime: number = 0;

  aboutToAppear(): void {
    this.loadAll();
    this.loadStats();
    this.startTicker();
  }

  aboutToDisappear(): void {
    this.stopTicker();
  }

  onAuthChange(): void {
    this.current = undefined;
    this.stats = undefined;
    this.tasks = [];
    this.categories = [];
    this.countdown = undefined;
    this.currentExamName = '';
    this.selectedTaskId = '';
    this.loadAll();
  }

  private startTicker(): void {
    this.stopTicker();
    this.timer = setInterval(() => { this.tick = this.tick + 1; this.checkExpiry(); }, 1000);
  }

  private stopTicker(): void {
    if (this.timer >= 0) {
      clearInterval(this.timer);
      this.timer = -1;
    }
  }

  private applyEntryParam(param: EmptyParam | undefined): void {
    // Only the explicit records statistics entry starts here; other focus entries keep the timer.
    this.view = param && param.from === 'records-stats' ? 'stats' : 'home';
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async loadAll(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.connected = false;
      this.msg = '还没有连接服务。请回到“我的”连接服务地址。';
      return;
    }
    const gen = AppStore.authGen;
    this.busy = true;
    this.settleTried = '';
    this.settleError = '';
    try {
      const ex = await api.exams();
      if (gen !== AppStore.authGen) { return; }
      // Match Today's default when no explicit selection has been saved yet.
      const eid = ex.current_exam_id ? ex.current_exam_id : (ex.exams.length > 0 ? ex.exams[0].id : '');
      this.currentExamName = '';
      for (let i = 0; i < ex.exams.length; i++) {
        if (ex.exams[i].id === eid) { this.currentExamName = ex.exams[i].name; break; }
      }
      const cd = await api.examCountdowns();
      if (gen !== AppStore.authGen) { return; }
      let pick: CountdownExam | undefined = undefined;
      for (let i = 0; i < cd.exams.length; i++) {
        if (cd.exams[i].id === eid) { pick = cd.exams[i]; break; }
      }
      this.countdown = pick;

      const cc = await api.focusCategories();
      if (gen !== AppStore.authGen) { return; }
      this.categories = cc.categories;

      const tt = await api.focusTasks();
      if (gen !== AppStore.authGen) { return; }
      this.tasks = tt.tasks;

      const cur = await api.focusCurrent();
      if (gen !== AppStore.authGen) { return; }
      this.current = cur;
      this.recordAnchor();

      const st = await api.focusStats(this.view === 'stats' ? this.weekStart : '');
      if (gen !== AppStore.authGen) { return; }
      this.stats = st;
      this.connected = true;
      this.msg = '';
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
        this.connected = AppStore.api !== undefined;
      }
    } finally {
      if (gen === AppStore.authGen) { this.busy = false; }
    }
  }

  private async refreshCurrentAndStats(): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    try {
const cur = await api.focusCurrent();
      if (gen !== AppStore.authGen) { return; }
      this.current = cur;
      this.recordAnchor();
      this.connected = true;
      this.msg = '';
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
        this.connected = AppStore.api !== undefined;
      }
    } finally {
      if (gen === AppStore.authGen) { this.busy = false; }
    }
  }

  private async loadStats(week: string = ''): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    try {
      const st = await api.focusStats(week);
      if (gen !== AppStore.authGen) { return; }
      this.stats = st;
      this.weekStart = st.week_start;
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    }
  }

  private shiftWeek(days: number): void {
    const base = this.stats ? this.stats.week_start : this.weekStart;
    if (!base) { return; }
    const parts = base.split('-');
    if (parts.length !== 3) { return; }
    const dt = new Date(Date.UTC(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1, parseInt(parts[2], 10)));
    dt.setUTCDate(dt.getUTCDate() + days);
    this.loadStats(dt.getUTCFullYear().toString() + '-' + this.two(dt.getUTCMonth() + 1) + '-' + this.two(dt.getUTCDate()));
  }


  private activeSession(): FocusSession | undefined {
    if (this.current && this.current.active) { return this.current.active; }
    return undefined;
  }

  private extraSeconds(): number {
    const s = this.activeSession();
    if (!s || !this.anchorUptime) { return 0; }
    let now = 0;
    try {
      now = systemDateTime.getUptime(systemDateTime.TimeType.STARTUP);
    } catch (e) {
      return 0;
    }
    const d = Math.floor((now - this.anchorUptime) / 1000);
    return d > 0 ? d : 0;
  }

  private recordAnchor(): void {
    try {
      this.anchorUptime = systemDateTime.getUptime(systemDateTime.TimeType.STARTUP);
    } catch (e) {
      this.anchorUptime = 0;
    }
  }

  private displaySeconds(): number {
    const s = this.activeSession();
    if (!s) { return 0; }
    if (s.status === 'paused') {
      return s.mode === 'countdown' ? s.remaining_seconds : s.actual_seconds;
    }
    const extra = this.extraSeconds();
    if (s.mode === 'countdown') {
      const left = s.remaining_seconds - extra;
      return left > 0 ? left : 0;
    }
    return s.actual_seconds + extra;
  }

  private two(n: number): string {
    return n < 10 ? ('0' + n.toString()) : n.toString();
  }

  private clockText(sec: number, tick: number): string {
    const s = sec > 0 ? Math.round(sec) : 0;
    const guard = tick >= 0 ? 0 : 0;
    const total = s + guard;
    return this.two(Math.floor(total / 60)) + ':' + this.two(total % 60);
  }

  private minText(seconds: number): string {
    const s = seconds > 0 ? Math.round(seconds) : 0;
    if (s < 60) { return s.toString() + ' 秒'; }
    const minutes = Math.floor(s / 60);
    const rest = s % 60;
    return minutes.toString() + ' 分钟' + (rest > 0 ? ' ' + rest.toString() + ' 秒' : '');
  }

  private colorHex(c: string): string {
    if (c === 'pink') { return '#E384AB'; }
    if (c === 'purple') { return '#A58AE3'; }
    if (c === 'green') { return '#5FBF8A'; }
    return '#2F6BFF';
  }

  private activeTasks(): FocusTask[] {
    return this.tasks.filter((t: FocusTask) => t.status === 'active');
  }

  private taskGroups(): FocusTaskGroup[] {
    const groups: FocusTaskGroup[] = [];
    const act = this.activeTasks();
    for (let i = 0; i < act.length; i++) {
      const t = act[i];
      const name = t.category_name ? t.category_name : '未分类';
      let idx = -1;
      for (let j = 0; j < groups.length; j++) {
        if (groups[j].name === name) { idx = j; break; }
      }
      if (idx < 0) {
        groups.push({ name: name, color: t.category_color, tasks: [t] });
      } else {
        groups[idx].tasks.push(t);
      }
    }
    return groups;
  }

  private progressPct(t: FocusTask): number {
    const target = t.target_minutes > 0 ? t.target_minutes * 60 : 1500;
    const p = Math.round((t.today_seconds / target) * 100);
    return p > 100 ? 100 : p;
  }

  private checkExpiry(): void {
    const s = this.activeSession();
    if (!s || s.status === 'paused' || s.mode !== 'countdown') { return; }
    if (this.displaySeconds() > 0) { return; }
    if (this.settleTried === s.id) { return; }
    this.settleTried = s.id;
    this.settleOnce(s.id);
  }

  private async settleOnce(id: string): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    try {
      const cur = await api.focusCurrent();
      if (gen !== AppStore.authGen) { return; }
      this.current = cur;
      this.recordAnchor();
      if (!cur.active && cur.last_finished && cur.last_finished.id === id) {
        this.settleError = '';
        this.okMsg = '本次专注已结束：实际 ' + this.minText(cur.last_finished.actual_seconds) + '。可以休息一下，或从任务里开始下一段。';
        this.loadStats();
      } else if (cur.active && cur.active.id === id) {
        this.settleError = '尚未同步结束，请联网后重试。';
      } else {
        this.settleTried = '';
      }
    } catch (e) {
      this.settleError = '尚未同步结束，请联网后重试。';
    }
  }

  private retrySettle(): void {
    const s = this.activeSession();
    if (!s) { return; }
    this.settleTried = '';
    this.settleError = '';
    this.settleOnce(s.id);
  }

  private countdownText(): string {
    const c = this.countdown;
    if (!c) { return this.currentExamName ? this.currentExamName + ' · 未设置日期' : '尚未选择考试'; }
    if (c.status === 'upcoming' && c.days !== null) { return c.days.toString() + ' 天后 · ' + c.name; }
    if (c.status === 'today') { return '今天考试 · ' + c.name; }
    if (c.status === 'ended') { return c.name + ' · 已结束'; }
    if (c.status === 'no_date') { return c.name + ' · 未设置日期'; }
    return c.name;
  }

  private async startTimer(): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    this.busy = true;
    this.msg = '';
    this.okMsg = '';
    const gen = AppStore.authGen;
    try {
      const r = await api.focusStart(this.selectedTaskId, this.mode, this.minutes);
      if (gen !== AppStore.authGen) { return; }
      if (!r.created) { this.okMsg = '已有一个进行中的专注，先继续或结束它。'; }
      await this.refreshCurrentAndStats();
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    } finally {
      if (gen === AppStore.authGen) { this.busy = false; }
    }
  }

  private async pauseTimer(): Promise<void> {
    const api = this.api();
    const active = this.activeSession();
    if (!api || !active) { return; }
    this.busy = true;
    this.msg = '';
    const gen = AppStore.authGen;
    try {
      await api.focusPause(active.id);
      await this.refreshCurrentAndStats();
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    } finally {
      if (gen === AppStore.authGen) { this.busy = false; }
    }
  }

  private async resumeTimer(): Promise<void> {
    const api = this.api();
    const active = this.activeSession();
    if (!api || !active) { return; }
    this.busy = true;
    this.msg = '';
    const gen = AppStore.authGen;
    try {
      await api.focusResume(active.id);
      await this.refreshCurrentAndStats();
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    } finally {
      if (gen === AppStore.authGen) { this.busy = false; }
    }
  }

  private async finishTimer(): Promise<void> {
    const api = this.api();
    const active = this.activeSession();
    if (!api || !active) { return; }
    this.busy = true;
    this.msg = '';
    this.okMsg = '';
    const gen = AppStore.authGen;
    try {
      const r = await api.focusFinish(active.id);
      if (gen !== AppStore.authGen) { return; }
      const s = r.session;
      this.okMsg = '本次专注已结束：实际 ' + this.minText(s.actual_seconds) + '（计划预计 ' + Math.round(s.target_seconds / 60).toString() + ' 分钟）。专注时长不代表注意力或学习效果。';
      await this.refreshCurrentAndStats();
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    } finally {
      if (gen === AppStore.authGen) { this.busy = false; }
    }
  }

  private async createTask(): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const title = this.taskTitle.trim();
    if (!title) { this.msg = '请填写任务名称。'; return; }
    let m = parseInt(this.taskMinutes, 10);
    if (isNaN(m) || m < 1) { m = 25; }
    if (m > 600) { m = 600; }
    this.busy = true;
    this.msg = '';
    this.okMsg = '';
    const gen = AppStore.authGen;
    try {
      await api.createFocusTask(title, m, this.selectedCategoryId);
      if (gen !== AppStore.authGen) { return; }
      this.taskTitle = '';
      await this.loadAll();
      this.okMsg = '任务已创建。';
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    } finally {
      if (gen === AppStore.authGen) { this.busy = false; }
    }
  }

  private async createCategory(): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const name = this.categoryName.trim();
    if (!name) { this.msg = '请填写分类名称。'; return; }
    this.busy = true;
    this.msg = '';
    this.okMsg = '';
    const gen = AppStore.authGen;
    try {
      await api.createFocusCategory(name, this.categoryColor);
      if (gen !== AppStore.authGen) { return; }
      this.categoryName = '';
      await this.loadAll();
      this.okMsg = '分类已创建。';
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    } finally {
      if (gen === AppStore.authGen) { this.busy = false; }
    }
  }

  private async setTaskStatus(id: string, status: string): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    this.msg = '';
    try {
      await api.updateFocusTask(id, status);
      if (gen !== AppStore.authGen) { return; }
      await this.loadAll();
      this.okMsg = status === 'completed' ? '任务已完成。' : '任务已归档，历史专注记录仍保留。';
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    }
  }

  private async archiveCategory(id: string): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    this.msg = '';
    try {
      await api.archiveFocusCategory(id);
      if (gen !== AppStore.authGen) { return; }
      if (this.selectedCategoryId === id) { this.selectedCategoryId = ''; }
      await this.loadAll();
      this.okMsg = '分类已归档，历史专注记录仍保留。';
    } catch (e) {
      if (gen === AppStore.authGen) { this.msg = (e as Error).message; }
    }
  }

  private barHeight(seconds: number): number {
    if (!this.stats || seconds <= 0) { return 0; }
    let max = 1;
    for (let i = 0; i < this.stats.days.length; i++) {
      if (this.stats.days[i].seconds > max) { max = this.stats.days[i].seconds; }
    }
    return Math.max(2, Math.round((seconds / max) * 72));
  }

  private activeCategoryList(): FocusCategory[] {
    return this.categories.filter((c: FocusCategory) => !c.archived);
  }

  private selectedTaskTitle(): string {
    for (let i = 0; i < this.tasks.length; i++) {
      if (this.tasks[i].id === this.selectedTaskId) { return this.tasks[i].title; }
    }
    return '不关联任务';
  }

  private selectedWeekLabel(): string {
    const s = this.stats;
    if (!s || !s.today_date) { return '所选周'; }
    // The server's Beijing calendar date defines the current natural week, never the device clock.
    const today = new Date(s.today_date + 'T00:00:00Z');
    if (!Number.isFinite(today.getTime())) { return '所选周'; }
    const daysFromMonday = (today.getUTCDay() + 6) % 7;
    today.setUTCDate(today.getUTCDate() - daysFromMonday);
    const monday = today.getUTCFullYear().toString() + '-' + this.two(today.getUTCMonth() + 1) + '-' + this.two(today.getUTCDate());
    return s.week_start === monday ? '本周' : '所选周';
  }

  private weekRangeText(): string {
    const s = this.stats;
    if (!s) { return '正在加载日期'; }
    return s.week_start + ' — ' + (s.week_end ? s.week_end : '结束日期未提供');
  }

  private chartMinuteText(seconds: number): string {
    if (seconds <= 0) { return '0'; }
    if (seconds < 6) { return '<0.1'; }
    const minutes = Math.round(seconds / 6) / 10;
    return minutes.toString();
  }

  private periodSessionText(session: FocusSession): string {
    if (session.period_seconds === undefined) { return '暂不可用'; }
    return this.minText(session.period_seconds);
  }

  @Builder
  presetBtn(label: string, value: number) {
    Button(label, { type: ButtonType.Normal }).height(44).fontSize(13).layoutWeight(1)
      .padding({ left: 2, right: 2 }).borderRadius(8)
      .backgroundColor(this.minutes === value ? '#E2EAF7' : Color.Transparent)
      .fontWeight(this.minutes === value ? FontWeight.Medium : FontWeight.Normal)
      .fontColor(this.minutes === value ? UiTheme.action : UiTheme.muted)
      .onClick(() => { this.minutes = value; })
  }

  @Builder
  modeBtn(label: string, value: string) {
    Column({ space: 0 }) {
      Button(label, { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL })
        .height(44).width('100%').fontSize(14).backgroundColor(Color.Transparent)
        .fontWeight(this.mode === value ? FontWeight.Bold : FontWeight.Normal)
        .fontColor(this.mode === value ? UiTheme.ink : UiTheme.muted)
        .onClick(() => { this.mode = value; })
      Row().height(2).width(this.mode === value ? 24 : 0).borderRadius(1).backgroundColor(UiTheme.action)
    }.layoutWeight(1).alignItems(HorizontalAlign.Center)
  }

  @Builder
  colorBtn(c: string) {
    Button({ type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }) {
      Column().width(24).height(24).borderRadius(12).backgroundColor(this.colorHex(c))
    }.width(44).height(44).padding(8).borderRadius(8)
      .backgroundColor(this.categoryColor === c ? '#E2EAF7' : Color.Transparent)
      .accessibilityText(c === 'blue' ? '蓝色分类' : c === 'pink' ? '粉色分类' : c === 'purple' ? '紫色分类' : '绿色分类')
      .onClick(() => { this.categoryColor = c; })
  }

  @Builder
  statRow($$: FocusStatRowArgs) {
    Row({ space: 12 }) {
      Text($$.label).fontSize(13).lineHeight(20).fontColor(UiTheme.muted).layoutWeight(1);
      Text($$.detail).fontSize(14).lineHeight(21).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).textAlign(TextAlign.End);
    }.width('100%').padding({ top: 6, bottom: 6 }).alignItems(VerticalAlign.Top)
  }

  @Builder
  timerCard() {
    Column({ space: 12 }) {
      if (this.activeSession()) {
        Text(this.activeSession()!.task_title ? this.activeSession()!.task_title : '这一段专注')
          .fontSize(18).lineHeight(27).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
        Text(this.activeSession()!.category_name + ' · '
          + (this.activeSession()!.mode === 'countdown' ? '倒计时' : '正计时') + ' · '
          + (this.activeSession()!.status === 'paused' ? '已暂停，不计时' : '正在计时'))
          .fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
        Text(this.clockText(this.displaySeconds(), this.tick)).fontSize(60).fontWeight(FontWeight.Medium)
          .fontColor('#2D4D62').width('100%').textAlign(TextAlign.Center).margin({ top: 28, bottom: 20 });
        Text(this.activeSession()!.mode === 'countdown'
          ? ('目标 ' + Math.round(this.activeSession()!.target_seconds / 60).toString() + ' 分钟 · 已专注 ' + this.minText(this.activeSession()!.actual_seconds))
          : ('已专注 ' + this.minText(this.displaySeconds())))
          .fontSize(13).lineHeight(20).fontColor(UiTheme.muted);
        if (this.settleError) {
          Row({ space: 6 }) {
            Text(this.settleError).fontSize(13).lineHeight(20).fontColor('#AF5B4A').layoutWeight(1);
            Button('重试同步', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.retrySettle(); });
          }.width('100%')
        }
        Row({ space: 12 }) {
          if (this.activeSession()!.status === 'paused') {
            Button('继续专注', { type: ButtonType.Normal }).height(46).borderRadius(9).fontSize(14)
              .padding({ left: 22, right: 22 }).backgroundColor(UiTheme.action).fontColor(Color.White)
              .enabled(!this.busy).onClick(() => { this.resumeTimer(); })
          } else {
            Button('暂停', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor(UiTheme.action)
              .enabled(!this.busy).onClick(() => { this.pauseTimer(); })
          }
          Button('结束本次', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
            .backgroundColor(Color.Transparent).fontColor('#A14C40').enabled(!this.busy).onClick(() => { this.finishTimer(); })
        }.width('100%').justifyContent(FlexAlign.Center)
        Button('收起，稍后继续', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(13)
          .backgroundColor(Color.Transparent).fontColor(UiTheme.muted).onClick(() => { this.timerCollapsed = true; })
      } else {
        Text(this.mode === 'countdown' ? '给这一段留出' : '从现在开始').fontSize(14).fontColor('#526F64');
        Text(this.mode === 'countdown' ? this.clockText(this.minutes * 60, 0) : '00:00')
          .fontSize(60).fontWeight(FontWeight.Medium).fontColor('#2D4D62').width('100%')
          .textAlign(TextAlign.Center).margin({ top: 6, bottom: 12 });
        Row({ space: 12 }) {
          this.modeBtn('倒计时', 'countdown')
          this.modeBtn('正计时', 'stopwatch')
        }.width('100%')
        if (this.mode === 'countdown') {
          Row({ space: 4 }) {
            this.presetBtn('5 分钟', 5)
            this.presetBtn('15 分钟', 15)
            this.presetBtn('25 分钟', 25)
            this.presetBtn('45 分钟', 45)
          }.width('100%')
        }
        Row({ space: 8 }) {
          Column({ space: 3 }) {
            Text('关联任务').fontSize(12).fontColor(UiTheme.muted).width('100%');
            Text(this.selectedTaskTitle()).fontSize(14).lineHeight(21).fontColor(UiTheme.ink).width('100%');
          }.layoutWeight(1).alignItems(HorizontalAlign.Start)
          Button(this.setupExpanded ? '收起设置' : '调整设置', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL })
            .height(44).fontSize(14).backgroundColor(Color.Transparent).fontColor(UiTheme.action)
            .onClick(() => { this.setupExpanded = !this.setupExpanded; })
        }.width('100%').padding({ top: 4, bottom: 4 })
        if (this.setupExpanded) {
          if (this.mode === 'countdown') {
            Row({ space: 8 }) {
              Text('自定义时长').fontSize(13).fontColor(UiTheme.ink).layoutWeight(1);
              TextInput({ text: this.minutes.toString() }).type(InputType.Number).width(76).height(44).borderRadius(8)
                .backgroundColor('#F0F3F5').fontSize(14)
                .onChange((v: string) => { const n = parseInt(v, 10); if (!isNaN(n) && n > 0 && n <= 600) { this.minutes = n; } });
              Text('分钟').fontSize(13).fontColor(UiTheme.muted);
            }.width('100%')
          }
          Button('不关联任务', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).width('100%')
            .borderRadius(8).fontSize(14).fontColor(this.selectedTaskId === '' ? UiTheme.action : UiTheme.muted)
            .backgroundColor(this.selectedTaskId === '' ? '#E8EFF6' : Color.Transparent)
            .onClick(() => { this.selectedTaskId = ''; })
          ForEach(this.activeTasks(), (t: FocusTask) => {
            Button({ type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }) {
              Text(t.title + ' · 目标 ' + t.target_minutes.toString() + ' 分钟').fontSize(14).lineHeight(21)
                .fontColor(this.selectedTaskId === t.id ? UiTheme.action : UiTheme.ink).width('100%').textAlign(TextAlign.Start);
            }.constraintSize({ minHeight: 44 }).width('100%').padding({ left: 12, right: 12, top: 10, bottom: 10 })
              .borderRadius(8).backgroundColor(this.selectedTaskId === t.id ? '#E8EFF6' : Color.Transparent)
              .onClick(() => { this.selectedTaskId = t.id; })
          }, (t: FocusTask) => t.id)
        }
        Button('开始专注', { type: ButtonType.Normal }).height(46).fontSize(15).borderRadius(9)
          .padding({ left: 30, right: 30 }).backgroundColor(UiTheme.action).fontColor(Color.White)
          .enabled(!this.busy).onClick(() => { this.startTimer(); })
        Text('暂停不计时，回来可继续。正计时单次最多 4 小时。').fontSize(12).lineHeight(19)
          .fontColor(UiTheme.muted).textAlign(TextAlign.Center).width('100%');
      }
      if (this.okMsg) {
        Text(this.okMsg).fontSize(13).lineHeight(20).fontColor('#37634A').padding({ top: 8, bottom: 4 }).width('100%');
      }
      if (this.current && this.current.last_finished && !this.current.active) {
        Divider().color(UiTheme.divider).margin({ top: 4, bottom: 2 });
        Text('上次专注：' + this.current.last_finished.task_title + ' · 实际 ' + this.minText(this.current.last_finished.actual_seconds))
          .fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
      }
    }.width('100%').padding(20).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Center);
  }

  @Builder
  taskOverview() {
    Column({ space: 14 }) {
      Text('我的任务').fontSize(18).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
      if (this.taskGroups().length === 0) {
        Text('还没有任务。可在下方管理入口新建，再关联到一次专注。').fontSize(14).lineHeight(22).fontColor(UiTheme.muted).width('100%');
      }
      ForEach(this.taskGroups(), (g: FocusTaskGroup) => {
        Column({ space: 8 }) {
          Text(g.name + ' · ' + g.tasks.length.toString() + ' 项').fontSize(13).fontWeight(FontWeight.Medium)
            .fontColor(UiTheme.muted).width('100%');
          ForEach(g.tasks, (t: FocusTask) => {
            Column({ space: 8 }) {
              Row({ space: 10 }) {
                Text(t.title).fontSize(16).lineHeight(24).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).layoutWeight(1);
                Button('开始', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => {
                    this.minutes = t.target_minutes > 0 ? t.target_minutes : 25;
                    this.selectedTaskId = t.id;
                    this.mode = 'countdown';
                    this.view = 'home';
                    this.startTimer();
                  })
              }.width('100%')
              Text('今日 ' + this.minText(t.today_seconds) + ' / 目标 ' + t.target_minutes.toString() + ' 分钟')
                .fontSize(13).fontColor(UiTheme.muted).width('100%');
              Progress({ value: this.progressPct(t), total: 100, type: ProgressType.Linear }).height(4).color(UiTheme.action)
            }.width('100%').padding(16)
              .backgroundColor(g.color === 'pink' ? '#F8E9EF' : g.color === 'green' ? '#E3EFE7' : g.color === 'purple' ? '#EEE8F7' : '#E5EDF8').borderRadius(10)
          }, (t: FocusTask) => t.id)
        }.width('100%')
      }, (g: FocusTaskGroup) => g.name)
    }.width('100%').alignItems(HorizontalAlign.Start);
  }

  @Builder
  weekNav() {
    Column({ space: 0 }) {
      Row({ space: 8 }) {
        Button('上一周', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
          .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.shiftWeek(-7); })
        Blank()
        Button('下一周', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
          .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.shiftWeek(7); })
      }.width('100%')
      Text(this.weekRangeText()).fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%').textAlign(TextAlign.Center);
    }.width('100%')
  }

  @Builder
  taskCard() {
    Column({ space: 12 }) {
      Text('任务').fontSize(18).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
      TextInput({ placeholder: '任务名称，例如：导数专项', text: this.taskTitle }).width('100%').height(46).borderRadius(8)
        .onChange((v: string) => { this.taskTitle = v; });
      Row({ space: 8 }) {
        Text('每日目标').fontSize(14).fontColor(UiTheme.ink).layoutWeight(1);
        TextInput({ text: this.taskMinutes }).type(InputType.Number).width(76).height(44).borderRadius(8)
          .onChange((v: string) => { this.taskMinutes = v; });
        Text('分钟').fontSize(13).fontColor(UiTheme.muted);
      }.width('100%')
      Scroll() {
        Row({ space: 6 }) {
          Button('无分类', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(13).borderRadius(8)
            .backgroundColor(this.selectedCategoryId === '' ? '#E3EBF7' : Color.Transparent)
            .fontColor(this.selectedCategoryId === '' ? UiTheme.action : UiTheme.muted)
            .onClick(() => { this.selectedCategoryId = ''; })
          ForEach(this.activeCategoryList(), (c: FocusCategory) => {
            Button(c.name, { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(13).borderRadius(8)
              .backgroundColor(this.selectedCategoryId === c.id ? '#E3EBF7' : Color.Transparent)
              .fontColor(this.selectedCategoryId === c.id ? UiTheme.action : UiTheme.muted)
              .onClick(() => { this.selectedCategoryId = c.id; })
          }, (c: FocusCategory) => c.id)
        }
      }.scrollable(ScrollDirection.Horizontal).scrollBar(BarState.Off).width('100%')
      Button('创建任务', { type: ButtonType.Normal }).height(46).fontSize(14).borderRadius(9)
        .padding({ left: 20, right: 20 }).backgroundColor(UiTheme.action).fontColor(Color.White)
        .enabled(!this.busy).onClick(() => { this.createTask(); })
      if (this.activeTasks().length === 0) {
        Text('还没有任务。新建后，可关联到一次专注。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
      }
      ForEach(this.activeTasks(), (t: FocusTask) => {
        Column({ space: 0 }) {
          Text(t.title).fontSize(15).lineHeight(23).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
          Row({ space: 4 }) {
            Text((t.category_name ? t.category_name : '无分类') + ' · 目标 ' + t.target_minutes.toString() + ' 分钟')
              .fontSize(12).lineHeight(19).fontColor(UiTheme.muted).layoutWeight(1);
            Button('完成', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(13)
              .padding({ left: 8, right: 8 }).backgroundColor(Color.Transparent).fontColor(UiTheme.action)
              .onClick(() => { this.setTaskStatus(t.id, 'completed'); });
            Button('归档', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(13)
              .padding({ left: 8, right: 8 }).backgroundColor(Color.Transparent).fontColor('#A14C40')
              .onClick(() => { this.setTaskStatus(t.id, 'archived'); });
          }.width('100%')
          Divider().color(UiTheme.divider);
        }.width('100%').padding({ top: 6, bottom: 4 })
      }, (t: FocusTask) => t.id)
    }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start);
  }

  @Builder
  categoryCard() {
    Column({ space: 12 }) {
      Text('分类').fontSize(18).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
      TextInput({ placeholder: '分类名称', text: this.categoryName }).width('100%').height(46).borderRadius(8)
        .onChange((v: string) => { this.categoryName = v; });
      Row({ space: 8 }) {
        Text('颜色').fontSize(14).fontColor(UiTheme.muted).layoutWeight(1);
        this.colorBtn('blue')
        this.colorBtn('pink')
        this.colorBtn('purple')
        this.colorBtn('green')
      }.width('100%')
      Button('创建分类', { type: ButtonType.Normal }).height(46).fontSize(14).borderRadius(9)
        .padding({ left: 20, right: 20 }).backgroundColor(UiTheme.action).fontColor(Color.White)
        .enabled(!this.busy).onClick(() => { this.createCategory(); })
      if (this.activeCategoryList().length === 0) {
        Text('分类用于区分科目，归档不会删除历史记录。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
      }
      ForEach(this.activeCategoryList(), (c: FocusCategory) => {
        Row({ space: 10 }) {
          Column().width(8).height(8).borderRadius(4).backgroundColor(this.colorHex(c.color));
          Text(c.name + ' · ' + c.task_count.toString() + ' 项任务').fontSize(14).lineHeight(21).fontColor(UiTheme.ink).layoutWeight(1);
          Button('归档', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(13)
            .backgroundColor(Color.Transparent).fontColor('#A14C40').onClick(() => { this.archiveCategory(c.id); });
        }.width('100%')
      }, (c: FocusCategory) => c.id)
    }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start);
  }

  @Builder
  statsCard() {
    Column({ space: 12 }) {
      Text('实际专注时间').fontSize(19).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
      Text('北京时间自然周；只累计已结束的专注，暂停不计入。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
      this.weekNav()
      if (this.stats) {
        this.statRow({ label: '今日' + (this.stats!.today_date ? ' · ' + this.stats!.today_date : ''),
          detail: this.minText(this.stats!.today_seconds) + ' · ' + this.stats!.today_sessions.toString() + ' 次' })
        this.statRow({ label: this.selectedWeekLabel() + '累计', detail: this.minText(this.stats!.week_seconds) + ' · ' + this.stats!.week_sessions.toString() + ' 次' })
        Divider().color(UiTheme.divider);
        Text('每日专注（分钟）').fontSize(14).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
        Row({ space: 2 }) {
          ForEach(this.stats!.days, (d: FocusDayStat) => {
            Column({ space: 6 }) {
              Text(this.chartMinuteText(d.seconds)).fontSize(12).fontColor(UiTheme.ink).width('100%').textAlign(TextAlign.Center);
              Column() {
                Column().height(this.barHeight(d.seconds)).width(16).backgroundColor(UiTheme.action).borderRadius({ topLeft: 3, topRight: 3 });
              }.height(72).width('100%').justifyContent(FlexAlign.End)
              Text(d.date.substring(5)).fontSize(12).fontColor(UiTheme.muted).width('100%').textAlign(TextAlign.Center);
            }.layoutWeight(1).alignItems(HorizontalAlign.Center)
          }, (d: FocusDayStat) => d.date)
        }.width('100%').padding({ top: 4, bottom: 6 })
        if (this.stats!.week_seconds === 0) {
          Text(this.selectedWeekLabel() + '没有已结束的专注记录。进行中的专注结束后才会计入。')
            .fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
        }
        if (this.stats!.categories.length > 0) {
          Text('时间用在哪里').fontSize(16).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%').margin({ top: 8 });
          ForEach(this.stats!.categories, (c: FocusCategoryStat) => {
            Row({ space: 8 }) {
              Column().width(8).height(8).borderRadius(4).backgroundColor(this.colorHex(c.color));
              Text(c.name).fontSize(14).lineHeight(21).fontColor(UiTheme.ink).layoutWeight(1);
              Text(this.minText(c.seconds) + ' · ' + c.sessions.toString() + ' 次').fontSize(13).fontColor(UiTheme.muted);
            }.width('100%').padding({ top: 4, bottom: 4 })
          }, (c: FocusCategoryStat) => c.name)
        }
        Button(this.statDetailsExpanded ? '收起每日与会话明细' : '查看每日与会话明细', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL })
          .height(44).fontSize(14).backgroundColor(Color.Transparent).fontColor(UiTheme.action)
          .onClick(() => { this.statDetailsExpanded = !this.statDetailsExpanded; })
        if (this.statDetailsExpanded) {
          ForEach(this.stats!.days, (d: FocusDayStat) => {
            this.statRow({ label: d.date, detail: this.minText(d.seconds) + ' · ' + d.sessions.toString() + ' 次' })
          }, (d: FocusDayStat) => d.date)
          Divider().color(UiTheme.divider);
          Text('所选周内的会话').fontSize(15).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
          ForEach(this.stats!.sessions, (s: FocusSession) => {
            Column({ space: 5 }) {
              Text((s.task_title ? s.task_title : '专注') + ' · ' + s.category_name).fontSize(14).lineHeight(21).fontColor(UiTheme.ink).width('100%');
              Text('所选周计入 ' + this.periodSessionText(s)).fontSize(13).lineHeight(20).fontColor(UiTheme.action).width('100%');
              Text('整次实际 ' + this.minText(s.actual_seconds) + ' · 专注目标 ' + Math.round(s.target_seconds / 60).toString() + ' 分钟')
                .fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
              Divider().color(UiTheme.divider).margin({ top: 5 });
            }.width('100%').padding({ top: 5, bottom: 5 })
          }, (s: FocusSession) => s.id)
          if (this.stats!.sessions.length === 0) {
            Text('所选周暂无已结束的会话。').fontSize(13).fontColor(UiTheme.muted).width('100%');
          }
        }
        Divider().color(UiTheme.divider);
        Text('当前任务库存：进行中 ' + this.stats!.tasks.active.toString() + ' · 已完成 '
          + this.stats!.tasks.completed.toString() + ' · 已归档 ' + this.stats!.tasks.archived.toString())
          .fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
        Text('专注目标合计 ' + this.stats!.planned_minutes.toString() + ' 分钟，不是实际时长或考试复习预算。')
          .fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
        if (this.stats!.as_of) {
          Text('数据截至 ' + this.stats!.as_of!.replace('T', ' ').replace('Z', ' UTC')).fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
        }
      } else {
        Text('正在加载专注统计…').fontSize(14).fontColor(UiTheme.muted).width('100%');
      }
    }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start);
  }

  build() {
    NavDestination() {
      Column() {
        Row({ space: 8 }) {
          Button('返回', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).fontSize(14).height(44)
            .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.stack.pop(); })
          Text('专注').fontSize(22).fontWeight(FontWeight.Bold).fontColor(UiTheme.ink).layoutWeight(1);
          Button('刷新', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).fontSize(14).height(44)
            .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.loadAll(); })
        }.width('100%').padding({ left: 12, right: 12, top: 12, bottom: 12 }).backgroundColor(UiTheme.header('focus'))
        if (this.msg) {
          Text(this.msg).fontSize(13).lineHeight(20).fontColor('#AF5B4A').width('100%').padding({ left: 20, right: 20, top: 10, bottom: 4 });
        }
        Scroll() {
          Column({ space: 22 }) {
            if (this.view === 'home' && this.activeSession() && !this.timerCollapsed) {
              this.timerCard()
            } else if (this.view === 'stats') {
              Button('返回专注', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
                .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.view = 'home'; })
              this.statsCard()
            } else if (this.view === 'manage') {
              Row({ space: 8 }) {
                Text('管理任务与分类').fontSize(19).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).layoutWeight(1);
                Button('返回专注', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.view = 'home'; })
              }.width('100%')
              this.taskCard()
              this.categoryCard()
            } else {
              Text(this.countdownText()).fontSize(14).lineHeight(22).fontColor('#4D6E60').width('100%');
              if (this.activeSession() && this.timerCollapsed) {
                Row({ space: 12 }) {
                  Column({ space: 4 }) {
                    Text(this.activeSession()!.task_title ? this.activeSession()!.task_title : '专注进行中').fontSize(16).lineHeight(24).fontColor(UiTheme.ink).width('100%');
                    Text(this.clockText(this.displaySeconds(), this.tick)).fontSize(28).fontWeight(FontWeight.Medium).fontColor('#2D4D62');
                  }.layoutWeight(1).alignItems(HorizontalAlign.Start)
                  Button('展开计时', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
                    .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.timerCollapsed = false; })
                }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12)
              } else {
                this.timerCard()
              }
              this.taskOverview()
              Row({ space: 12 }) {
                Button('管理任务与分类', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.view = 'manage'; })
                Button('专注统计', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.view = 'stats'; this.loadStats(); })
              }.width('100%')
            }
          }.width('100%').padding({ left: 20, right: 20, top: 20, bottom: 32 }).alignItems(HorizontalAlign.Start)
        }.layoutWeight(1).scrollBar(BarState.Off)
      }.width('100%').height('100%').backgroundColor(UiTheme.page('focus'))
    }
    .hideTitleBar(true)
    .onReady((context: NavDestinationContext) => {
      this.applyEntryParam(context.pathInfo.param as EmptyParam);
    })
    .onShown(() => { this.loadAll(); this.startTicker(); })
    .onHidden(() => { this.stopTicker(); })
  }
}
