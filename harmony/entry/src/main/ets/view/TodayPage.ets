import { UiTheme } from './UiTheme';
import { AppStore, StudyParam, ExamEditParam, makeEmpty } from '../common/AppStore';
import { StudyApi, Exam, Task, CountdownExam } from '../common/StudyApi';

@Component
export struct TodayPage {
  stack: NavPathStack = new NavPathStack();
  @State identity: string = '访客';
  @State connected: boolean = false;
  @State exams: Exam[] = [];
  @State examId: string = '';
  @State tasks: Task[] = [];
  @State minutes: number = 0;
  @State budget: number = 0;
  @State countdown: CountdownExam | undefined = undefined;
  @State msg: string = '';
  @State busy: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private initialized: boolean = false;

  onAuthChange(): void {
    this.initialized = false;
    this.resetData();
    this.load();
  }

  aboutToAppear(): void {
    this.load();
  }

  private resetData(): void {
    this.exams = [];
    this.tasks = [];
    this.minutes = 0;
    this.budget = 0;
    this.examId = '';
    this.countdown = undefined;
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async load(): Promise<void> {
    this.identity = AppStore.identity;
    const api = this.api();
    if (!api) {
      this.connected = false;
      this.resetData();
      return;
    }
    const gen = AppStore.authGen;
    this.busy = true;
    try {
      const ex = await api.exams();
      if (gen !== AppStore.authGen) {
        return;
      }
      this.exams = ex.exams;
      const cd = await api.examCountdowns();
      if (gen !== AppStore.authGen) {
        return;
      }
      let pick: CountdownExam | undefined = undefined;
      for (let i = 0; i < cd.exams.length; i++) {
        if (cd.exams[i].id === (ex.current_exam_id ? ex.current_exam_id : this.examId)) { pick = cd.exams[i]; break; }
      }

      this.countdown = pick;
      if (!this.initialized) {
        this.examId = ex.current_exam_id ? ex.current_exam_id : (this.exams.length > 0 ? this.exams[0].id : '');
        this.initialized = true;
      }
      if (!this.examId || this.exams.length === 0) {
        this.tasks = [];
        this.minutes = 0;
        this.budget = 0;
      } else {
        const p = await api.plan(this.examId);
        if (gen !== AppStore.authGen) {
          return;
        }
        this.tasks = p.plan.fitted;
        this.minutes = p.plan.total;
        this.budget = p.plan.budget;
      }
      this.connected = true;
      this.msg = '';
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
        this.connected = AppStore.api !== undefined;
      }
    } finally {
      if (gen === AppStore.authGen) {
        this.busy = false;
      }
    }
  }

  // 显式调用既有 select 接口，再按新当前考试拉取统一计划；不再被 current 覆盖。
  private async chooseExam(index: number): Promise<void> {
    const api = this.api();
    if (!api || index < 0 || index >= this.exams.length) {
      return;
    }
    const eid = this.exams[index].id;
    this.examId = eid;
    this.busy = true;
    this.msg = '';
    const gen = AppStore.authGen;
    try {
      await api.selectExam(eid);
      if (gen !== AppStore.authGen) {
        return;
      }
      const cd = await api.examCountdowns();
      if (gen !== AppStore.authGen) { return; }
      this.countdown = undefined;
      for (let i = 0; i < cd.exams.length; i++) { if (cd.exams[i].id === eid) { this.countdown = cd.exams[i]; break; } }
      const p = await api.plan(eid);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.tasks = p.plan.fitted;
      this.minutes = p.plan.total;
      this.budget = p.plan.budget;
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      if (gen === AppStore.authGen) {
        this.busy = false;
      }
    }
  }

  private countdownText(): string {
    const c = this.countdown;
    if (!c) {
      for (let i = 0; i < this.exams.length; i++) {
        if (this.exams[i].id === this.examId) { return this.exams[i].name + ' · 未设置日期'; }
      }
      return '还没有设置考试日期';
    }
    if (c.status === 'upcoming' && c.days !== null) { return c.days.toString() + ' 天后 · ' + c.name; }
    if (c.status === 'today') { return '今天考试 · ' + c.name; }
    if (c.status === 'ended') { return c.name + ' · 已结束'; }
    if (c.status === 'no_date') { return c.name + ' · 未设置日期'; }
    return c.name;
  }

  private examOptions(): SelectOption[] {
    const out: SelectOption[] = [];
    for (let i = 0; i < this.exams.length; i++) {
      const o: SelectOption = { value: this.exams[i].name };
      out.push(o);
    }
    return out;
  }

  private examIndex(): number {
    for (let i = 0; i < this.exams.length; i++) {
      if (this.exams[i].id === this.examId) {
        return i;
      }
    }
    return 0;
  }

  private openTask(t: Task): void {
    const p: StudyParam = { materialId: t.materialId, nodeId: t.nodeId, tab: 'practice', source: 'today' };
    this.stack.pushPathByName('study', p);
  }

  build() {
    Scroll() {
      Column({ space: 24 }) {
        Row() {
          Column({ space: 6 }) {
            Text('今天，先学一点。').fontSize(25).lineHeight(33).fontWeight(FontWeight.Bold).fontColor('#26344B');
            Text('跟着自己的节奏，完成眼前这一项。').fontSize(14).lineHeight(21).fontColor(UiTheme.muted);
          }.alignItems(HorizontalAlign.Start).layoutWeight(1)
          Button('刷新', { type: ButtonType.Normal }).borderRadius(8).height(44).fontSize(13).fontColor('#45659A').backgroundColor(Color.Transparent).enabled(!this.busy).onClick(() => { this.load(); });
        }.width('100%').padding(16).backgroundColor(UiTheme.header('today')).borderRadius(12).alignItems(VerticalAlign.Top)
        Column({ space: 8 }) {
          Text(this.countdownText()).fontSize(15).fontColor('#3E5183').width('100%');
          if (this.connected && this.exams.length > 0) {
            Row({ space: 8 }) {
              Select(this.examOptions()).selected(this.examIndex()).value(this.exams[this.examIndex()].name).font({size:14}).height(44).borderRadius(8).backgroundColor('#F1F4F8').onSelect((index: number) => { this.chooseExam(index); }).layoutWeight(1);
              Button('设置', { type: ButtonType.Normal }).borderRadius(8).height(44).fontSize(13).backgroundColor(Color.Transparent).fontColor('#45659A').enabled(!!this.examId).onClick(() => { this.pushExamSettings(); });
            }.width('100%')
          }
        }.padding(16).width('100%').backgroundColor(Color.White).borderRadius(12).alignItems(HorizontalAlign.Start)
        if (!this.connected) {
          Text('还没有连接服务，请到“我的”登录，或继续使用访客模式。').fontSize(15).fontColor(UiTheme.muted).padding(20).width('100%');
        } else {
          Row() {
            Text('今日安排').fontSize(19).fontWeight(FontWeight.Bold).layoutWeight(1);
            Text(this.minutes + ' / ' + this.budget + ' 分钟 · 预计').fontColor(UiTheme.muted).fontSize(13);
          }.width('100%')
          if (this.tasks.length === 0) {
            Text('还没有今日任务。导入资料并纳入当前考试，就可以开始安排。').fontSize(15).fontColor(UiTheme.muted).padding({top:16,bottom:16}).width('100%');
          }
          Column({ space: 4 }) {
          ForEach(this.tasks, (t: Task) => {
            Row({ space: 16 }) {
              Column({ space: 8 }) {
                Text(t.pointName ? t.pointName : t.title).fontSize(16).fontWeight(FontWeight.Medium).fontColor('#34465E');
                Text(t.minutes + ' 分钟 · ' + (t.review ? '到期复习' : '专项练习')).fontSize(13).fontColor('#566C7A');
              }.alignItems(HorizontalAlign.Start).layoutWeight(1)
              Button('开始', { type: ButtonType.Normal }).borderRadius(8).fontSize(14).height(44).backgroundColor(Color.Transparent).fontColor('#365FC1').enabled(!this.busy && t.available).onClick(() => { this.openTask(t); });
            }.padding({left:16,right:8,top:18,bottom:18}).width('100%').backgroundColor(this.tasks[0].key === t.key ? '#E2F0E9' : Color.Transparent).borderRadius(10)
          }, (t: Task) => t.key)
          }.width('100%')
          Row({ space: 12 }) {
            Column({space:6}) {
              Text('留一段专注时间').fontSize(17).fontWeight(FontWeight.Medium).fontColor('#354976');
              Text('一次只做一件事').fontSize(13).fontColor('#53658D');
            }.alignItems(HorizontalAlign.Start).layoutWeight(1)
            Button('专注一下', { type: ButtonType.Normal }).height(46).borderRadius(9).fontSize(14).padding({left:16,right:16}).fontColor(Color.White).backgroundColor(UiTheme.action).onClick(() => { this.pushFocus(); });
          }.width('100%').padding({left:16,right:16,top:18,bottom:18}).backgroundColor(UiTheme.surface).borderRadius(12)
          Button('学习记录 / 专注统计', { type: ButtonType.Normal }).height(48).width('100%').borderRadius(8).fontSize(15).fontColor('#45659A').backgroundColor(Color.Transparent).onClick(() => { this.pushRecords(); });
        }
        if (this.msg) { Text(this.msg).fontSize(13).fontColor('#A45245').width('100%'); }
      }.width('100%').padding({left:20,right:20,top:20,bottom:32}).alignItems(HorizontalAlign.Start)
    }.width('100%').height('100%').backgroundColor(UiTheme.page('today')).scrollBar(BarState.Off).align(Alignment.Top)
  }

  private pushRecords(): void {
    this.stack.pushPathByName('records', makeEmpty('today'));
  }

  private pushFocus(): void {
    this.stack.pushPathByName('focus', makeEmpty('today'));
  }

  private pushExamSettings(): void {
    const p: ExamEditParam = { examId: this.examId, from: 'today' };
    this.stack.pushPathByName('createExam', p);
  }
}