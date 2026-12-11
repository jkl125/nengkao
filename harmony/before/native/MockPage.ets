import { AppStore, MockParam } from '../common/AppStore';
import { StudyApi, Paper } from '../common/StudyApi';

// 模拟考场（NavDestination 根）。恢复显示时先向服务端拉取剩余时间与状态再启停计时；
// 本地每秒仅做显示递减，隐藏/销毁清理计时器；到期只尝试一次提交，离线不无限重试；模拟中召唤安静。
@Component
export struct MockPage {
  stack: NavPathStack = new NavPathStack();
  param: MockParam = { examId: '' };
  @State examId: string = '';
  @State papers: Paper[] = [];
  @State paper: Paper | undefined = undefined;
  @State count: number = 3;
  @State duration: number = 10;
  @State itemIndex: number = 0;
  @State remaining: number = 0;
  @State msg: string = '';
  @State busy: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private clock: number = -1;
  private tick: number = 0;
  private submitAttempted: boolean = false;
  private disposed: boolean = false;

  aboutToAppear(): void {
    this.examId = this.param.examId ? this.param.examId : '';
    this.load();
  }

  aboutToDisappear(): void {
    this.disposed = true;
    this.stopClock();
    AppStore.setSimQuiet(false);
  }

  onAuthChange(): void {
    this.stopClock();
    this.papers = [];
    this.paper = undefined;
    this.submitAttempted = false;
    this.msg = '';
    this.load();
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async load(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务。';
      return;
    }
    const gen = AppStore.authGen;
    try {
      const ex = await api.exams();
      if (!this.examId) {
        this.examId = ex.current_exam_id ? ex.current_exam_id : (ex.exams.length > 0 ? ex.exams[0].id : '');
      }
      const ps = await api.papers();
      if (gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.papers = ps.simulations;
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    }
  }

  private stopClock(): void {
    if (this.clock >= 0) {
      clearInterval(this.clock);
      this.clock = -1;
    }
  }

  // 恢复显示时：先向服务端校准剩余时间与状态，再决定是否启停计时。
  private async resync(): Promise<void> {
    const api = this.api();
    if (!api || !this.paper) {
      return;
    }
    const gen = AppStore.authGen;
    try {
      const p = await api.paper(this.paper!.id);
      if (gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.paper = p;
      this.remaining = p.remaining_seconds;
      if (p.status === 'draft') {
        this.submitAttempted = false;
        AppStore.setSimQuiet(true);
        this.startClock();
      } else {
        this.stopClock();
        AppStore.setSimQuiet(false);
        this.submitAttempted = false;
      }
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = '暂时无法校准考试剩余时间，联网后返回本页会自动重试。';
      }
    }
  }

  private startClock(): void {
    this.stopClock();
    this.tick = 0;
    this.clock = setInterval(() => {
      if (!this.paper || this.paper!.status !== 'draft') {
        return;
      }
      this.remaining = Math.max(0, this.remaining - 1);
      this.tick = this.tick + 1;
      if (this.remaining === 0 && !this.submitAttempted && !this.busy) {
        // 到期只提交一次；若离线失败不无限重试，待返回/联网后由 onShown 校准。
        this.submitAttempted = true;
        this.submitPaper();
      } else if (this.tick % 30 === 0 && !this.busy) {
        this.refreshPaper();
      }
    }, 1000);
  }

  private async refreshPaper(): Promise<void> {
    const api = this.api();
    if (!api || !this.paper) {
      return;
    }
    const gen = AppStore.authGen;
    try {
      const p = await api.paper(this.paper!.id);
      if (gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.paper = p;
      this.remaining = p.remaining_seconds;
      if (p.status !== 'draft') {
        this.stopClock();
        AppStore.setSimQuiet(false);
      }
    } catch (e) {
      // 保留显示，返回本页时再校准
    }
  }

  private async createPaper(): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    if (!this.examId) {
      this.msg = '请先选择考试';
      return;
    }
    this.busy = true;
    const gen = AppStore.authGen;
    try {
      const p = await api.createPaper(this.examId, this.count, this.duration);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.paper = p;
      this.itemIndex = 0;
      AppStore.setSimQuiet(false);
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      this.busy = false;
    }
  }

  private async openPaper(id: string): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    this.busy = true;
    const gen = AppStore.authGen;
    try {
      const p = await api.paper(id);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.paper = p;
      this.remaining = p.remaining_seconds;
      this.itemIndex = 0;
      if (p.status === 'draft') {
        this.submitAttempted = false;
        AppStore.setSimQuiet(true);
        this.startClock();
      } else {
        AppStore.setSimQuiet(false);
      }
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      this.busy = false;
    }
  }

  private async fillPaper(): Promise<void> {
    const api = this.api();
    if (!api || !this.paper) {
      return;
    }
    this.busy = true;
    const gen = AppStore.authGen;
    try {
      const p = await api.fillPaper(this.paper!.id);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.paper = p.paper;
      this.msg = this.paper!.missing_count ? '本次保存了部分题目，可继续补齐缺口。' : '试卷准备好了，点击开始才会计时。';
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      this.busy = false;
    }
  }

  private async beginPaper(): Promise<void> {
    const api = this.api();
    if (!api || !this.paper) {
      return;
    }
    this.busy = true;
    const gen = AppStore.authGen;
    try {
      const p = await api.startPaper(this.paper!.id);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.paper = p;
      this.remaining = p.remaining_seconds;
      this.submitAttempted = false;
      AppStore.setSimQuiet(true);
      this.startClock();
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      this.busy = false;
    }
  }

  private async paperAnswer(index: number): Promise<void> {
    const api = this.api();
    if (!api || !this.paper) {
      return;
    }
    this.busy = true;
    const gen = AppStore.authGen;
    try {
      const item = this.paper!.items[this.itemIndex];
      const p = await api.savePaperAnswer(this.paper!.id, item.id, index);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.paper = p.paper;
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      this.busy = false;
    }
  }

  private async submitPaper(): Promise<void> {
    const api = this.api();
    if (!api || !this.paper) {
      return;
    }
    this.busy = true;
    const gen = AppStore.authGen;
    try {
      const p = await api.submitPaper(this.paper!.id);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.paper = p;
      this.stopClock();
      AppStore.setSimQuiet(false);
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      this.busy = false;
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

  build() {
    NavDestination() {
      Column() {
        Row({ space: 10 }) {
          Button('← 返回').fontSize(13).height(38).onClick(() => { this.stopClock(); this.stack.pop(); })
          Text('模拟考场').fontSize(18).fontWeight(FontWeight.Bold).layoutWeight(1);
        }.width('100%').padding({ left: 12, right: 12, top: 10, bottom: 8 })
        if (this.msg) {
          Text(this.msg).fontSize(12).fontColor('#AF5B4A').padding({ left: 12, right: 12 });
        }
        Scroll() {
          Column({ space: 12 }) {
            if (!this.paper) {
              Text('当前考试：' + (this.examId ? this.examId : '未选择')).fontSize(13).fontColor('#5C7A66').width('100%');
              Row({ space: 12 }) {
                Text('题数').fontSize(13);
                Counter() {
                  Text(this.count.toString()).fontSize(16);
                }.onInc(() => { this.count = Math.min(20, this.count + 1); }).onDec(() => { this.count = Math.max(1, this.count - 1); })
                Text('时长').fontSize(13);
                Counter() {
                  Text(this.duration.toString() + ' 分钟').fontSize(14);
                }.onInc(() => { this.duration = Math.min(120, this.duration + 5); }).onDec(() => { this.duration = Math.max(5, this.duration - 5); })
              }.width('100%')
              Button('准备模拟卷').height(46).width('100%').enabled(!this.busy).onClick(() => { this.createPaper(); });
              Text('进行中的模拟卷').fontSize(15).fontWeight(FontWeight.Bold).width('100%');
              ForEach(this.papers, (p: Paper) => {
                Row({ space: 12 }) {
                  Column({ space: 6 }) {
                    Text(p.title).fontSize(15);
                    Text(this.label(p.status) + ' · ' + p.question_count + ' 题').fontSize(12).fontColor('#748B7A');
                  }.alignItems(HorizontalAlign.Start).layoutWeight(1)
                  Button('打开').height(38).fontSize(12).onClick(() => { this.openPaper(p.id); });
                }.width('100%').padding(14).backgroundColor(Color.White).borderRadius(10)
              }, (p: Paper) => p.id)
            } else {
              Row() {
                Text(this.paper!.title).fontSize(16).fontWeight(FontWeight.Bold).layoutWeight(1);
                Text(this.label(this.paper!.status)).fontSize(12).fontColor('#157F63');
              }.width('100%')
              if (this.paper!.status === 'preparing') {
                Text('已准备 ' + this.paper!.question_count + '/' + this.paper!.target_count + ' 题；准备期间不计时。').fontSize(13).width('100%');
                Button('生成缺少的题目（每次 1 题）').height(44).width('100%').enabled(!this.busy).onClick(() => { this.fillPaper(); });
              }
              if (this.paper!.status === 'ready') {
                Text('试卷准备好了，可以开始。').fontSize(13).width('100%');
                Button('开始考试').height(46).width('100%').enabled(!this.busy).onClick(() => { this.beginPaper(); });
              }
              if (this.paper!.status === 'draft' || this.paper!.status === 'submitted') {
                if (this.paper!.status === 'draft') {
                  Text('剩余 ' + Math.floor(this.remaining / 60) + ':' + (this.remaining % 60).toString().padStart(2, '0')).fontSize(24).fontColor('#157F63').width('100%');
                  Text('考试中关闭提示与陪伴互动；答案自动保存。').fontSize(11).fontColor('#748B7A').width('100%');
                } else {
                  Text('得分 ' + this.paper!.score).fontSize(26).fontColor('#157F63').width('100%');
                }
                if (this.paper!.items.length > 0) {
                  Text('第 ' + (this.itemIndex + 1) + ' / ' + this.paper!.items.length + ' 题').fontSize(12).fontColor('#748B7A').width('100%');
                  Text(this.paper!.items[this.itemIndex].stem).fontSize(16).lineHeight(24).width('100%');
                  ForEach(this.paper!.items[this.itemIndex].options, (opt: string, index: number) => {
                    Button(String.fromCharCode(65 + index) + '  ' + opt).height(46).width('100%').fontSize(14)
                      .fontColor(this.paper!.items[this.itemIndex].selected_index === index ? '#FFFFFF' : '#294D36')
                      .backgroundColor(this.paper!.items[this.itemIndex].selected_index === index ? '#157F63' : '#FFFFFF')
                      .enabled(this.paper!.status === 'draft' && !this.busy)
                      .onClick(() => { this.paperAnswer(index); });
                  }, (opt: string, index: number) => index.toString())
                  Row({ space: 12 }) {
                    Button('上一题').height(40).layoutWeight(1).enabled(this.itemIndex > 0).onClick(() => { this.itemIndex = this.itemIndex - 1; });
                    Button('下一题').height(40).layoutWeight(1).enabled(this.itemIndex < this.paper!.items.length - 1).onClick(() => { this.itemIndex = this.itemIndex + 1; });
                  }.width('100%')
                  if (this.paper!.status === 'submitted') {
                    Text(this.paper!.items[this.itemIndex].explanation ? this.paper!.items[this.itemIndex].explanation : '未作答').fontSize(13).lineHeight(20).width('100%');
                    Text('第 ' + this.paper!.items[this.itemIndex].page_no + ' 页：' + this.paper!.items[this.itemIndex].evidence_quote).fontSize(11).fontColor('#748B7A').width('100%');
                  }
                }
                if (this.paper!.status === 'draft') {
                  Button('交卷并查看结果').height(46).width('100%').enabled(!this.busy).onClick(() => {
                    this.getUIContext().showAlertDialog({
                      title: '现在交卷？',
                      message: '未作答题目将按未答记录。',
                      primaryButton: { value: '继续答题', action: () => {} },
                      secondaryButton: { value: '确认交卷', action: () => { this.submitPaper(); } }
                    });
                  });
                }
              }
              Button('返回列表').height(40).width('100%').onClick(() => { this.stopClock(); AppStore.setSimQuiet(false); this.paper = undefined; });
            }
          }.width('100%').padding(12)
        }.layoutWeight(1).scrollBar(BarState.Off).align(Alignment.Top)
      }.width('100%').height('100%').backgroundColor('#F3F6F4')
    }
    .hideTitleBar(true)
    .onShown(() => { if (this.paper) { this.resync(); } })
    .onHidden(() => { this.stopClock(); })
  }
}