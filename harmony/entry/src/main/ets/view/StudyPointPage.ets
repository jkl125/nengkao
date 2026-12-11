import { UiTheme } from './UiTheme';
import { AppStore, StudyParam, statusLabel, statusColor } from '../common/AppStore';
import { StudyApi, Node } from '../common/StudyApi';
import { PracticeTab } from './PracticeTab';
import { SourceTab } from './SourceTab';
import { AssistantTab } from './AssistantTab';
import { NotesTab } from './NotesTab';
import { normalizePageNo, recoveryText } from './StudyPageRecovery';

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
  @State refreshMsg: string = '';
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private started: boolean = false;
  private seq: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void {
    this.disposed = false;
    this.applyTabParam();
    this.pageNo = normalizePageNo(this.param.pageNo);
    this.fetchNode(true);
  }

  aboutToDisappear(): void {
    this.disposed = true;
    this.seq++;
  }

  onAuthChange(): void {
    this.loaded = false;
    this.loading = true;
    this.errorMsg = '';
    this.refreshMsg = '';
    this.nodeTitle = '';
    this.nodeStatus = '';
    this.pageNo = normalizePageNo(this.param.pageNo);
    this.evidenceQuote = '';
    this.materialName = '';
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
      } else if (this.loaded) {
        this.refreshMsg = '还没有连接服务，当前显示上次加载的内容。';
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
    } else {
      this.refreshMsg = '';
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
        const gone = '这个知识点可能已被删除或不再属于当前材料，请返回目录重新选择。';
        if (initial) {
          this.errorMsg = gone;
          this.loading = false;
        } else {
          this.refreshMsg = gone;
        }
        return;
      }
      this.nodeTitle = found.title ? found.title : '';
      this.nodeStatus = found.status ? found.status : '';
      this.pageNo = normalizePageNo(found.page_no);
      this.evidenceQuote = found.evidence_quote ? found.evidence_quote : '';
      this.materialName = found.material_filename ? found.material_filename : '';
      this.legacy = found.legacy_point_id ? true : false;
      this.loaded = true;
      this.errorMsg = '';
      this.refreshMsg = '';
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
      if (my === this.seq && gen === AppStore.authGen && !this.disposed) {
        const text = recoveryText((e as Error).message);
        if (initial) {
          this.errorMsg = text;
        } else {
          this.refreshMsg = text;
        }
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
    Column({ space: 2 }) {
      Button(label, { type: ButtonType.Normal }).height(44).width('100%').fontSize(15)
        .fontWeight(this.tab === idx ? FontWeight.Bold : FontWeight.Normal)
        .backgroundColor(Color.Transparent)
        .fontColor(this.tab === idx ? '#26344B' : UiTheme.muted)
        .onClick(() => { this.tab = idx; })
      Row().width(this.tab === idx ? 24 : 0).height(2).backgroundColor('#365FC1').borderRadius(1)
    }.layoutWeight(1).alignItems(HorizontalAlign.Center)
  }

  build() {
    NavDestination() {
      Column() {
        Column() {
          Row({ space: 10 }) {
            Button('← 返回', { type: ButtonType.Normal }).fontSize(14).height(44)
              .backgroundColor(Color.Transparent).fontColor('#26344B').onClick(() => { this.stack.pop(); })
            Blank()
            Text(statusLabel(this.nodeStatus)).fontSize(13).fontColor(statusColor(this.nodeStatus));
          }.width('100%').padding({ left: 20, right: 20, top: 10, bottom: 4 })

          Text(this.nodeTitle ? this.nodeTitle : '知识点').fontSize(24).fontWeight(FontWeight.Bold).lineHeight(32)
            .fontColor(UiTheme.ink)
            .width('100%').padding({ left: 20, right: 20, bottom: 4 });
          Text((this.materialName ? this.materialName : '未命名材料') + ' · 第 ' + this.pageNo + ' 页').fontSize(13)
            .fontColor('#526D83').width('100%').padding({ left: 20, right: 20, bottom: 8 });
        }.width('100%').padding({ bottom: 8 }).backgroundColor(UiTheme.header('study'))

        if (this.evidenceQuote) {
          Column() {
            Column({ space: 4 }) {
              Text('原文依据').fontSize(13).fontColor('#365FC1').width('100%');
              Text(this.evidenceQuote).fontSize(14).lineHeight(22).fontColor('#26344B').maxLines(3)
                .textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%');
            }.width('100%').padding(12).backgroundColor('#FFFFFF').borderRadius(10)
          }.width('100%').padding({ left: 20, right: 20, bottom: 8 });
        }

        if (this.param.personal) {
          Column({ space: 4 }) {
            Row({ space: 8 }) {
              Text(this.enrolled ? '已纳入当前考试' : '未纳入当前考试').fontSize(13).fontColor(this.enrolled ? '#365FC1' : '#9A6200').layoutWeight(1);
              Button(this.enqBusy ? '处理中…' : (this.enrolled ? '移出当前考试' : '纳入当前考试'), { type: ButtonType.Normal })
                .height(44).fontSize(14).backgroundColor(Color.Transparent)
                .fontColor(this.enrolled ? '#AF5B4A' : '#365FC1')
                .enabled(!this.enqBusy && !!this.currentExamId).onClick(() => { this.toggleEnroll(); });
            }.width('100%')
            if (this.enrollMsg) {
              Text(this.enrollMsg).fontSize(12).lineHeight(18).fontColor(UiTheme.muted).width('100%');
            }
          }.width('100%').padding({ left: 20, right: 20, bottom: 6 })
        }

        if (this.refreshMsg && this.loaded) {
          Row({ space: 8 }) {
            Text(this.refreshMsg).fontSize(12).fontColor('#AF5B4A').lineHeight(18).layoutWeight(1);
            Button('重试', { type: ButtonType.Normal }).height(44).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.fetchNode(false); });
          }.width('100%').padding({ left: 20, right: 20, bottom: 6 })
        }

        if (this.loading) {
          Text('正在加载知识点…').fontSize(14).fontColor(UiTheme.muted).padding(24);
        } else if (this.errorMsg && !this.loaded) {
          Column({ space: 12 }) {
            Text('无法打开这个知识点').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B');
            Text(this.errorMsg).fontSize(14).fontColor('#8A2B2B').lineHeight(21);
            Row({ space: 10 }) {
              Button('重试', { type: ButtonType.Normal }).height(46).layoutWeight(1)
                .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
                .onClick(() => { this.fetchNode(true); });
              Button('返回目录', { type: ButtonType.Normal }).height(46).layoutWeight(1)
                .backgroundColor(Color.Transparent).fontColor(UiTheme.muted)
                .onClick(() => { this.stack.pop(); });
            }.width('100%')
          }.alignItems(HorizontalAlign.Start).padding(20).width('100%');
        } else if (this.loaded) {
          Row({ space: 6 }) {
            this.tabBtn('练习', 0)
            this.tabBtn('原文', 1)
            this.tabBtn('助手', 2)
            this.tabBtn('笔记', 3)
          }.width('100%').padding({ left: 20, right: 20, bottom: 8 })
          Stack() {
            Column() {
              PracticeTab({ materialId: this.param.materialId, nodeId: this.param.nodeId, nodeTitle: this.nodeTitle, pageNo: this.pageNo, evidenceQuote: this.evidenceQuote, status: this.nodeStatus, legacy: this.legacy, onAnswered: () => { this.refreshStatus(); } })
            }.width('100%').height('100%').visibility(this.tab === 0 ? Visibility.Visible : Visibility.None)

            Column() {
              SourceTab({ materialId: this.param.materialId, pageNo: this.pageNo, evidenceQuote: this.evidenceQuote, active: this.tab === 1 })
            }.width('100%').height('100%').visibility(this.tab === 1 ? Visibility.Visible : Visibility.None)

            Column() {
              AssistantTab({ materialId: this.param.materialId, nodeId: this.param.nodeId, onOpenPage: (pageNo: number) => { this.tab = 1; this.pageNo = normalizePageNo(pageNo); } })
            }.width('100%').height('100%').visibility(this.tab === 2 ? Visibility.Visible : Visibility.None)

            Column() {
              NotesTab({ materialId: this.param.materialId, nodeId: this.param.nodeId, pageNo: this.pageNo, nodeTitle: this.nodeTitle, evidenceQuote: this.evidenceQuote })
            }.width('100%').height('100%').visibility(this.tab === 3 ? Visibility.Visible : Visibility.None)
          }.layoutWeight(1).width('100%').height('100%').backgroundColor(UiTheme.surface)
        }
      }.width('100%').height('100%').backgroundColor(UiTheme.page('study'))
    }
    .hideTitleBar(true)
    .onShown(() => { if (this.loaded) { this.refreshStatus(); } })
  }
}