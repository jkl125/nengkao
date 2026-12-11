import { AppStore, StudyParam, makeEmpty } from '../common/AppStore';
import { StudyApi, LearningRecords, LearningDay, LearningNode, EndSummary, NextTask, NoteVM, Exam } from '../common/StudyApi';

// 记录页为 NavDestination：onShown 时刷新真实记录/笔记；认证代次变化时清缓存重载。
@Component
export struct RecordsPage {
  stack: NavPathStack = new NavPathStack();
  @State tab: number = 0;
  @State records: LearningRecords | undefined = undefined;
  @State summary: EndSummary | undefined = undefined;
  @State notes: NoteVM[] = [];
  @State q: string = '';
  @State kind: string = '';
  @State editId: string = '';
  @State editBody: string = '';
  @State msg: string = '';
  @State busy: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;

  aboutToAppear(): void {
    this.loadRecords();
    this.loadNotes();
  }

  onAuthChange(): void {
    this.records = undefined;
    this.summary = undefined;
    this.notes = [];
    this.loadRecords();
    this.loadNotes();
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async loadRecords(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务。';
      return;
    }
    const gen = AppStore.authGen;
    try {
      const r = await api.records(7);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.records = r;
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    }
  }

  private async loadNotes(): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    const gen = AppStore.authGen;
    try {
      const r = await api.listNotes(this.q, this.kind);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.notes = r.notes;
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    }
  }

  private async finish(): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    this.busy = true;
    this.msg = '';
    const gen = AppStore.authGen;
    try {
      const s = await api.endSession();
      if (gen !== AppStore.authGen) {
        return;
      }
      this.summary = s;
      await this.loadRecords();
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

  private openNode(mid: string, nid: string, page: number): void {
    const p: StudyParam = { materialId: mid, nodeId: nid, pageNo: page, tab: 'practice', source: 'records' };
    this.stack.pushPathByName('study', p);
  }

  private openNote(n: NoteVM): void {
    if (n.source_available === false) {
      return;
    }
    const p: StudyParam = { materialId: n.material_id, nodeId: n.node_id, pageNo: n.page_no ? n.page_no : 1, tab: 'notes', source: 'records' };
    this.stack.pushPathByName('study', p);
  }

  private edit(n: NoteVM): void {
    this.editId = n.id;
    this.editBody = n.body;
  }

  private async saveEdit(n: NoteVM): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    this.busy = true;
    const gen = AppStore.authGen;
    try {
      // 原位更新同一 id（保留创建时间/来源，失败不产生重复或半编辑）
      await api.updateNote(this.editId, this.editBody, n.quote, n.page_no);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.editId = '';
      this.editBody = '';
      await this.loadNotes();
      this.msg = '笔记已更新';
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

  private async removeNote(id: string): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    try {
      await api.deleteNote(id);
      await this.loadNotes();
    } catch (e) {
      this.msg = (e as Error).message;
    }
  }

  @Builder
  tabBtn(label: string, idx: number) {
    Button(label).height(38).layoutWeight(1).fontSize(13)
      .backgroundColor(this.tab === idx ? '#157F63' : '#E7EEE9')
      .fontColor(this.tab === idx ? '#FFFFFF' : '#3E5A4B')
      .onClick(() => { this.tab = idx; })
  }

  @Builder
  statRow(label: string, value: string) {
    Row() {
      Text(label).fontSize(13).fontColor('#5C7A66').layoutWeight(1);
      Text(value).fontSize(14).fontWeight(FontWeight.Medium);
    }.width('100%').padding({ top: 6, bottom: 6 })
  }

  @Builder
  kindBtn(label: string, value: string) {
    Button(label).height(34).layoutWeight(1).fontSize(12)
      .backgroundColor(this.kind === value ? '#157F63' : '#E7EEE9')
      .fontColor(this.kind === value ? '#FFFFFF' : '#3E5A4B')
      .onClick(() => { this.kind = value; this.loadNotes(); })
  }

  @Builder
  learningView() {
    Column({ space: 10 }) {
      Row() {
        Text('今天（真实作答统计）').fontSize(16).fontWeight(FontWeight.Bold).layoutWeight(1);
        Button(this.busy ? '处理中…' : '结束本次学习').height(38).fontSize(12).enabled(!this.busy).onClick(() => { this.finish(); });
      }.width('100%')
      Text('预计分钟是计划估算，不是实际学习时长；独立/提示/重做/历史未区分分别计数。').fontSize(11).fontColor('#748B7A').width('100%');
      if (this.records) {
        this.statRow('不同题目（题干去重）', this.records!.today.questions.toString())
        this.statRow('独立答对', this.records!.today.independent_correct.toString())
        this.statRow('独立作答（含错）', this.records!.today.independent_questions.toString())
        this.statRow('提示辅助', this.records!.today.hint_correct + '/' + this.records!.today.hint_attempts)
        this.statRow('原题重做', this.records!.today.redo_correct + '/' + this.records!.today.redo_attempts)
        this.statRow('历史未区分', this.records!.today.legacy_attempts.toString())
        this.statRow('答错', this.records!.today.wrong.toString())
        this.statRow('已解决错题（含跨日）', this.records!.today.resolved.toString())
        if (this.records!.today.nodes) {
          ForEach(this.records!.today.nodes!, (n: LearningNode) => {
            Text('· ' + n.node_title + '（第 ' + n.page_no + ' 页）').fontSize(12).fontColor('#157F63').onClick(() => { this.openNode(n.material_id, n.node_id, n.page_no); });
          }, (n: LearningNode) => n.node_id)
        }
      }
      Text('近 7 日').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
      if (this.records) {
        ForEach(this.records!.days, (d: LearningDay) => {
          Text(d.date + ' · 题 ' + d.questions + ' 独立 ' + d.independent_correct + ' 提示 ' + d.hint_correct + ' 重做 ' + d.redo_correct + ' 错 ' + d.wrong + ' 解决 ' + d.resolved).fontSize(12).fontColor('#48537A').width('100%');
        }, (d: LearningDay) => d.date)
      }
      if (this.summary) {
        Text('本次学习小结').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
        Text(this.summary!.note ? this.summary!.note : '').fontSize(11).fontColor('#748B7A').width('100%');
        if (this.summary!.period) {
          this.statRow('本次不同题目', this.summary!.period!.questions.toString())
          this.statRow('本次独立答对', this.summary!.period!.independent_correct.toString())
          this.statRow('本次已解决', this.summary!.period!.resolved.toString())
          this.statRow('计划预计分钟', (this.summary!.planned_minutes ? this.summary!.planned_minutes : 0).toString())
        }
        if (this.summary!.next_tasks) {
          ForEach(this.summary!.next_tasks!, (t: NextTask) => {
            if (t.nodeId && t.materialId) {
              Text('接下来：' + (t.pointName ? t.pointName : '') + '（' + (t.minutes ? t.minutes : 0) + ' 分钟·预计）').fontSize(12).fontColor('#157F63').onClick(() => { this.openNode(t.materialId ? t.materialId : '', t.nodeId ? t.nodeId : '', 1); });
            }
          }, (t: NextTask, i: number) => i.toString())
        }
      }
    }.width('100%').padding(12).alignItems(HorizontalAlign.Start)
  }

  @Builder
  notesView() {
    Column({ space: 10 }) {
      Row({ space: 8 }) {
        TextInput({ placeholder: '搜索笔记 / 来源 / 引文', text: this.q }).onChange((v: string) => { this.q = v; }).layoutWeight(1);
        Button('搜索').height(38).fontSize(12).onClick(() => { this.loadNotes(); });
      }.width('100%')
      Row({ space: 8 }) {
        this.kindBtn('全部', '')
        this.kindBtn('笔记', 'note')
        this.kindBtn('收藏', 'favorite')
      }.width('100%')
      Text('只搜索本人笔记与收藏；来源撤回后保留文字但原页/引用不可用。').fontSize(11).fontColor('#748B7A').width('100%');
      if (this.notes.length === 0) {
        Text('还没有笔记。打开任意知识点，在“笔记”页签里记录。').fontSize(13).fontColor('#7D8F7D').padding(12).width('100%');
      }
      ForEach(this.notes, (n: NoteVM) => {
        Column({ space: 6 }) {
          Row({ space: 8 }) {
            Text(n.node_title ? n.node_title : (n.source_available === false ? '（来源不可用）' : '笔记')).fontSize(14).fontWeight(FontWeight.Medium).layoutWeight(1).onClick(() => { this.openNote(n); });
            Text(n.kind === 'favorite' ? '收藏' : '笔记').fontSize(11).fontColor(n.kind === 'favorite' ? '#9A6200' : '#157F63');
          }.width('100%')
          if (n.source_available !== false) {
            Text(n.material_filename + ' · 第 ' + n.page_no + ' 页').fontSize(11).fontColor('#748B7A').width('100%');
          } else {
            Text(n.source_warning ? n.source_warning : '来源已撤回').fontSize(11).fontColor('#9A6200').width('100%');
          }
          if (this.editId === n.id) {
            TextArea({ text: this.editBody }).height(72).onChange((v: string) => { this.editBody = v; }).width('100%');
            Row({ space: 10 }) {
              Button('保存').height(36).fontSize(12).enabled(!this.busy).onClick(() => { this.saveEdit(n); });
              Button('取消').height(36).fontSize(12).onClick(() => { this.editId = ''; this.editBody = ''; });
            }.width('100%')
          } else {
            if (n.body) {
              Text(n.body).fontSize(13).lineHeight(20).width('100%');
            }
            if (n.quote && n.source_available !== false) {
              Text('“' + n.quote + '”').fontSize(11).fontColor('#48537A').width('100%');
            }
            Row({ space: 14 }) {
              if (n.kind === 'note' && n.source_available !== false) {
                Text('编辑').fontSize(12).fontColor('#157F63').onClick(() => { this.edit(n); });
              }
              Text('删除').fontSize(12).fontColor('#AF5B4A').onClick(() => { this.removeNote(n.id); });
            }.width('100%')
          }
        }.alignItems(HorizontalAlign.Start).padding(12).backgroundColor(Color.White).borderRadius(10).width('100%')
      }, (n: NoteVM) => n.id)
    }.width('100%').padding(12).alignItems(HorizontalAlign.Start)
  }

  build() {
    NavDestination() {
      Column() {
        Row({ space: 10 }) {
          Button('← 返回').fontSize(13).height(38).onClick(() => { this.stack.pop(); })
          Text('学习记录与小结').fontSize(18).fontWeight(FontWeight.Bold).layoutWeight(1);
          Button('专注统计').fontSize(12).height(36).onClick(() => { this.stack.pushPathByName('focus', makeEmpty('records')); })
        }.width('100%').padding({ left: 12, right: 12, top: 10, bottom: 8 })
        Row({ space: 6 }) {
          this.tabBtn('学习记录', 0)
          this.tabBtn('笔记与收藏', 1)
        }.width('100%').padding({ left: 12, right: 12, bottom: 8 })
        if (this.msg) {
          Text(this.msg).fontSize(12).fontColor('#AF5B4A').padding({ left: 12, right: 12 });
        }
        Scroll() {
          Column() {
            if (this.tab === 0) {
              this.learningView()
            } else {
              this.notesView()
            }
          }.width('100%')
        }.layoutWeight(1).scrollBar(BarState.Off).align(Alignment.Top)
      }.width('100%').height('100%').backgroundColor('#F3F6F4')
    }
    .hideTitleBar(true)
    .onShown(() => { this.loadRecords(); this.loadNotes(); })
  }
}