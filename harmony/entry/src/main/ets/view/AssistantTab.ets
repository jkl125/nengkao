import { AppStore } from '../common/AppStore';
import { StudyApi, AssistantFeedback, Citation, AssistantHistoryMessage } from '../common/StudyApi';
import { citationPageNo, citationText, recoveryText, samePageIdentity } from './StudyPageRecovery';

// 助手页：自由提问 / 我来讲一遍。收藏回答引用时使用对应 citation.page_no（跨页回答不错绑当前页）。
@Component
export struct AssistantTab {
  materialId: string = '';
  nodeId: string = '';
  onOpenPage: (pageNo: number) => void = () => {};
  @State input: string = '';
  @State mode: string = 'ask';
  @State feedback: AssistantFeedback | undefined = undefined;
  @State loading: boolean = false;
  @State msg: string = '';
  @State favMsg: string = '';
  @State history: AssistantHistoryMessage[] = [];
  @State showHistory: boolean = false;
  @State historyMsg: string = '';
  @State favBusy: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private disposed: boolean = false;
  private sendSeq: number = 0;
  private histSeq: number = 0;

  aboutToAppear(): void {
    this.disposed = false;
    this.loadHistory(this.materialId, this.nodeId);
  }

  aboutToDisappear(): void {
    this.disposed = true;
    this.sendSeq++;
    this.histSeq++;
  }

  onAuthChange(): void {
    this.sendSeq++;
    this.histSeq++;
    this.loading = false;
    this.feedback = undefined;
    this.input = '';
    this.msg = '';
    this.favMsg = '';
    this.favBusy = false;
    this.history = [];
    this.showHistory = false;
    this.historyMsg = '';
    this.loadHistory(this.materialId, this.nodeId);
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async loadHistory(mid: string, nid: string): Promise<void> {
    const api = this.api();
    if (!api) {
      this.historyMsg = '还没有连接服务，无法加载历史对话。';
      return;
    }
    const gen = AppStore.authGen;
    const my = ++this.histSeq;
    try {
      const r = await api.assistantHistory(mid, nid);
      if (my !== this.histSeq || gen !== AppStore.authGen || this.disposed || !samePageIdentity(mid, nid, this.materialId, this.nodeId)) {
        return;
      }
      this.history = r.messages;
      this.historyMsg = '';
    } catch (e) {
      if (my === this.histSeq && gen === AppStore.authGen && !this.disposed && samePageIdentity(mid, nid, this.materialId, this.nodeId)) {
        this.historyMsg = recoveryText((e as Error).message);
      }
    }
  }

  private async send(): Promise<void> {
    if (this.loading) {
      return;
    }
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务。';
      return;
    }
    const question = this.input.trim();
    if (!question) {
      this.msg = '先写一点内容再发送。';
      return;
    }
    const mid = this.materialId;
    const nid = this.nodeId;
    const mode = this.mode;
    const gen = AppStore.authGen;
    const my = ++this.sendSeq;
    this.loading = true;
    this.msg = '';
    this.favMsg = '';
    this.feedback = undefined;
    try {
      const r = await api.askAssistant(mid, nid, question, mode);
      if (my !== this.sendSeq || gen !== AppStore.authGen || this.disposed || !samePageIdentity(mid, nid, this.materialId, this.nodeId)) {
        return;
      }
      this.feedback = r.answer;
      this.loadHistory(mid, nid);
    } catch (e) {
      if (my === this.sendSeq && gen === AppStore.authGen && !this.disposed && samePageIdentity(mid, nid, this.materialId, this.nodeId)) {
        this.msg = recoveryText((e as Error).message);
      }
    } finally {
      if (my === this.sendSeq) {
        this.loading = false;
      }
    }
  }

  private hasAnswerBody(): boolean {
    const f = this.feedback;
    if (!f) {
      return false;
    }
    if (f.answer && f.answer.length > 0) {
      return true;
    }
    if (f.summary && f.summary.length > 0) {
      return true;
    }
    if (f.hint && f.hint.length > 0) {
      return true;
    }
    return false;
  }

  // 收藏某条引用：页码使用 citation.page_no；无有效页码不收藏、不伪造。
  private async favCitation(c: Citation): Promise<void> {
    if (this.favBusy) {
      return;
    }
    const api = this.api();
    if (!api) {
      this.favMsg = '还没有连接服务。';
      return;
    }
    const page = citationPageNo(c.page_no);
    if (page <= 0) {
      this.favMsg = '这条引用没有有效页码，无法收藏；请在“原文”中核对页码后重试。';
      return;
    }
    const mid = this.materialId;
    const nid = this.nodeId;
    const gen = AppStore.authGen;
    const ans = this.feedback && this.feedback.answer ? this.feedback.answer : (this.feedback && this.feedback.summary ? this.feedback.summary : '');
    const body = '收藏回答引用｜回答：' + ans + '｜来源第 ' + page + ' 页：' + c.quote;
    this.favBusy = true;
    try {
      await api.createNote(mid, nid, page, c.quote, body, 'favorite', 'answer');
      if (gen !== AppStore.authGen || this.disposed || !samePageIdentity(mid, nid, this.materialId, this.nodeId)) {
        return;
      }
      this.favMsg = '已收藏该引用（来源第 ' + page + ' 页）。';
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed && samePageIdentity(mid, nid, this.materialId, this.nodeId)) {
        this.favMsg = recoveryText((e as Error).message);
      }
    } finally {
      if (gen === AppStore.authGen) {
        this.favBusy = false;
      }
    }
  }

  private openCitation(c: Citation): void {
    const page = citationPageNo(c.page_no);
    if (page <= 0) {
      this.msg = '这条引用没有有效物理页码，无法打开原页；请在“原文”中核对。';
      return;
    }
    this.onOpenPage(page);
  }

  @Builder
  modeTab(label: string, value: string) {
    Column({ space: 2 }) {
      Button(label, { type: ButtonType.Normal }).height(44).width('100%').fontSize(15)
        .fontWeight(this.mode === value ? FontWeight.Bold : FontWeight.Normal)
        .backgroundColor(Color.Transparent)
        .fontColor(this.mode === value ? '#26344B' : '#626F84')
        .onClick(() => { this.mode = value; })
      Row().width(this.mode === value ? 24 : 0).height(2).backgroundColor('#365FC1').borderRadius(1)
    }.layoutWeight(1).alignItems(HorizontalAlign.Center)
  }

  build() {
    Scroll() {
      Column({ space: 12 }) {
        Text('学习助手').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
        Text('助手只依据本材料回答，不直接改变掌握度；模拟考试进行中，该考点的提问、提示与讲解会按后端规则关闭。').fontSize(13).fontColor('#626F84').lineHeight(20).width('100%');
        Row() {
          Button(this.showHistory ? '收起历史对话' : ('查看历史对话（' + this.history.length.toString() + '）'), { type: ButtonType.Normal })
            .height(44).fontSize(14).backgroundColor(Color.Transparent).fontColor('#365FC1')
            .onClick(() => { this.showHistory = !this.showHistory; if (this.showHistory) { this.loadHistory(this.materialId, this.nodeId); } });
        }.width('100%')
        Row({ space: 4 }) {
          this.modeTab('自由提问', 'ask')
          this.modeTab('我来讲一遍', 'explain')
        }.width('100%')
        Text(this.mode === 'ask' ? '你的问题' : '你的讲解').fontSize(13).fontColor('#626F84').width('100%');
        TextArea({ placeholder: this.mode === 'ask' ? '写下你想问的内容' : '用自己的话讲一讲这个考点', text: this.input }).height(120).onChange((v: string) => { this.input = v; }).width('100%');
        Button(this.loading ? '正在整理…' : '发送', { type: ButtonType.Normal }).height(46).width('100%')
          .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
          .enabled(!this.loading && this.input.trim().length > 0).onClick(() => { this.send(); });
        if (this.msg) {
          Row({ space: 8 }) {
            Text(this.msg).fontSize(14).fontColor('#AF5B4A').lineHeight(21).layoutWeight(1);
            Button('重试', { type: ButtonType.Normal }).height(44).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor('#365FC1')
              .enabled(!this.loading && this.input.trim().length > 0).onClick(() => { this.send(); });
          }.width('100%')
        }
        if (this.favMsg) {
          Text(this.favMsg).fontSize(13).fontColor('#626F84').lineHeight(20).width('100%');
        }
        if (this.feedback) {
          Column({ space: 8 }) {
            if (this.hasAnswerBody()) {
              if (this.feedback!.answer) {
                Text(this.feedback!.answer).fontSize(15).lineHeight(25).fontColor('#26344B').width('100%');
              }
              if (this.feedback!.summary) {
                Text(this.feedback!.summary).fontSize(15).lineHeight(25).fontColor('#26344B').width('100%');
              }
              if (this.feedback!.hint) {
                Text('提示：' + this.feedback!.hint).fontSize(13).fontColor('#2F7E9A').lineHeight(20).width('100%');
              }
              if (this.feedback!.correct_points) {
                ForEach(this.feedback!.correct_points, (t: string) => {
                  Text('理解到位：' + t).fontSize(13).lineHeight(20).fontColor('#365FC1').width('100%');
                }, (t: string, i: number) => i.toString())
              }
              if (this.feedback!.missing_points) {
                ForEach(this.feedback!.missing_points, (t: string) => {
                  Text('可以补充：' + t).fontSize(13).lineHeight(20).width('100%');
                }, (t: string, i: number) => i.toString())
              }
              if (this.feedback!.correction_points) {
                ForEach(this.feedback!.correction_points, (t: string) => {
                  Text('需要修正：' + t).fontSize(13).lineHeight(20).fontColor('#AF5B4A').width('100%');
                }, (t: string, i: number) => i.toString())
              }
              if (this.feedback!.supported === false) {
                Text('该回答未通过原文引用校验，请结合原文核对后再采用。').fontSize(12).lineHeight(19).fontColor('#AF5B4A').width('100%');
              }
              if (this.feedback!.citations && this.feedback!.citations!.length > 0) {
                Text('原文引用（可逐条收藏，页码取自该引用）。').fontSize(12).fontColor('#626F84').width('100%');
                ForEach(this.feedback!.citations!, (c: Citation) => {
                  Column({ space: 8 }) {
                    Text(citationText(c.page_no, c.quote)).fontSize(13).fontColor('#48537A').lineHeight(20).width('100%');
                    Row({ space: 8 }) {
                      Button('查看原页', { type: ButtonType.Normal }).height(44).layoutWeight(1).fontSize(14)
                        .backgroundColor(Color.Transparent).fontColor('#365FC1')
                        .enabled(citationPageNo(c.page_no) > 0).onClick(() => { this.openCitation(c); });
                      Button('收藏', { type: ButtonType.Normal }).height(44).layoutWeight(1).fontSize(14)
                        .backgroundColor(Color.Transparent).fontColor('#365FC1')
                        .enabled(!this.favBusy && citationPageNo(c.page_no) > 0).onClick(() => { this.favCitation(c); });
                    }.width('100%')
                  }.width('100%').padding(12).backgroundColor('#F7F9FF').borderRadius(10)
                }, (c: Citation, i: number) => i.toString())
              } else {
                Text('本回答未给出可收藏的原文引用。').fontSize(12).lineHeight(19).fontColor('#626F84').width('100%');
              }
            } else {
              Text('这次没有返回可用内容，请重试或换一种问法。').fontSize(13).lineHeight(20).fontColor('#AF5B4A').width('100%');
            }
          }.alignItems(HorizontalAlign.Start).width('100%')
        }
        if (this.showHistory) {
          Column({ space: 6 }) {
            Text('历史对话（同账号重新打开仍可找回）').fontSize(13).fontColor('#626F84').width('100%');
            if (this.historyMsg) {
              Row({ space: 6 }) {
                Text(this.historyMsg).fontSize(13).fontColor('#AF5B4A').layoutWeight(1);
                Button('重试', { type: ButtonType.Normal }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor('#365FC1')
                  .onClick(() => { this.loadHistory(this.materialId, this.nodeId); });
              }.width('100%')
            }
            if (this.history.length === 0 && !this.historyMsg) {
              Text('还没有历史对话。').fontSize(12).fontColor('#626F84').width('100%');
            }
            ForEach(this.history.slice(-10), (m: AssistantHistoryMessage) => {
              Column({ space: 3 }) {
                Text((m.role === 'assistant' ? '助手' : '我') + ' · ' + (m.mode === 'hint' ? '提示' : (m.mode === 'explain' ? '讲解' : '提问'))).fontSize(12).fontColor('#626F84');
                Text(m.content).fontSize(12).lineHeight(18).width('100%').maxLines(4).textOverflow({ overflow: TextOverflow.Ellipsis });
              }.alignItems(HorizontalAlign.Start).width('100%').padding(9).backgroundColor('#F7F9FF').borderRadius(8)
            }, (m: AssistantHistoryMessage) => m.id)
          }.width('100%')
        }
      }.width('100%').padding({ left: 20, right: 20, top: 8, bottom: 24 })
    }.width('100%').height('100%').scrollBar(BarState.Off).align(Alignment.Top)
  }
}