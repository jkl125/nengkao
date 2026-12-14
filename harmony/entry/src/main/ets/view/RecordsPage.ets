import { AppStore, StudyParam, makeEmpty } from '../common/AppStore';
import { StudyApi, LearningRecords, LearningDay, LearningNode, EndSummary, NextTask, NoteVM } from '../common/StudyApi';
import { UiTheme } from './UiTheme';

interface RecordsCountRowArgs { label: string; detail: string; }
interface RecordsTabArgs { label: string; index: number; }
interface RecordsKindArgs { label: string; kind: string; }

// onShown 单入口读取；请求序列、身份代次与页面生命周期共同拦截迟到响应。
@Component
export struct RecordsPage {
  stack: NavPathStack = new NavPathStack();
  @State tab: number = 0;
  @State records: LearningRecords | undefined = undefined;
  @State summary: EndSummary | undefined = undefined;
  @State summaryState: string = 'unknown';
  @State selectedDate: string = '';
  @State evidenceExpanded: boolean = false;
  @State daysExpanded: boolean = false;
  @State recordsLoading: boolean = false;
  @State recordsError: string = '';
  @State ending: boolean = false;
  @State actionMessage: string = '';
  @State actionFailed: boolean = false;
  @State notes: NoteVM[] = [];
  @State notesLoading: boolean = false;
  @State notesError: string = '';
  @State noteBusy: boolean = false;
  @State noteMessage: string = '';
  @State noteActionFailed: boolean = false;
  @State q: string = '';
  @State kind: string = '';
  @State editId: string = '';
  @State editBody: string = '';
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private disposed: boolean = false;
  private visible: boolean = false;
  private recordSeq: number = 0;
  private noteSeq: number = 0;
  private finishSeq: number = 0;
  private noteWriteSeq: number = 0;
  private noteQueryKey: string = '';

  aboutToAppear(): void { this.disposed = false; }
  aboutToDisappear(): void {
    this.disposed = true;
    this.visible = false;
    this.invalidateReads();
    this.finishSeq++;
    this.noteWriteSeq++;
  }

  private invalidateReads(): void {
    this.recordSeq++;
    this.noteSeq++;
    this.recordsLoading = false;
    this.notesLoading = false;
  }

  onAuthChange(): void {
    this.invalidateReads();
    this.finishSeq++;
    this.noteWriteSeq++;
    this.records = undefined;
    this.summary = undefined;
    this.summaryState = 'unknown';
    this.notes = [];
    this.selectedDate = '';
    this.editId = '';
    this.editBody = '';
    this.q = '';
    this.kind = '';
    this.actionMessage = '';
    this.noteMessage = '';
    this.noteActionFailed = false;
    this.recordsError = '';
    this.notesError = '';
    this.ending = false;
    this.noteBusy = false;
    this.evidenceExpanded = false;
    this.daysExpanded = false;
    if (this.visible && !this.disposed) { this.refresh(); }
  }

  private valid(gen: number): boolean { return !this.disposed && gen === AppStore.authGen; }
  private api(): StudyApi | undefined { return AppStore.ensureApi(); }
  private refresh(): void {
    this.loadRecords();
    if (this.tab === 1) { this.loadNotes(); }
  }
  private changeTab(index: number): void {
    if (this.tab === index) { return; }
    this.tab = index;
    if (index === 1) { this.loadNotes(); }
  }

  private async loadRecords(): Promise<void> {
    if (this.disposed || !this.visible || this.recordsLoading || this.ending) { return; }
    const api = this.api();
    if (!api) { this.recordsError = '还没有连接服务，请到“我的”检查连接。'; return; }
    const gen = AppStore.authGen;
    const seq = ++this.recordSeq;
    this.recordsLoading = true;
    this.recordsError = '';
    try {
      const r = await api.records(7);
      if (!this.valid(gen) || !this.visible || seq !== this.recordSeq || this.ending) { return; }
      this.records = r;
      this.summary = r.latest_summary ? r.latest_summary : undefined;
      this.summaryState = r.summary_state === 'open' || r.summary_state === 'ended' || r.summary_state === 'none'
        ? r.summary_state : 'unknown';
      if (!r.days.some((d: LearningDay): boolean => d.date === this.selectedDate)) {
        this.selectedDate = r.today_date ? r.today_date : (r.days.length > 0 ? r.days[r.days.length - 1].date : '');
      }
    } catch (e) {
      if (this.valid(gen) && this.visible && seq === this.recordSeq) { this.recordsError = (e as Error).message; }
    } finally {
      if (this.valid(gen) && seq === this.recordSeq) { this.recordsLoading = false; }
    }
  }

  private async loadNotes(): Promise<void> {
    if (this.disposed || !this.visible || this.noteBusy) { return; }
    const queryKey = this.q + '\n' + this.kind;
    if (this.notesLoading && this.noteQueryKey === queryKey) { return; }
    const api = this.api();
    if (!api) { this.notesError = '还没有连接服务，请到“我的”检查连接。'; return; }
    const gen = AppStore.authGen;
    const seq = ++this.noteSeq;
    this.noteQueryKey = queryKey;
    this.notesLoading = true;
    this.notesError = '';
    try {
      const r = await api.listNotes(this.q, this.kind);
      if (!this.valid(gen) || !this.visible || seq !== this.noteSeq) { return; }
      this.notes = r.notes;
    } catch (e) {
      if (this.valid(gen) && this.visible && seq === this.noteSeq) { this.notesError = (e as Error).message; }
    } finally {
      if (this.valid(gen) && seq === this.noteSeq) { this.notesLoading = false; }
    }
  }

  private async finish(): Promise<void> {
    if (this.ending || this.summaryState !== 'open' || this.recordsError !== '') { return; }
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    const seq = ++this.finishSeq;
    this.recordSeq++;
    this.recordsLoading = false;
    this.ending = true;
    this.actionMessage = '';
    this.actionFailed = false;
    try {
      const s = await api.endSession();
      if (!this.valid(gen) || seq !== this.finishSeq) { return; }
      this.summary = s;
      this.summaryState = s.summary_state === 'ended' || s.ended_at ? 'ended' : 'unknown';
      this.actionMessage = s.already_ended ? '这次学习已结束，下面是已有小结。' : '本次小结已保存，重新进入仍可查看。';
    } catch (e) {
      if (this.valid(gen) && seq === this.finishSeq) {
        this.actionMessage = (e as Error).message;
        this.actionFailed = true;
      }
    } finally {
      if (this.valid(gen) && seq === this.finishSeq) {
        this.ending = false;
        if (this.visible) { await this.loadRecords(); }
      }
    }
  }

  private openNode(mid: string, nid: string, page: number): void {
    const p: StudyParam = { materialId: mid, nodeId: nid, pageNo: page, tab: 'practice', source: 'records' };
    this.stack.pushPathByName('study', p);
  }
  private openNote(n: NoteVM): void {
    if (n.source_available === false || this.noteBusy) { return; }
    const p: StudyParam = { materialId: n.material_id, nodeId: n.node_id, pageNo: n.page_no ? n.page_no : 1, tab: 'notes', source: 'records' };
    this.stack.pushPathByName('study', p);
  }
  private edit(n: NoteVM): void { this.editId = n.id; this.editBody = n.body; this.noteMessage = ''; }

  private async saveEdit(n: NoteVM): Promise<void> {
    if (this.noteBusy) { return; }
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    const seq = ++this.noteWriteSeq;
    const id = this.editId;
    const body = this.editBody;
    this.noteSeq++;
    this.notesLoading = false;
    this.noteBusy = true;
    this.notesError = '';
    this.noteMessage = '';
    this.noteActionFailed = false;
    try {
      await api.updateNote(id, body, n.quote, n.page_no);
      if (!this.valid(gen) || seq !== this.noteWriteSeq) { return; }
      this.editId = '';
      this.editBody = '';
      this.noteMessage = '笔记已更新';
    } catch (e) {
      if (this.valid(gen) && seq === this.noteWriteSeq) { this.noteMessage = (e as Error).message; this.noteActionFailed = true; }
    } finally {
      if (this.valid(gen) && seq === this.noteWriteSeq) {
        this.noteBusy = false;
        if (this.visible) { await this.loadNotes(); }
      }
    }
  }

  private async removeNote(id: string): Promise<void> {
    if (this.noteBusy) { return; }
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    const seq = ++this.noteWriteSeq;
    this.noteSeq++;
    this.notesLoading = false;
    this.noteBusy = true;
    this.notesError = '';
    this.noteMessage = '';
    this.noteActionFailed = false;
    try {
      await api.deleteNote(id);
      if (!this.valid(gen) || seq !== this.noteWriteSeq) { return; }
      if (this.editId === id) { this.editId = ''; this.editBody = ''; }
      this.noteMessage = '已删除这条记录';
    } catch (e) {
      if (this.valid(gen) && seq === this.noteWriteSeq) { this.noteMessage = (e as Error).message; this.noteActionFailed = true; }
    } finally {
      if (this.valid(gen) && seq === this.noteWriteSeq) {
        this.noteBusy = false;
        if (this.visible) { await this.loadNotes(); }
      }
    }
  }

  private dayOptions(): SelectOption[] {
    const out: SelectOption[] = [];
    if (this.records) {
      for (let i = 0; i < this.records.days.length; i++) { out.push({ value: this.records.days[i].date }); }
    }
    return out;
  }
  private selectedDayIndex(): number {
    if (!this.records) { return -1; }
    return this.records.days.findIndex((d: LearningDay): boolean => d.date === this.selectedDate);
  }
  private selectedDay(): LearningDay | undefined {
    return this.records ? this.records.days.find((d: LearningDay): boolean => d.date === this.selectedDate) : undefined;
  }
  private selectDay(index: number): void {
    if (this.records && index >= 0 && index < this.records.days.length) { this.selectedDate = this.records.days[index].date; }
  }
  private barHeight(count: number): number {
    if (!this.records || count <= 0) { return 0; }
    let maximum = 1;
    for (let i = 0; i < this.records.days.length; i++) { maximum = Math.max(maximum, this.records.days[i].questions); }
    return count / maximum * 72;
  }
  private shortDate(date: string): string { return date.length >= 10 ? date.substring(5).replace('-', '/') : date; }
  private rangeText(): string {
    if (!this.records || !this.records.range_start || !this.records.range_end) { return '日期以逐日记录为准'; }
    return this.records.range_start + ' — ' + this.records.range_end;
  }
  private beijingTime(iso: string | null | undefined): string {
    if (!iso) { return '时间未记录'; }
    const zoned = iso.endsWith('Z') || iso.indexOf('+') > 9 || iso.lastIndexOf('-') > 9 ? iso : iso + 'Z';
    const millis = Date.parse(zoned);
    if (!Number.isFinite(millis)) { return '时间未记录'; }
    const d = new Date(millis + 8 * 60 * 60 * 1000);
    return (d.getUTCMonth() + 1).toString().padStart(2, '0') + '/' + d.getUTCDate().toString().padStart(2, '0') + ' '
      + d.getUTCHours().toString().padStart(2, '0') + ':' + d.getUTCMinutes().toString().padStart(2, '0');
  }
  private summaryHeading(): string {
    if (this.summaryState === 'open') { return '本次学习 · 进行中'; }
    if (this.summaryState === 'ended') { return '最近一次学习小结'; }
    return '本次学习';
  }
  private canShowPlan(): boolean {
    return this.summaryState === 'open' || (this.summaryState === 'ended' && this.summary !== undefined && this.summary.snapshot_available === true);
  }
  private nextTasks(): NextTask[] {
    return this.canShowPlan() && this.summary && this.summary.next_tasks ? this.summary.next_tasks.slice(0, 3) : [];
  }

  @Builder
  tabButton($$: RecordsTabArgs) {
    Column() {
      Button($$.label, { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).width('100%').fontSize(15)
        .fontWeight(this.tab === $$.index ? FontWeight.Medium : FontWeight.Normal).fontColor(this.tab === $$.index ? UiTheme.ink : UiTheme.muted)
        .backgroundColor(Color.Transparent).onClick(() => { this.changeTab($$.index); })
      Row().width(this.tab === $$.index ? 24 : 0).height(2).backgroundColor(UiTheme.action)
    }.layoutWeight(1)
  }
  @Builder
  countRow($$: RecordsCountRowArgs) {
    Row({ space: 12 }) {
      Text($$.label).fontSize(13).fontColor(UiTheme.muted).layoutWeight(1);
      Text($$.detail).fontSize(14).fontColor(UiTheme.ink).textAlign(TextAlign.End).layoutWeight(1);
    }.width('100%').padding({ top: 7, bottom: 7 }).alignItems(VerticalAlign.Top)
  }
  @Builder
  kindButton($$: RecordsKindArgs) {
    Button($$.label, { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).layoutWeight(1).fontSize(14)
      .fontWeight(this.kind === $$.kind ? FontWeight.Medium : FontWeight.Normal)
      .backgroundColor(Color.Transparent).fontColor(this.kind === $$.kind ? UiTheme.action : UiTheme.muted)
      .onClick(() => { this.kind = $$.kind; this.loadNotes(); })
  }

  @Builder
  todayView() {
    if (this.records) {
      Column({ space: 10 }) {
        Text((this.records!.today_date ? this.records!.today_date : '今天') + ' · 今日练习').fontSize(16).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
        Row({ space: 16 }) {
          Column({ space: 4 }) {
            Text('练习不同题目').fontSize(13).fontColor(UiTheme.muted);
            Text(this.records!.today.questions.toString() + ' 道').fontSize(27).fontWeight(FontWeight.Bold).fontColor(UiTheme.ink);
          }.layoutWeight(1).alignItems(HorizontalAlign.Start)
          Column({ space: 4 }) {
            Text('独立答对过').fontSize(13).fontColor(UiTheme.muted);
            Text(this.records!.today.independent_correct.toString() + ' 道').fontSize(23).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink);
          }.layoutWeight(1).alignItems(HorizontalAlign.Start)
        }.width('100%')
        Text('独立作答 ' + this.records!.today.independent_questions + ' 道 · 全部作答 ' + this.records!.today.attempts + ' 次').fontSize(13).fontColor(UiTheme.muted).width('100%');
        if (this.records!.today.attempts === 0) {
          Text('今天还没有作答记录。完成一次练习后会显示真实记录。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
        } else if (this.records!.today.independent_questions === 0) {
          Text('目前还没有独立作答证据；提示与重做记录会单独保留。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
        }
      }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start)
    }
  }

  @Builder
  trendView() {
    if (this.records) {
      Column({ space: 10 }) {
        Text('近 7 日练习').fontSize(18).fontWeight(FontWeight.Bold).fontColor(UiTheme.ink).width('100%');
        Text(this.rangeText()).fontSize(12).fontColor(UiTheme.muted).width('100%');
        if (this.records!.period) {
          Text('期间练习 ' + this.records!.period!.questions + ' 道 · 独立答对过 ' + this.records!.period!.independent_correct + ' 道')
            .fontSize(14).lineHeight(21).fontColor(UiTheme.ink).width('100%').id('records-period');
        } else {
          Text('整段聚合暂不可用；不累加每日去重题数。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
        }
        Text('浅蓝为练习题数，深蓝为其中独立答对过的题数').fontSize(12).fontColor(UiTheme.muted).width('100%');
        if (this.records!.days.length > 0) {
          Row({ space: 2 }) {
            ForEach(this.records!.days, (d: LearningDay) => {
              Column({ space: 5 }) {
                Text(d.questions.toString()).fontSize(12).fontColor(UiTheme.ink).textAlign(TextAlign.Center).width('100%');
                Stack({ alignContent: Alignment.Bottom }) {
                  Column().height(this.barHeight(d.questions)).width(16).backgroundColor('#CBDEF6').borderRadius(3)
                  Column().height(this.barHeight(d.independent_correct)).width(16).backgroundColor(UiTheme.action).borderRadius(3)
                }.height(72)
                Text(this.shortDate(d.date)).fontSize(12).fontColor(UiTheme.muted).textAlign(TextAlign.Center).width('100%');
              }.layoutWeight(1).height(114).justifyContent(FlexAlign.End).borderRadius(8)
                .backgroundColor(this.selectedDate === d.date ? '#EDF4FC' : Color.Transparent)
                .onClick(() => { this.selectedDate = d.date; })
                .accessibilityText(d.date + '，练习 ' + d.questions + ' 道，其中独立答对过 ' + d.independent_correct + ' 道')
            }, (d: LearningDay): string => d.date + ':' + d.questions.toString() + ':' + d.independent_correct.toString())
          }.height(114).width('100%').alignItems(VerticalAlign.Bottom).id('records-chart')
          Row({ space: 8 }) {
            Text('查看某日').fontSize(13).fontColor(UiTheme.muted);
            Select(this.dayOptions()).selected(this.selectedDayIndex()).value(this.selectedDate).height(44).fontColor(UiTheme.ink).layoutWeight(1)
              .id('records-day-select').onSelect((index: number) => { this.selectDay(index); });
          }.width('100%')
          if (this.selectedDay()) {
            Text(this.selectedDate + ' · 作答 ' + this.selectedDay()!.attempts + ' 次 · 独立答对过 ' + this.selectedDay()!.independent_correct + ' / ' + this.selectedDay()!.questions + ' 道')
              .fontSize(13).lineHeight(20).fontColor(UiTheme.ink).width('100%');
          }
          Button(this.evidenceExpanded ? '收起当日作答依据' : '展开当日作答依据', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL })
            .height(44).fontSize(14).fontColor(UiTheme.action).backgroundColor(Color.Transparent).onClick(() => { this.evidenceExpanded = !this.evidenceExpanded; })
          if (this.evidenceExpanded && this.selectedDay()) {
            this.countRow({ label: '独立作答', detail: '作答 ' + this.selectedDay()!.independent_questions + ' 道，独立答对过 ' + this.selectedDay()!.independent_correct + ' 道' })
            this.countRow({ label: '提示辅助', detail: '作答 ' + this.selectedDay()!.hint_attempts + ' 次，答对 ' + this.selectedDay()!.hint_correct + ' 次' })
            this.countRow({ label: '原题重做', detail: '作答 ' + this.selectedDay()!.redo_attempts + ' 次，答对 ' + this.selectedDay()!.redo_correct + ' 次' })
            this.countRow({ label: '历史未区分', detail: this.selectedDay()!.legacy_attempts + ' 条，不计独立证据' })
            this.countRow({ label: '答错记录', detail: this.selectedDay()!.wrong + ' 次' })
            this.countRow({ label: '当日订正题目', detail: this.selectedDay()!.resolved + ' 道' })
            Text('提示优先归类，其次为重做；同一道题可跨类别出现。订正含提示/重做，不等于独立掌握。').fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
          }
          Button(this.daysExpanded ? '收起逐日明细' : '查看逐日明细', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL })
            .height(44).fontSize(14).fontColor(UiTheme.action).backgroundColor(Color.Transparent).onClick(() => { this.daysExpanded = !this.daysExpanded; })
          if (this.daysExpanded) {
            ForEach(this.records!.days, (d: LearningDay) => {
              Button({ type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }) {
                Row({ space: 10 }) {
                  Text(d.date).fontSize(12).fontColor(UiTheme.muted);
                  Text('练习 ' + d.questions + ' 道 · 作答 ' + d.attempts + ' 次').fontSize(13).fontColor(UiTheme.ink).layoutWeight(1);
                }.width('100%')
              }.height(44).width('100%').backgroundColor(Color.Transparent).onClick(() => { this.selectedDate = d.date; this.evidenceExpanded = true; })
            }, (d: LearningDay): string => d.date + ':' + d.questions.toString() + ':' + d.independent_correct.toString() + ':' + d.attempts.toString())
          }
        } else {
          Text('本期没有逐日数据；刷新后重试，缺失数据不会当作零。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
        }
        Text('按同考点题干去重；每日题数相加不代表整段不同题目。').fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
      }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start)
    }
  }

  @Builder
  summaryView() {
    Column({ space: 10 }) {
      Text(this.summaryHeading()).fontSize(18).fontWeight(FontWeight.Bold).fontColor(UiTheme.ink).width('100%');
      if (this.summaryState === 'none') {
        Text('还没有学习窗口。打开一个知识点开始学习，记录会保留在这里。').fontSize(14).lineHeight(22).fontColor(UiTheme.muted).width('100%');
      } else if (this.summary && (this.summaryState === 'open' || this.summaryState === 'ended')) {
        Text(this.beijingTime(this.summary!.started_at) + ' — ' + (this.summaryState === 'open' ? '进行中' : this.beijingTime(this.summary!.ended_at)) + ' · 北京时间')
          .fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
        if (this.summary!.period) {
          Text('本次练习 ' + this.summary!.period!.questions + ' 道，独立答对过 ' + this.summary!.period!.independent_correct + ' 道。')
            .fontSize(15).lineHeight(23).fontColor(UiTheme.ink).width('100%');
          Text('本次作答 ' + this.summary!.period!.attempts + ' 次 · 本期订正 ' + this.summary!.period!.resolved + ' 道（含辅助，非独立掌握证明）')
            .fontSize(13).lineHeight(21).fontColor(UiTheme.muted).width('100%');
          if (this.summary!.period!.attempts === 0) {
            Text('这个窗口还没有作答，未生成学习进步结论。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
          }
        } else {
          Text('本次窗口统计暂不可用，不以今日累计替代。').fontSize(13).fontColor(UiTheme.muted).width('100%');
        }
        if (this.summaryState === 'ended' && this.summary!.snapshot_available !== true) {
          Text('旧小结没有结束时快照；当时计划未记录，不展示当前计划冒充历史。').fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
        }
        if (this.canShowPlan() && this.summary!.planned_minutes !== undefined) {
          Text('计划预计 ' + this.summary!.planned_minutes + ' 分钟，非实际学习用时。').fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
        }
        if (this.nextTasks().length > 0) {
          Text(this.summaryState === 'ended' ? '结束时建议的下一步' : '接下来可以练习').fontSize(14).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
          ForEach(this.nextTasks(), (t: NextTask) => {
            if (t.nodeId && t.materialId) {
              Button({ type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }) {
                Column({ space: 4 }) {
                  Text(t.pointName ? t.pointName : '继续练习这个知识点').fontSize(14).fontColor(UiTheme.action).width('100%');
                  Text((t.minutes !== undefined ? t.minutes.toString() + ' 分钟 · 预计' : '预计时长未记录') + (t.reason ? ' · ' + t.reason : ''))
                    .fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
                }.width('100%').alignItems(HorizontalAlign.Start)
              }.constraintSize({ minHeight: 44 }).width('100%').padding({ top: 8, bottom: 8 }).backgroundColor(Color.Transparent)
                .onClick(() => { this.openNode(t.materialId ? t.materialId : '', t.nodeId ? t.nodeId : '', 1); })
            }
          }, (t: NextTask): string => (t.materialId ? t.materialId : '') + ':' + (t.nodeId ? t.nodeId : '') + ':' + (t.minutes !== undefined ? t.minutes.toString() : '') + ':' + (t.reason ? t.reason : ''))
        }
        if (this.summaryState === 'open') {
          Button(this.ending ? '正在保存小结…' : '结束本次学习', { type: ButtonType.Normal }).height(46).borderRadius(9).fontSize(14)
            .padding({ left: 18, right: 18 }).fontColor(Color.White).backgroundColor(UiTheme.action).enabled(!this.ending && !this.recordsLoading && !this.recordsError)
            .onClick(() => { this.finish(); })
        }
      } else {
        Text('小结状态暂不可用，请刷新重试；不会结束未知窗口。').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
      }
      if (this.actionMessage) {
        Text(this.actionMessage).fontSize(13).lineHeight(20).fontColor(this.actionFailed ? '#A33C42' : UiTheme.muted).width('100%');
      }
      if (this.summaryState === 'none' || this.summaryState === 'ended') {
        Button('返回继续学习', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
          .backgroundColor(Color.Transparent).fontColor(UiTheme.action).onClick(() => { this.stack.pop(); })
      }
    }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start).id('records-summary')
  }

  @Builder
  learningView() {
    Column({ space: 24 }) {
      if (this.recordsError) {
        Column({ space: 8 }) {
          Text(this.recordsError).fontSize(14).lineHeight(22).fontColor('#A33C42').width('100%');
          if (this.records) { Text('下面保留上次成功读取的记录。').fontSize(12).fontColor(UiTheme.muted).width('100%'); }
          Button('重试读取记录', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
            .fontColor(UiTheme.action).backgroundColor(Color.Transparent).enabled(!this.recordsLoading).onClick(() => { this.loadRecords(); })
        }.width('100%').alignItems(HorizontalAlign.Start)
      }
      if (this.records) {
        this.todayView()
        this.trendView()
        this.summaryView()
        if (this.records!.today.nodes && this.records!.today.nodes!.length > 0) {
          Column({ space: 8 }) {
            Text('今天练习过的知识点').fontSize(18).fontWeight(FontWeight.Bold).fontColor(UiTheme.ink).width('100%');
            ForEach(this.records!.today.nodes!, (n: LearningNode) => {
              Button({ type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }) {
                Column({ space: 3 }) {
                  Text(n.node_title).fontSize(14).fontColor(UiTheme.action).width('100%');
                  Text(n.material_filename + ' · 第 ' + n.page_no + ' 页').fontSize(12).fontColor(UiTheme.muted).width('100%');
                }.alignItems(HorizontalAlign.Start).width('100%')
              }.constraintSize({ minHeight: 44 }).padding({ top: 8, bottom: 8 }).backgroundColor(Color.Transparent).width('100%')
                .onClick(() => { this.openNode(n.material_id, n.node_id, n.page_no); })
            }, (n: LearningNode): string => n.material_id + ':' + n.node_id)
          }.width('100%').alignItems(HorizontalAlign.Start)
        }
        if (this.records!.as_of) {
          Text('数据更新于 ' + this.beijingTime(this.records!.as_of) + ' · 北京时间').fontSize(12).fontColor(UiTheme.muted).width('100%');
        }
      } else if (this.recordsLoading) {
        Text('正在读取真实学习记录与最近小结…').fontSize(14).fontColor(UiTheme.muted).width('100%');
      }
    }.width('100%').padding({ left: 20, right: 20, top: 20, bottom: 32 }).alignItems(HorizontalAlign.Start)
  }

  @Builder
  notesView() {
    Column({ space: 16 }) {
      Row({ space: 8 }) {
        TextInput({ placeholder: '搜索笔记 / 来源 / 引文', text: this.q }).height(44).fontSize(14).borderRadius(9).backgroundColor(UiTheme.surface)
          .onChange((v: string) => { this.q = v; }).layoutWeight(1);
        Button('搜索', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14).fontColor(UiTheme.action)
          .backgroundColor(Color.Transparent).enabled(!this.noteBusy).onClick(() => { this.loadNotes(); });
      }.width('100%')
      Row({ space: 8 }) {
        this.kindButton({ label: '全部', kind: '' })
        this.kindButton({ label: '笔记', kind: 'note' })
        this.kindButton({ label: '收藏', kind: 'favorite' })
      }.width('100%')
      Text('只搜索本人内容；来源撤回后保留笔记文字，原页和引用不再开放。').fontSize(12).lineHeight(19).fontColor(UiTheme.muted).width('100%');
      if (this.notesError) {
        Text(this.notesError).fontSize(13).fontColor('#A33C42').width('100%');
        Button('重试读取笔记', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14)
          .backgroundColor(Color.Transparent).fontColor(UiTheme.action).enabled(!this.noteBusy).onClick(() => { this.loadNotes(); })
      }
      if (this.noteMessage) { Text(this.noteMessage).fontSize(13).fontColor(this.noteActionFailed ? '#A33C42' : UiTheme.muted).width('100%'); }
      if (this.notesLoading) {
        Text('正在读取笔记…').fontSize(13).fontColor(UiTheme.muted).width('100%');
      } else if (!this.notesError && this.notes.length === 0) {
        Text(this.q || this.kind ? '没有匹配的记录，可以更换搜索词或查看全部。' : '还没有笔记。打开知识点，在“笔记”页签里记录。')
          .fontSize(14).lineHeight(22).fontColor(UiTheme.muted).width('100%');
      }
      ForEach(this.notes, (n: NoteVM) => {
        Column({ space: 8 }) {
          Row({ space: 8 }) {
            Button({ type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }) {
              Text(n.node_title ? n.node_title : '笔记').fontSize(15).fontWeight(FontWeight.Medium).fontColor(UiTheme.ink).width('100%');
            }.constraintSize({ minHeight: 44 }).layoutWeight(1).backgroundColor(Color.Transparent).enabled(n.source_available !== false && !this.noteBusy)
              .onClick(() => { this.openNote(n); })
            Text(n.kind === 'favorite' ? '收藏' : '笔记').fontSize(12).fontColor(UiTheme.muted);
          }.width('100%')
          if (n.source_available !== false) {
            Text((n.material_filename ? n.material_filename : '原材料') + ' · 第 ' + n.page_no + ' 页').fontSize(12).fontColor(UiTheme.muted).width('100%');
          } else {
            Text(n.source_warning ? n.source_warning : '来源已撤回，无法打开原页').fontSize(12).lineHeight(19).fontColor('#9A6200').width('100%');
          }
          if (this.editId === n.id) {
            TextArea({ text: this.editBody }).height(96).fontSize(14).onChange((v: string) => { this.editBody = v; }).width('100%');
            Row({ space: 12 }) {
              Button(this.noteBusy ? '保存中…' : '保存', { type: ButtonType.Normal }).height(46).borderRadius(9).fontSize(14)
                .padding({ left: 18, right: 18 }).backgroundColor(UiTheme.action).fontColor(Color.White).enabled(!this.noteBusy).onClick(() => { this.saveEdit(n); });
              Button('取消', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14).backgroundColor(Color.Transparent)
                .fontColor(UiTheme.muted).enabled(!this.noteBusy).onClick(() => { this.editId = ''; this.editBody = ''; });
            }.width('100%')
          } else {
            if (n.body) { Text(n.body).fontSize(14).lineHeight(22).fontColor(UiTheme.ink).width('100%'); }
            if (n.quote && n.source_available !== false) { Text('“' + n.quote + '”').fontSize(13).lineHeight(21).fontColor(UiTheme.muted).width('100%'); }
            Row({ space: 12 }) {
              if (n.kind === 'note' && n.source_available !== false) {
                Button('编辑', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14).backgroundColor(Color.Transparent)
                  .fontColor(UiTheme.action).enabled(!this.noteBusy).onClick(() => { this.edit(n); });
              }
              Button('删除', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14).backgroundColor(Color.Transparent)
                .fontColor('#A33C42').enabled(!this.noteBusy).onClick(() => { this.removeNote(n.id); });
            }.width('100%')
          }
        }.alignItems(HorizontalAlign.Start).padding(16).backgroundColor(UiTheme.surface).borderRadius(12).width('100%')
      }, (n: NoteVM): string => n.id + ':' + (n.updated_at ? n.updated_at : '') + ':' + (n.source_available === false ? 'withdrawn' : 'available'))
    }.width('100%').padding({ left: 20, right: 20, top: 20, bottom: 32 }).alignItems(HorizontalAlign.Start)
  }

  build() {
    NavDestination() {
      Column() {
        Column({ space: 4 }) {
          Row({ space: 8 }) {
            Button('返回', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14).fontColor(UiTheme.action)
              .backgroundColor(Color.Transparent).onClick(() => { this.stack.pop(); })
            Text('学习记录与小结').fontSize(18).fontWeight(FontWeight.Bold).fontColor(UiTheme.ink).layoutWeight(1);
            Button('刷新', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14).fontColor(UiTheme.action)
              .backgroundColor(Color.Transparent).enabled(!this.recordsLoading && !this.ending && !this.noteBusy).onClick(() => { this.refresh(); })
          }.width('100%')
          Row({ space: 8 }) {
            Text('全部学习记录 · 不按考试筛选').fontSize(12).fontColor(UiTheme.muted).layoutWeight(1);
            Button('专注统计', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(13).fontColor(UiTheme.action)
              .backgroundColor(Color.Transparent).onClick(() => { this.stack.pushPathByName('focus', makeEmpty('records-stats')); })
          }.width('100%')
          Row({ space: 16 }) {
            this.tabButton({ label: '学习记录', index: 0 })
            this.tabButton({ label: '笔记与收藏', index: 1 })
          }.width('100%')
        }.width('100%').padding({ left: 20, right: 20, top: 6, bottom: 8 }).backgroundColor(UiTheme.header('records'))
        Scroll() {
          Column() {
            if (this.tab === 0) { this.learningView() } else { this.notesView() }
          }.width('100%')
        }.layoutWeight(1).scrollBar(BarState.Off).align(Alignment.Top)
      }.width('100%').height('100%').backgroundColor(UiTheme.page('records'))
    }
    .hideTitleBar(true)
    .onShown(() => { this.visible = true; this.refresh(); })
    .onHidden(() => { this.visible = false; this.invalidateReads(); })
  }
}
