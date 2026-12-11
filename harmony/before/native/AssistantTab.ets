import { AppStore } from '../common/AppStore';
import { StudyApi, AssistantFeedback, Citation, AssistantHistoryMessage } from '../common/StudyApi';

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
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void {
    this.loadHistory();
  }

  aboutToDisappear(): void {
    this.disposed = true;
  }

  onAuthChange(): void {
    this.feedback = undefined;
    this.input = '';
    this.msg = '';
    this.favMsg = '';
    this.history = [];
    this.showHistory = false;
    this.historyMsg = '';
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async loadHistory(): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const gen = AppStore.authGen;
    try {
      const r = await api.assistantHistory(this.materialId, this.nodeId);
      if (gen !== AppStore.authGen || this.disposed) { return; }
      this.history = r.messages;
      this.historyMsg = '';
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.historyMsg = (e as Error).message;
      }
    }
  }

  private async send(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务。';
      return;
    }
    if (!this.input.trim()) {
      this.msg = '先写一点内容再发送。';
      return;
    }
    const gen = AppStore.authGen;
    this.loading = true;
    this.msg = '';
    this.favMsg = '';
    this.feedback = undefined;
    try {
      const r = await api.askAssistant(this.materialId, this.nodeId, this.input, this.mode);
      if (gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.feedback = r.answer;
      this.loadHistory();
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      this.loading = false;
    }
  }

  // 收藏某条引用：页码使用 citation.page_no，且保留引用与回答上下文。
  private async favCitation(c: Citation): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    const ans = this.feedback && this.feedback.answer ? this.feedback.answer : (this.feedback && this.feedback.summary ? this.feedback.summary : '');
    const body = '收藏回答引用｜回答：' + ans + '｜来源第 ' + c.page_no + ' 页：' + c.quote;
    const gen = AppStore.authGen;
    try {
      await api.createNote(this.materialId, this.nodeId, c.page_no, c.quote, body, 'favorite', 'answer');
      if (gen !== AppStore.authGen) {
        return;
      }
      this.favMsg = '已收藏该引用（来源第 ' + c.page_no + ' 页）。';
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.favMsg = (e as Error).message;
      }
    }
  }

  build() {
    Scroll() {
      Column({ space: 12 }) {
        Text('学习助手').fontSize(16).fontWeight(FontWeight.Bold).width('100%');
        Text('助手只依据本材料回答，不直接改变掌握度；模拟考试进行中，该考点的提问、提示与讲解会按后端规则关闭。').fontSize(11).fontColor('#748B7A').lineHeight(18).width('100%');
        Button(this.showHistory ? '收起历史对话' : ('查看历史对话（' + this.history.length.toString() + '）')).height(36).width('100%').backgroundColor('#EEF4FF').fontColor('#2F416B').onClick(() => { this.showHistory = !this.showHistory; if (this.showHistory) { this.loadHistory(); } });
        Row({ space: 8 }) {
          Button('自由提问').height(38).layoutWeight(1)
            .backgroundColor(this.mode === 'ask' ? '#157F63' : '#E7EEE9').fontColor(this.mode === 'ask' ? '#FFFFFF' : '#3E5A4B')
            .onClick(() => { this.mode = 'ask'; })
          Button('我来讲一遍').height(38).layoutWeight(1)
            .backgroundColor(this.mode === 'explain' ? '#157F63' : '#E7EEE9').fontColor(this.mode === 'explain' ? '#FFFFFF' : '#3E5A4B')
            .onClick(() => { this.mode = 'explain'; })
        }.width('100%')
        TextArea({ placeholder: this.mode === 'ask' ? '你想问什么？' : '用自己的话讲一讲这个考点', text: this.input }).height(120).onChange((v: string) => { this.input = v; }).width('100%');
        Button(this.loading ? '正在整理…' : '发送').height(44).width('100%').enabled(!this.loading && this.input.trim().length > 0).onClick(() => { this.send(); });
        if (this.msg) {
          Text(this.msg).fontSize(13).fontColor('#AF5B4A').width('100%');
        }
        if (this.favMsg) {
          Text(this.favMsg).fontSize(11).fontColor('#607C65').width('100%');
        }
        if (this.feedback) {
          Column({ space: 8 }) {
            if (this.feedback!.answer) {
              Text(this.feedback!.answer).fontSize(14).lineHeight(24).width('100%');
            }
            if (this.feedback!.summary) {
              Text(this.feedback!.summary).fontSize(14).lineHeight(24).width('100%');
            }
            if (this.feedback!.correct_points) {
              ForEach(this.feedback!.correct_points, (t: string) => {
                Text('理解到位：' + t).fontSize(13).fontColor('#157F63').width('100%');
              }, (t: string, i: number) => i.toString())
            }
            if (this.feedback!.missing_points) {
              ForEach(this.feedback!.missing_points, (t: string) => {
                Text('可以补充：' + t).fontSize(13).width('100%');
              }, (t: string, i: number) => i.toString())
            }
            if (this.feedback!.correction_points) {
              ForEach(this.feedback!.correction_points, (t: string) => {
                Text('需要修正：' + t).fontSize(13).fontColor('#AF5B4A').width('100%');
              }, (t: string, i: number) => i.toString())
            }
            if (this.feedback!.citations && this.feedback!.citations!.length > 0) {
              Text('原文引用（可逐条收藏，页码取自该引用）。').fontSize(11).fontColor('#748B7A').width('100%');
              ForEach(this.feedback!.citations!, (c: Citation) => {
                Row({ space: 8 }) {
                  Text('第 ' + c.page_no + ' 页：“' + c.quote + '”').fontSize(12).fontColor('#768A76').lineHeight(18).layoutWeight(1);
                  Button('查看原页').height(32).fontSize(11).backgroundColor('#EEF4FF').fontColor('#2F416B').onClick(() => { this.onOpenPage(c.page_no); });
                  Button('收藏').height(32).fontSize(11).onClick(() => { this.favCitation(c); });
                }.width('100%').padding(8).backgroundColor('#F7F9FF').borderRadius(8)
              }, (c: Citation, i: number) => i.toString())
            } else {
              Text('本回答未给出可收藏的原文引用。').fontSize(11).fontColor('#748B7A').width('100%');
            }
          }.alignItems(HorizontalAlign.Start).width('100%')
        }
        if (this.showHistory) {
          Column({ space: 6 }) {
            Text('历史对话（同账号重新打开仍可找回）').fontSize(11).fontColor('#748B7A').width('100%');
            if (this.historyMsg) {
              Row({ space: 6 }) {
                Text(this.historyMsg).fontSize(11).fontColor('#AF5B4A').layoutWeight(1);
                Button('重试').height(30).fontSize(11).onClick(() => { this.historyMsg = ''; this.loadHistory(); });
              }.width('100%')
            }
            if (this.history.length === 0) {
              Text('还没有历史对话。').fontSize(12).fontColor('#748B7A').width('100%');
            }
            ForEach(this.history.slice(-10), (m: AssistantHistoryMessage) => {
              Column({ space: 3 }) {
                Text((m.role === 'assistant' ? '助手' : '我') + ' · ' + (m.mode === 'hint' ? '提示' : (m.mode === 'explain' ? '讲解' : '提问'))).fontSize(11).fontColor('#748B7A');
                Text(m.content).fontSize(12).lineHeight(18).width('100%').maxLines(4).textOverflow({ overflow: TextOverflow.Ellipsis });
              }.alignItems(HorizontalAlign.Start).width('100%').padding(9).backgroundColor('#F7F9FF').borderRadius(8)
            }, (m: AssistantHistoryMessage) => m.id)
          }.width('100%')
        }
      }.width('100%').padding(16)
    }.width('100%').height('100%').scrollBar(BarState.Off).align(Alignment.Top)
  }
}