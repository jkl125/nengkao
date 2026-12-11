import { AppStore, StudyParam, statusLabel, statusColor } from '../common/AppStore';
import { StudyApi, Node } from '../common/StudyApi';
import { PracticeTab } from './PracticeTab';
import { SourceTab } from './SourceTab';
import { AssistantTab } from './AssistantTab';
import { NotesTab } from './NotesTab';

// 知识点页（NavDestination 根）。四 Tab 常驻保留草稿；头部状态由作答回调刷新；onShown 刷新真实状态。
// 若来源为个人材料（personal），提供“纳入/移出当前考试”的真实入口与已纳入反馈（使用同一当前考试）。
@Component
export struct StudyPointPage {
  stack: NavPathStack = new NavPathStack();
  param: StudyParam = { materialId: '', nodeId: '' };
  @State loading: boolean = true;
  @State errorMsg: string = '';
  @State loaded: boolean = false;
  @State nodeTitle: string = '';
  @State nodeStatus: string = '';
  @State pageNo: number = 1;
  @State evidenceQuote: string = '';
  @State materialName: string = '';
  @State legacy: boolean = false;
  @State tab: number = 0;
  @State currentExamId: string = '';
  @State enrolled: boolean = false;
  @State enrollMsg: string = '';
  @State enqBusy: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private started: boolean = false;
  private seq: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void {
    this.applyTabParam();
    this.fetchNode(true);
  }

  aboutToDisappear(): void {
    this.disposed = true;
  }

  onAuthChange(): void {
    this.loaded = false;
    this.loading = true;
    this.errorMsg = '';
    this.enrolled = false;
    this.enrollMsg = '';
    this.fetchNode(true);
  }

  private applyTabParam(): void {
    if (this.param.tab === 'source') {
      this.tab = 1;
    } else if (this.param.tab === 'assistant') {
      this.tab = 2;
    } else if (this.param.tab === 'notes') {
      this.tab = 3;
    } else {
      this.tab = 0;
    }
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async fetchNode(initial: boolean): Promise<void> {
    const api = this.api();
    const mid = this.param.materialId;
    const nid = this.param.nodeId;
    if (!api) {
      if (initial) {
        this.errorMsg = '还没有连接服务，请先到“我的”连接。';
        this.loading = false;
      }
      return;
    }
    if (!mid || !nid) {
      if (initial) {
        this.errorMsg = '链接缺少 materialId 或 nodeId，无法定位知识点。';
        this.loading = false;
      }
      return;
    }
    const gen = AppStore.authGen;
    const my = ++this.seq;
    if (initial) {
      this.loading = true;
    }
    try {
      const st = await api.materialState(mid);
      if (my !== this.seq || gen !== AppStore.authGen || this.disposed) {
        return;
      }
      let found: Node | undefined = undefined;
      for (let i = 0; i < st.nodes.length; i++) {
        if (st.nodes[i].id === nid) {
          found = st.nodes[i];
          break;
        }
      }
      if (!found) {
        if (initial) {
          this.errorMsg = '这个知识点可能已被删除或不再属于当前材料，请返回目录重新选择。';
          this.loading = false;
        }
        return;
      }
      this.nodeTitle = found.title;
      this.nodeStatus = found.status;
      this.pageNo = found.page_no;
      this.evidenceQuote = found.evidence_quote;
      this.materialName = found.material_filename ? found.material_filename : '';
      this.legacy = found.legacy_point_id ? true : false;
      this.loaded = true;
      this.errorMsg = '';
      if (initial && this.param.personal) {
        this.loadEnroll(mid);
      }
      if (initial && !this.started && !AppStore.sessionStarted) {
        this.started = true;
        AppStore.sessionStarted = true;
        try {
          await api.startSession();
        } catch (e) {
          // 学习窗口开始失败不阻断知识点浏览
        }
      }
    } catch (e) {
      if (my === this.seq && gen === AppStore.authGen && initial) {
        this.errorMsg = (e as Error).message;
      }
    } finally {
      if (initial && my === this.seq) {
        this.loading = false;
      }
    }
  }

  private async loadEnroll(mid: string): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    const gen = AppStore.authGen;
    try {
      const ex = await api.exams();
      this.currentExamId = ex.current_exam_id ? ex.current_exam_id : (ex.exams.length > 0 ? ex.exams[0].id : '');
      if (!this.currentExamId) {
        return;
      }
      const map = await api.examMap(this.currentExamId);
      if (gen !== AppStore.authGen) {
        return;
      }
      let en = false;
      for (let i = 0; i < map.materials.length; i++) {
        if (map.materials[i].id === mid && map.materials[i].is_personal) {
          en = true;
          break;
        }
      }
      this.enrolled = en;
    } catch (e) {
      // 保留上次状态；不阻断知识点浏览
    }
  }

  private async toggleEnroll(): Promise<void> {
    const api = this.api();
    const mid = this.param.materialId;
    if (!api || !mid || !this.currentExamId) {
      this.enrollMsg = '请先在资料/课程里选择当前考试';
      return;
    }
    const gen = AppStore.authGen;
    this.enqBusy = true;
    this.enrollMsg = '';
    try {
      if (this.enrolled) {
        await api.unenroll(mid, this.currentExamId);
        if (gen !== AppStore.authGen) {
          return;
        }
        this.enrollMsg = '已移出当前考试';
      } else {
        await api.enroll(mid, this.currentExamId);
        if (gen !== AppStore.authGen) {
          return;
        }
        this.enrollMsg = '已纳入当前考试（无需共享，共用同一预算）';
      }
      await this.loadEnroll(mid);
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.enrollMsg = (e as Error).message;
      }
    } finally {
      if (gen === AppStore.authGen) {
        this.enqBusy = false;
      }
    }
  }

  private refreshStatus(): void {
    this.fetchNode(false);
  }

  @Builder
  tabBtn(label: string, idx: number) {
    Button(label).height(38).layoutWeight(1).fontSize(13)
      .backgroundColor(this.tab === idx ? '#157F63' : '#E7EEE9')
      .fontColor(this.tab === idx ? '#FFFFFF' : '#3E5A4B')
      .onClick(() => { this.tab = idx; })
  }

  build() {
    NavDestination() {
      Column() {
        Row({ space: 10 }) {
          Button('← 返回').fontSize(13).height(38).onClick(() => { this.stack.pop(); })
          Column({ space: 2 }) {
            Text(this.nodeTitle ? this.nodeTitle : '知识点').fontSize(18).fontWeight(FontWeight.Bold).maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis });
            Text((this.materialName ? this.materialName : '') + ' · 第 ' + this.pageNo + ' 页').fontSize(11).fontColor('#748B7A');
          }.alignItems(HorizontalAlign.Start).layoutWeight(1)
          Text(statusLabel(this.nodeStatus)).fontSize(11).fontColor(statusColor(this.nodeStatus));
        }.width('100%').padding({ left: 12, right: 12, top: 10, bottom: 8 })

        if (this.evidenceQuote) {
          Text('依据：' + this.evidenceQuote).fontSize(12).fontColor('#5C7A66').maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%').padding({ left: 12, right: 12, bottom: 8 });
        }

        if (this.param.personal) {
          Column({ space: 4 }) {
            Row({ space: 8 }) {
              Text(this.enrolled ? '已纳入当前考试' : '未纳入当前考试').fontSize(11).fontColor(this.enrolled ? '#157F63' : '#9A6200').layoutWeight(1);
              Button(this.enqBusy ? '处理中…' : (this.enrolled ? '移出当前考试' : '纳入当前考试')).height(34).fontSize(12).enabled(!this.enqBusy && !!this.currentExamId).onClick(() => { this.toggleEnroll(); });
            }.width('100%')
            if (this.enrollMsg) {
              Text(this.enrollMsg).fontSize(11).fontColor('#607C65').width('100%');
            }
          }.width('100%').padding({ left: 12, right: 12, bottom: 6 })
        }

        if (this.loading) {
          Text('正在加载知识点…').fontSize(14).fontColor('#748B7A').padding(24);
        } else if (this.errorMsg && !this.loaded) {
          Column({ space: 12 }) {
            Text('无法打开这个知识点').fontSize(16).fontWeight(FontWeight.Bold);
            Text(this.errorMsg).fontSize(13).fontColor('#8A2B2B');
            Button('返回目录').height(40).onClick(() => { this.stack.pop(); });
          }.alignItems(HorizontalAlign.Start).padding(20).width('100%');
        } else if (this.loaded) {
          Row({ space: 6 }) {
            this.tabBtn('练习', 0)
            this.tabBtn('原文', 1)
            this.tabBtn('助手', 2)
            this.tabBtn('笔记', 3)
          }.width('100%').padding({ left: 12, right: 12, bottom: 8 })
          Stack() {
            Column() {
              PracticeTab({ materialId: this.param.materialId, nodeId: this.param.nodeId, nodeTitle: this.nodeTitle, pageNo: this.pageNo, evidenceQuote: this.evidenceQuote, status: this.nodeStatus, legacy: this.legacy, onAnswered: () => { this.refreshStatus(); } })
            }.width('100%').height('100%').visibility(this.tab === 0 ? Visibility.Visible : Visibility.None)

            Column() {
              SourceTab({ materialId: this.param.materialId, pageNo: this.pageNo, evidenceQuote: this.evidenceQuote, active: this.tab === 1 })
            }.width('100%').height('100%').visibility(this.tab === 1 ? Visibility.Visible : Visibility.None)

            Column() {
              AssistantTab({ materialId: this.param.materialId, nodeId: this.param.nodeId, onOpenPage: (pageNo: number) => { this.tab = 1; this.pageNo = pageNo; } })
            }.width('100%').height('100%').visibility(this.tab === 2 ? Visibility.Visible : Visibility.None)

            Column() {
              NotesTab({ materialId: this.param.materialId, nodeId: this.param.nodeId, pageNo: this.pageNo, nodeTitle: this.nodeTitle, evidenceQuote: this.evidenceQuote })
            }.width('100%').height('100%').visibility(this.tab === 3 ? Visibility.Visible : Visibility.None)
          }.layoutWeight(1).width('100%').height('100%')
        }
      }.width('100%').height('100%').backgroundColor('#F3F6F4')
    }
    .hideTitleBar(true)
    .onShown(() => { if (this.loaded) { this.refreshStatus(); } })
  }
}