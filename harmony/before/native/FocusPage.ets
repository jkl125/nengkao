import { AppStore } from '../common/AppStore';
import systemDateTime from '@ohos.systemDateTime';
import { CompanionView } from './CompanionView';
import { StudyApi, FocusCategory, FocusTask, FocusSession, FocusCurrent, FocusStats, FocusDayStat, FocusCategoryStat, CountdownExam } from '../common/StudyApi';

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
      const cd = await api.examCountdowns();
      if (gen !== AppStore.authGen) { return; }
      let pick: CountdownExam | undefined = undefined;
      for (let i = 0; i < cd.exams.length; i++) {
        if (cd.exams[i].current) { pick = cd.exams[i]; break; }
      }
      if (!pick && cd.exams.length > 0) { pick = cd.exams[0]; }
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

      const st = await api.focusStats();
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
    return Math.round(s / 60).toString() + ' 分钟';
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
    if (!c) { return '还没有设置考试日期'; }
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
    if (!this.stats) { return 2; }
    let max = 1;
    for (let i = 0; i < this.stats!.days.length; i++) {
      if (this.stats!.days[i].seconds > max) { max = this.stats!.days[i].seconds; }
    }
    const h = Math.round((seconds / max) * 64);
    return h > 2 ? h : 2;
  }

  private activeCategoryList(): FocusCategory[] {
    return this.categories.filter((c: FocusCategory) => !c.archived);
  }

  @Builder
  presetBtn(label: string, value: number) {
    Button(label).height(36).fontSize(12)
      .backgroundColor(this.minutes === value ? '#2F6BFF' : '#F3F6FF')
      .fontColor(this.minutes === value ? Color.White : '#2F416B')
      .onClick(() => { this.minutes = value; })
  }

  @Builder
  modeBtn(label: string, value: string) {
    Button(label).height(36).fontSize(12)
      .backgroundColor(this.mode === value ? '#2F6BFF' : '#F3F6FF')
      .fontColor(this.mode === value ? Color.White : '#2F416B')
      .onClick(() => { this.mode = value; })
  }

  @Builder
  colorBtn(c: string) {
    Button('').width(30).height(30).borderRadius(15)
      .backgroundColor(this.colorHex(c))
      .borderWidth(this.categoryColor === c ? 2 : 0)
      .borderColor('#FFFFFF')
      .onClick(() => { this.categoryColor = c; })
  }

  @Builder
  statRow(label: string, value: string) {
    Row() {
      Text(label).fontSize(12).fontColor('#748B7A').layoutWeight(1);
      Text(value).fontSize(13).fontWeight(FontWeight.Medium).fontColor('#173F31');
    }.width('100%').padding({ top: 4, bottom: 4 })
  }

  @Builder
  timerCard() {
    Column({ space: 10 }) {
      if (this.activeSession()) {
        Text(this.activeSession()!.task_title ? this.activeSession()!.task_title : '专注').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
        Row({ space: 8 }) {
          Text(this.activeSession()!.category_name).fontSize(11).fontColor(Color.White)
            .backgroundColor(this.colorHex(this.activeSession()!.category_color)).borderRadius(9).padding({ left: 7, right: 7, top: 2, bottom: 2 });
          Text(this.activeSession()!.mode === 'countdown' ? '倒计时' : '正计时').fontSize(11).fontColor('#748B7A');
          Text(this.activeSession()!.status === 'paused' ? '已暂停（不计时）' : '正在计时').fontSize(11).fontColor('#748B7A');
        }.width('100%')
        Text(this.clockText(this.displaySeconds(), this.tick)).fontSize(52).fontWeight(FontWeight.Bold).fontColor('#2F6BFF');
        Text(this.activeSession()!.mode === 'countdown' ? ('计划 ' + Math.round(this.activeSession()!.target_seconds / 60).toString() + ' 分钟 · 已专注 ' + this.minText(this.activeSession()!.actual_seconds)) : ('已专注 ' + this.minText(this.displaySeconds()))).fontSize(11).fontColor('#748B7A');
        if (this.settleError) {
          Row({ space: 6 }) {
            Text(this.settleError).fontSize(12).fontColor('#AF5B4A').layoutWeight(1);
            Button('重试同步').height(32).fontSize(11).onClick(() => { this.retrySettle(); });
          }.width('100%')
        }
        Row({ space: 8 }) {
          if (this.activeSession()!.status === 'paused') {
            Button('继续').height(38).fontSize(13).enabled(!this.busy).onClick(() => { this.resumeTimer(); })
          } else {
            Button('暂停').height(38).fontSize(13).enabled(!this.busy).onClick(() => { this.pauseTimer(); })
          }
          Button('结束本次专注').height(38).fontSize(13).enabled(!this.busy).backgroundColor('#AF5B4A').onClick(() => { this.finishTimer(); })
          Button('收起，稍后继续').height(38).fontSize(13).backgroundColor('#EEF4FF').fontColor('#2F416B').onClick(() => { this.timerCollapsed = true; })
        }.width('100%')
      } else {
        Text('准备开始一段专注').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
        Row({ space: 6 }) {
          this.modeBtn('倒计时', 'countdown')
          this.modeBtn('正计时', 'stopwatch')
        }.width('100%')
        if (this.mode === 'countdown') {
          Row({ space: 6 }) {
            this.presetBtn('5 分钟', 5)
            this.presetBtn('15 分钟', 15)
            this.presetBtn('25 分钟', 25)
            this.presetBtn('45 分钟', 45)
          }.width('100%')
          Row({ space: 6 }) {
            Text('自选').fontSize(12).fontColor('#748B7A');
            TextInput({ text: this.minutes.toString() }).type(InputType.Number).width(72).height(36)
              .onChange((v: string) => { const n = parseInt(v, 10); if (!isNaN(n) && n > 0 && n <= 600) { this.minutes = n; } });
            Text('分钟').fontSize(12).fontColor('#748B7A');
          }.width('100%')
        }
        Text('关联任务').fontSize(12).fontColor('#748B7A').width('100%');
        Scroll() {
          Row({ space: 6 }) {
            Button('不关联任务').height(32).fontSize(11)
              .backgroundColor(this.selectedTaskId === '' ? '#157F63' : '#EEF4FF')
              .fontColor(this.selectedTaskId === '' ? Color.White : '#2F416B')
              .onClick(() => { this.selectedTaskId = ''; })
            ForEach(this.activeTasks(), (t: FocusTask) => {
              Button(t.title + ' · ' + t.target_minutes.toString() + '′').height(32).fontSize(11)
                .backgroundColor(this.selectedTaskId === t.id ? '#157F63' : '#EEF4FF')
                .fontColor(this.selectedTaskId === t.id ? Color.White : '#2F416B')
                .onClick(() => { this.selectedTaskId = t.id; })
            }, (t: FocusTask) => t.id)
          }
        }.scrollable(ScrollDirection.Horizontal).scrollBar(BarState.Off).width('100%')
        Button('开始专注').height(44).fontSize(14).width('100%').enabled(!this.busy).onClick(() => { this.startTimer(); })
        Text('开始后会自动计时；暂停时不计入。离开后回来会接着上次的进度。正计时单次最长 4 小时，到时由服务端自动结束。').fontSize(11).fontColor('#748B7A').width('100%');
      }
      if (this.okMsg) {
        Text(this.okMsg).fontSize(12).fontColor('#1F7A4D').backgroundColor('#EAF7EF').borderRadius(8).padding(8).width('100%');
      }
      if (this.current && this.current.last_finished && !this.current.active) {
        Text('上次专注：' + this.current.last_finished.task_title + ' · 实际 ' + this.minText(this.current.last_finished.actual_seconds)).fontSize(11).fontColor('#748B7A').width('100%');
      }
    }.width('100%').padding(14).backgroundColor(Color.White).borderRadius(14).alignItems(HorizontalAlign.Start);
  }

  @Builder
  taskOverview() {
    Column({ space: 8 }) {
      Text('我的任务').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
      if (this.taskGroups().length === 0) {
        Text('还没有任务。可以在“管理任务与分类”里新建。').fontSize(12).fontColor('#748B7A').width('100%');
      }
      ForEach(this.taskGroups(), (g: FocusTaskGroup) => {
        Column({ space: 6 }) {
          Row({ space: 6 }) {
            Text(g.name).fontSize(11).fontColor(Color.White).backgroundColor(this.colorHex(g.color)).borderRadius(9).padding({ left: 8, right: 8, top: 2, bottom: 2 });
            Text(g.tasks.length.toString() + ' 项').fontSize(11).fontColor('#748B7A');
          }.width('100%')
          ForEach(g.tasks, (t: FocusTask) => {
            Column({ space: 3 }) {
              Row({ space: 8 }) {
                Text(t.title).fontSize(13).fontWeight(FontWeight.Medium).layoutWeight(1);
                Text(this.minText(t.today_seconds) + ' / ' + t.target_minutes.toString() + ' 分钟').fontSize(11).fontColor('#748B7A');
                Button('开始').height(30).fontSize(11).backgroundColor('#EEF4FF').fontColor('#2F416B').onClick(() => {
                  this.minutes = t.target_minutes > 0 ? t.target_minutes : 25;
                  this.selectedTaskId = t.id;
                  this.mode = 'countdown';
                  this.view = 'home';
                  this.startTimer();
                })
              }.width('100%')
              Progress({ value: this.progressPct(t), total: 100, type: ProgressType.Linear }).height(6)
            }.width('100%').padding({ top: 3, bottom: 3 })
          }, (t: FocusTask) => t.id)
        }.width('100%')
      }, (g: FocusTaskGroup) => g.name)
    }.width('100%').padding(14).backgroundColor(Color.White).borderRadius(14).alignItems(HorizontalAlign.Start);
  }

  @Builder
  weekNav() {
    Row({ space: 8 }) {
      Button('‹').height(34).fontSize(16).onClick(() => { this.shiftWeek(-7); })
      Text(this.stats ? this.stats!.week_start : '本周').fontSize(12).fontColor('#4B5B7A').layoutWeight(1).textAlign(TextAlign.Center)
      Button('›').height(34).fontSize(16).onClick(() => { this.shiftWeek(7); })
    }.width('100%')
  }

  @Builder
  taskCard() {
    Column({ space: 8 }) {
      Text('我的任务').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
      Row({ space: 6 }) {
        TextInput({ placeholder: '任务名称，例如：导数专项', text: this.taskTitle }).layoutWeight(1).height(38).onChange((v: string) => { this.taskTitle = v; });
        TextInput({ text: this.taskMinutes }).type(InputType.Number).width(56).height(38).onChange((v: string) => { this.taskMinutes = v; });
        Text('分钟').fontSize(11).fontColor('#748B7A');
      }.width('100%')
      Scroll() {
        Row({ space: 6 }) {
          Button('无分类').height(30).fontSize(11)
            .backgroundColor(this.selectedCategoryId === '' ? '#2F6BFF' : '#F3F6FF')
            .fontColor(this.selectedCategoryId === '' ? Color.White : '#2F416B')
            .onClick(() => { this.selectedCategoryId = ''; })
          ForEach(this.activeCategoryList(), (c: FocusCategory) => {
            Button(c.name).height(30).fontSize(11)
              .backgroundColor(this.selectedCategoryId === c.id ? this.colorHex(c.color) : '#F3F6FF')
              .fontColor(this.selectedCategoryId === c.id ? Color.White : '#2F416B')
              .onClick(() => { this.selectedCategoryId = c.id; })
          }, (c: FocusCategory) => c.id)
        }
      }.scrollable(ScrollDirection.Horizontal).scrollBar(BarState.Off).width('100%')
      Button('创建任务').height(38).fontSize(12).enabled(!this.busy).onClick(() => { this.createTask(); })
      if (this.activeTasks().length === 0) {
        Text('还没有任务。新建任务后，可关联到一次专注。').fontSize(12).fontColor('#748B7A').width('100%');
      }
      ForEach(this.activeTasks(), (t: FocusTask) => {
        Row({ space: 8 }) {
          Column({ space: 2 }) {
            Text(t.title).fontSize(13).fontWeight(FontWeight.Medium).fontColor('#173F31').width('100%');
            Text((t.category_name ? t.category_name : '无分类') + ' · 目标 ' + t.target_minutes.toString() + ' 分钟').fontSize(11).fontColor('#748B7A').width('100%');
          }.layoutWeight(1).alignItems(HorizontalAlign.Start)
          Text('完成').fontSize(12).fontColor('#157F63').onClick(() => { this.setTaskStatus(t.id, 'completed'); });
          Text('归档').fontSize(12).fontColor('#AF5B4A').onClick(() => { this.setTaskStatus(t.id, 'archived'); });
        }.width('100%').padding({ top: 6, bottom: 6 }).border({ width: { bottom: 1 }, color: '#EDF2F8' })
      }, (t: FocusTask) => t.id)
    }.width('100%').padding(14).backgroundColor(Color.White).borderRadius(14).alignItems(HorizontalAlign.Start);
  }

  @Builder
  categoryCard() {
    Column({ space: 8 }) {
      Text('分类').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
      Row({ space: 6 }) {
        TextInput({ placeholder: '分类名称', text: this.categoryName }).layoutWeight(1).height(38).onChange((v: string) => { this.categoryName = v; });
        this.colorBtn('blue')
        this.colorBtn('pink')
        this.colorBtn('purple')
        this.colorBtn('green')
      }.width('100%')
      Button('创建分类').height(38).fontSize(12).enabled(!this.busy).onClick(() => { this.createCategory(); })
      if (this.activeCategoryList().length === 0) {
        Text('还没有分类。分类用于区分不同科目的专注记录，归档后历史仍保留。').fontSize(12).fontColor('#748B7A').width('100%');
      }
      Scroll() {
        Row({ space: 6 }) {
          ForEach(this.activeCategoryList(), (c: FocusCategory) => {
            Row({ space: 4 }) {
              Text(c.name + ' ' + c.task_count.toString()).fontSize(11).fontColor(Color.White)
                .backgroundColor(this.colorHex(c.color)).borderRadius(9).padding({ left: 8, right: 4, top: 3, bottom: 3 });
              Text('×').fontSize(12).fontColor('#AF5B4A').onClick(() => { this.archiveCategory(c.id); });
            }
          }, (c: FocusCategory) => c.id)
        }
      }.scrollable(ScrollDirection.Horizontal).scrollBar(BarState.Off).width('100%')
    }.width('100%').padding(14).backgroundColor(Color.White).borderRadius(14).alignItems(HorizontalAlign.Start);
  }

  @Builder
  statsCard() {
    Column({ space: 8 }) {
      Text('专注统计').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
      Text('按北京时间周分组；实际专注秒数、计划预计分钟、学习作答题数分开统计。').fontSize(11).fontColor('#748B7A').width('100%');
      this.weekNav()
      if (this.stats) {
        this.statRow('今日专注', this.minText(this.stats!.today_seconds) + ' · ' + this.stats!.today_sessions.toString() + ' 次')
        this.statRow('本周专注', this.minText(this.stats!.week_seconds) + ' · ' + this.stats!.week_sessions.toString() + ' 次')
        this.statRow('计划预计', this.stats!.planned_minutes.toString() + ' 分钟（非实际时长）')
        this.statRow('任务', this.stats!.tasks.active.toString() + ' 个进行中 · 完成 ' + this.stats!.tasks.completed.toString() + ' · 归档 ' + this.stats!.tasks.archived.toString())
        Text('本周每日').fontSize(12).fontWeight(FontWeight.Medium).width('100%');
        Row({ space: 4 }) {
          ForEach(this.stats!.days, (d: FocusDayStat) => {
            Column({ space: 2 }) {
              Column().height(this.barHeight(d.seconds)).width(16).backgroundColor('#2F6BFF').borderRadius(4);
              Text(d.date.substring(5)).fontSize(8).fontColor('#748B7A');
            }.layoutWeight(1).justifyContent(FlexAlign.End)
          }, (d: FocusDayStat) => d.date)
        }.width('100%').height(100).alignItems(VerticalAlign.Bottom)
        if (this.stats!.week_seconds === 0) {
          Text('本周还没有专注记录。开始一次专注后会显示真实数据。').fontSize(12).fontColor('#748B7A').width('100%');
        }
        if (this.stats!.categories.length > 0) {
          Text('分类分布').fontSize(12).fontWeight(FontWeight.Medium).width('100%');
          ForEach(this.stats!.categories, (c: FocusCategoryStat) => {
            Row({ space: 6 }) {
              Column().width(10).height(10).borderRadius(5).backgroundColor(this.colorHex(c.color));
              Text(c.name).fontSize(12).layoutWeight(1);
              Text(this.minText(c.seconds) + ' · ' + c.sessions.toString() + ' 次').fontSize(11).fontColor('#748B7A');
            }.width('100%')
          }, (c: FocusCategoryStat) => c.name)
        }
        if (this.stats!.sessions.length > 0) {
          Text('会话明细').fontSize(12).fontWeight(FontWeight.Medium).width('100%');
          ForEach(this.stats!.sessions.slice(0, 8), (s: FocusSession) => {
            Row({ space: 6 }) {
              Text((s.task_title ? s.task_title : '专注') + ' · ' + s.category_name).fontSize(12).layoutWeight(1);
              Text(this.minText(s.actual_seconds)).fontSize(12).fontColor('#157F63');
              Text('计划 ' + Math.round(s.target_seconds / 60).toString() + '′').fontSize(11).fontColor('#748B7A');
            }.width('100%')
          }, (s: FocusSession) => s.id)
        }
      } else {
        Text('正在加载专注统计…').fontSize(12).fontColor('#748B7A').width('100%');
      }
    }.width('100%').padding(14).backgroundColor(Color.White).borderRadius(14).alignItems(HorizontalAlign.Start);
  }

  build() {
    NavDestination() {
      Stack({ alignContent: Alignment.BottomEnd }) {
        Column() {
        Row({ space: 10 }) {
          Button('← 返回').fontSize(13).height(38).onClick(() => { this.stack.pop(); })
          Text('专注').fontSize(18).fontWeight(FontWeight.Bold).layoutWeight(1);
          Button('刷新').fontSize(12).height(36).onClick(() => { this.loadAll(); })
        }.width('100%').padding({ left: 12, right: 12, top: 10, bottom: 8 })
        if (this.msg) {
          Text(this.msg).fontSize(12).fontColor('#AF5B4A').padding({ left: 12, right: 12 });
        }
        Scroll() {
          Column({ space: 12 }) {
            if (this.activeSession() && !this.timerCollapsed) {
              this.timerCard()
            } else if (this.view === 'stats') {
              Row({ space: 8 }) {
                Button('← 返回专注').height(36).fontSize(12).onClick(() => { this.view = 'home'; })
                Text('专注统计').fontSize(17).fontWeight(FontWeight.Bold).layoutWeight(1);
              }.width('100%')
              this.statsCard()
            } else if (this.view === 'manage') {
              Row({ space: 8 }) {
                Button('← 返回专注').height(36).fontSize(12).onClick(() => { this.view = 'home'; })
                Text('管理任务与分类').fontSize(17).fontWeight(FontWeight.Bold).layoutWeight(1);
              }.width('100%')
              this.taskCard()
              this.categoryCard()
            } else {
              Column({ space: 4 }) {
                Text('考试倒计时').fontSize(11).fontColor('#6A7CAE').fontWeight(FontWeight.Bold).width('100%');
                Text(this.countdownText()).fontSize(16).fontColor('#2C3A5C').width('100%');
                if (this.countdown) {
                  Text(this.countdown!.exam_date ? ('考试日期：' + this.countdown!.exam_date) : '在“资料/课程”的考试设置里补充日期').fontSize(11).fontColor('#7B88A8').width('100%');
                }
              }.width('100%').padding(14).backgroundColor('#EEF4FF').borderRadius(14).alignItems(HorizontalAlign.Start)
              this.timerCard()
              this.taskOverview()
              Row({ space: 8 }) {
                Button('管理任务与分类').height(40).layoutWeight(1).backgroundColor('#EEF4FF').fontColor('#2F416B').onClick(() => { this.view = 'manage'; })
                Button('专注统计').height(40).layoutWeight(1).onClick(() => { this.view = 'stats'; this.loadStats(); })
              }.width('100%')
            }
          }.width('100%').padding({ left: 12, right: 12, bottom: 24 })
        }.layoutWeight(1).scrollBar(BarState.Off)
      }.width('100%').height('100%').backgroundColor('#F3F6F4')
        CompanionView()
      }.width('100%').height('100%')
    }
    .hideTitleBar(true)
    .onShown(() => { this.loadAll(); this.startTicker(); })
    .onHidden(() => { this.stopTicker(); })
  }
}