import { AppStore, statusLabel, statusColor } from '../common/AppStore';
import { StudyApi, Question, Answer } from '../common/StudyApi';

// 练习页：打开仅 GET 已有题目（不调用模型出题），只有点击“生成一题/换一题”才 POST。
// 质量标记：rejected/needs_review 会明确标注且不当作正常新练习推荐；历史仍可查看/作答。
// 使用 seq + authGen 隔离；作答成功回调父页刷新头部状态。
@Component
export struct PracticeTab {
  materialId: string = '';
  nodeId: string = '';
  nodeTitle: string = '';
  pageNo: number = 1;
  evidenceQuote: string = '';
  @Prop status: string = '';
  legacy: boolean = false;
  onAnswered: () => void = () => {};
  @State active: Question | undefined = undefined;
  @State selected: number = -1;
  @State result: Answer | undefined = undefined;
  @State loading: boolean = false;
  @State answerLoading: boolean = false;
  @State hintLoading: boolean = false;
  @State hintLevel: number = 0;
  @State generating: boolean = false;
  @State hintText: string = '';
  @State hintUsed: boolean = false;
  @State errorMsg: string = '';
  @State loadFailed: boolean = false;
  @State qualityNote: string = '';
  @State favMsg: string = '';
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private seq: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void {
    if (this.legacy) {
      return;
    }
    this.load();
  }

  aboutToDisappear(): void {
    this.disposed = true;
  }

  onAuthChange(): void {
    this.active = undefined;
    this.result = undefined;
    this.selected = -1;
    this.hintText = '';
    this.hintLevel = 0;
    this.qualityNote = '';
    this.favMsg = '';
    this.load();
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private flagged(q: Question): boolean {
    return q.quality_status === 'rejected' || q.quality_status === 'needs_review';
  }

  private applyAnswered(q: Question): void {
    this.active = q;
    this.favMsg = '';
    this.qualityNote = this.flagged(q) ? (q.quality_note ? q.quality_note : (q.quality_status ? q.quality_status : '质量标记')) : '';
    if (q.answered) {
      this.selected = q.selected_index !== undefined ? q.selected_index : -1;
      const a: Answer = {
        correct: q.correct ? q.correct : false,
        correct_index: q.correct_index !== undefined ? q.correct_index : 0,
        explanation: q.explanation ? q.explanation : '',
        page_no: q.page_no,
        evidence_quote: q.evidence_quote
      };
      this.result = a;
    } else {
      this.selected = -1;
      this.result = undefined;
    }
  }

  private async load(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.errorMsg = '还没有连接服务，请先到“我的”连接。';
      return;
    }
    const gen = AppStore.authGen;
    const my = ++this.seq;
    this.loading = true;
    this.loadFailed = false;
    this.errorMsg = '';
    this.hintText = '';
    this.hintUsed = false;
    this.hintLevel = 0;
    this.active = undefined;
    this.result = undefined;
    this.selected = -1;
    this.qualityNote = '';
    try {
      const res = await api.listQuestions(this.materialId, this.nodeId);
      if (my !== this.seq || gen !== AppStore.authGen || this.disposed) {
        return;
      }
      let okUnanswered: Question | undefined = undefined;
      let okAny: Question | undefined = undefined;
      let flaggedAny: Question | undefined = undefined;
      for (let i = 0; i < res.questions.length; i++) {
        const q = res.questions[i];
        if (this.flagged(q)) {
          if (!flaggedAny) {
            flaggedAny = q;
          }
        } else {
          if (!q.answered && !okUnanswered) {
            okUnanswered = q;
          }
          if (!okAny) {
            okAny = q;
          }
        }
      }
      const pick = okUnanswered ? okUnanswered : (okAny ? okAny : flaggedAny);
      if (pick) {
        this.applyAnswered(pick);
      }
    } catch (e) {
      if (my === this.seq && gen === AppStore.authGen) {
        this.loadFailed = true;
        this.errorMsg = (e as Error).message;
      }
    } finally {
      if (my === this.seq) {
        this.loading = false;
      }
    }
  }

  private async generate(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.errorMsg = '还没有连接服务。';
      return;
    }
    const gen = AppStore.authGen;
    const my = ++this.seq;
    this.generating = true;
    this.errorMsg = '';
    this.hintText = '';
    this.hintUsed = false;
    this.hintLevel = 0;
    this.result = undefined;
    this.selected = -1;
    this.qualityNote = '';
    try {
      const res = await api.generateQuestion(this.materialId, this.nodeId);
      if (my !== this.seq || gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.applyAnswered(res.question);
    } catch (e) {
      if (my === this.seq && gen === AppStore.authGen) {
        this.errorMsg = (e as Error).message;
      }
    } finally {
      if (my === this.seq) {
        this.generating = false;
      }
    }
  }

  private async submit(): Promise<void> {
    const api = this.api();
    if (!api || !this.active || this.selected < 0 || this.result) {
      return;
    }
    const gen = AppStore.authGen;
    const my = this.seq;
    this.answerLoading = true;
    this.errorMsg = '';
    try {
      const a = await api.answer(this.active!.id, this.selected, this.hintUsed);
      if (my !== this.seq || gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.result = a;
      const q = this.active!;
      const updated: Question = {
        id: q.id, stem: q.stem, options: q.options, page_no: q.page_no, evidence_quote: q.evidence_quote,
        answered: true, selected_index: this.selected, correct: a.correct, quality_status: q.quality_status, quality_note: q.quality_note
      };
      this.active = updated;
      // 真实作答成功后向服务端确认纪念；失败不伪造成长（不增加模型调用）
      try {
        await api.companionEvent('first_answer', '{}');
        AppStore.bumpCompanion();
      } catch (e2) {
        // 纪念确认失败不影响作答结果
      }
      try {
        await api.companionEvent('learning_event', JSON.stringify({ correct: a.correct }));
      } catch (e2) {
        // 学习事件确认失败忽略
      }
      this.onAnswered();
    } catch (e) {
      if (my === this.seq && gen === AppStore.authGen) {
        this.errorMsg = (e as Error).message;
      }
    } finally {
      if (my === this.seq) {
        this.answerLoading = false;
      }
    }
  }

  private async hint(): Promise<void> {
    const api = this.api();
    if (!api || !this.active) {
      return;
    }
    const gen = AppStore.authGen;
    const level = this.hintLevel >= 3 ? 3 : this.hintLevel + 1;
    this.hintLoading = true;
    try {
      const r = await api.hint(this.materialId, this.nodeId, this.active!.id, level);
      if (gen !== AppStore.authGen || this.disposed) {
        return;
      }
      const fb = r.answer;
      const text = fb.hint ? fb.hint : (fb.answer ? fb.answer : '可以在原文中找一找关键条件。');
      this.hintText = '提示 ' + level.toString() + '/3：' + text;
      this.hintLevel = level;
      this.hintUsed = true;
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.errorMsg = (e as Error).message;
      }
    } finally {
      this.hintLoading = false;
    }
  }

  // 收藏解析快照：包含题干、正确选项文本、解析，避免只存一句结论而失去题目上下文。
  private async favExplain(): Promise<void> {
    const api = this.api();
    if (!api || !this.active || !this.result) {
      return;
    }
    const q = this.active!;
    const r = this.result!;
    const letter = String.fromCharCode(65 + r.correct_index);
    const correctOpt = (q.options && q.options.length > r.correct_index) ? q.options[r.correct_index] : '';
    let optLines = '';
    for (let i = 0; i < q.options.length; i++) {
      optLines = optLines + String.fromCharCode(65 + i) + '. ' + q.options[i] + (i < q.options.length - 1 ? '；' : '');
    }
    const body = '收藏解析｜题干：' + q.stem + '｜选项：' + optLines + '｜正确答案：' + letter + '. ' + correctOpt + '｜解析：' + r.explanation + '｜原页：第 ' + r.page_no + ' 页 · ' + r.evidence_quote;
    const gen = AppStore.authGen;
    try {
      await api.createNote(this.materialId, this.nodeId, r.page_no, r.evidence_quote, body, 'favorite', 'solution');
      if (gen !== AppStore.authGen) {
        return;
      }
      this.favMsg = '已收藏本题解析（含题干 / 正确项 / 解析）。';
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.favMsg = (e as Error).message;
      }
    }
  }

  private optionBg(i: number): string {
    if (this.result) {
      if (i === this.result.correct_index) {
        return '#E4F2EA';
      }
      if (i === this.selected) {
        return '#FBEAEA';
      }
      return '#FFFFFF';
    }
    return this.selected === i ? '#365FC1' : '#FFFFFF';
  }

  private optionFg(i: number): string {
    if (!this.result) {
      return this.selected === i ? '#FFFFFF' : '#26344B';
    }
    return '#26344B';
  }

  build() {
    if (this.legacy) {
      Column() {
        Text('一次函数固定示例保留在旧诊断地图；新材料请用 AI 出题。').fontSize(13).fontColor('#626F84');
      }.padding(16).width('100%');
    } else {
      Scroll() {
        Column({ space: 12 }) {
          Row() {
            Text('专项练习').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').layoutWeight(1);
            Text(statusLabel(this.status)).fontSize(13).fontColor(statusColor(this.status));
          }.width('100%')

          if (this.qualityNote) {
            Text('质量标记：' + this.qualityNote).fontSize(12).lineHeight(19).fontColor('#9A6200').padding(9).backgroundColor('#FDF1DC').borderRadius(8).width('100%');
          }
          if (this.loading && !this.active) {
            Text('正在读取已保存题目…').fontSize(14).fontColor('#626F84').width('100%');
          }
          if (this.errorMsg) {
            Text(this.errorMsg).fontSize(14).fontColor('#AF5B4A').lineHeight(21).width('100%');
          }
          if (this.loadFailed && !this.loading) {
            Row() {
              Button('重新读取已保存题目', { type: ButtonType.Normal }).height(44).fontSize(14)
                .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.load(); });
            }.width('100%')
          }

          if (!this.active && !this.loading && !this.loadFailed) {
            Text('基于「' + this.nodeTitle + '」的材料原文生成一道四选一题。点击下方按钮才会调用模型出题。').fontSize(14).fontColor('#626F84').lineHeight(21).width('100%');
            Button(this.generating ? 'AI 出题中…' : '生成一题', { type: ButtonType.Normal }).height(46).width('100%')
              .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
              .enabled(!this.generating).onClick(() => { this.generate(); });
          }

          if (this.active) {
            Text(this.active!.stem).fontSize(17).fontWeight(FontWeight.Medium).lineHeight(27).fontColor('#26344B').width('100%');
            ForEach(this.active!.options, (opt: string, index: number) => {
              if (this.result) {
                Row({ space: 10 }) {
                  Text(String.fromCharCode(65 + index)).fontSize(13).fontWeight(FontWeight.Bold)
                    .fontColor(this.optionFg(index)).width(22).textAlign(TextAlign.Center);
                  Text(opt).fontSize(15).lineHeight(23).fontColor(this.optionFg(index))
                    .layoutWeight(1).textAlign(TextAlign.Start);
                }.width('100%').padding({ left: 14, right: 14, top: 11, bottom: 11 })
                  .alignItems(VerticalAlign.Top).constraintSize({ minHeight: 46 }).borderRadius(10)
                  .backgroundColor(this.optionBg(index)).id('practice-result-option-' + index.toString())
              } else {
                Button({ type: ButtonType.Normal }) {
                  Row({ space: 10 }) {
                    Text(String.fromCharCode(65 + index)).fontSize(13).fontWeight(FontWeight.Bold)
                      .fontColor(this.optionFg(index)).width(22).textAlign(TextAlign.Center);
                    Text(opt).fontSize(15).lineHeight(23).fontColor(this.optionFg(index))
                      .layoutWeight(1).textAlign(TextAlign.Start);
                  }.width('100%').padding({ left: 14, right: 14, top: 11, bottom: 11 }).alignItems(VerticalAlign.Top)
                }
                .width('100%').constraintSize({ minHeight: 46 }).borderRadius(10)
                .backgroundColor(this.optionBg(index)).onClick(() => { this.selected = index; });
              }
            }, (opt: string, index: number) => index.toString())
            Row({ space: 8 }) {
              Button(this.answerLoading ? '提交中…' : '提交答案', { type: ButtonType.Normal }).height(46).layoutWeight(1)
                .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
                .enabled(this.selected >= 0 && !this.answerLoading && !this.result).onClick(() => { this.submit(); });
              Button('换一题', { type: ButtonType.Normal }).height(46).width(96).fontSize(14)
                .backgroundColor(Color.Transparent).fontColor('#365FC1')
                .enabled(!this.generating && !this.answerLoading).onClick(() => { this.generate(); });
            }.width('100%')
            Row() {
              Button(this.hintLoading ? '正在生成提示…' : (this.hintLevel >= 3 ? '提示已到第 3 级' : '给我一点提示（' + (this.hintLevel + 1).toString() + '/3，不显示答案）'), { type: ButtonType.Normal })
                .height(44).fontSize(14).backgroundColor(Color.Transparent).fontColor('#365FC1')
                .enabled(!this.hintLoading && !this.result && this.hintLevel < 3).onClick(() => { this.hint(); });
            }.width('100%')
            if (this.hintText) {
              Text(this.hintText).fontSize(14).lineHeight(22).padding(12).backgroundColor('#FFF6DF').borderRadius(10).width('100%');
            }
            if (this.result) {
              Text(this.result.correct ? '✓ 回答正确' : ('✗ 回答错误，正确答案是 ' + String.fromCharCode(65 + this.result.correct_index)))
                .fontSize(16).fontWeight(FontWeight.Bold)
                .fontColor(this.result.correct ? '#365FC1' : '#AF5B4A').width('100%');
              Text('解析：' + this.result.explanation).fontSize(15).lineHeight(25).fontColor('#26344B').width('100%');
              Text('出处：第 ' + this.result.page_no + ' 页 · ' + this.result.evidence_quote).fontSize(13).fontColor('#626F84').lineHeight(20).width('100%');
              Row() {
                Button('收藏本题解析（含题干/正确项/解析）', { type: ButtonType.Normal }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.favExplain(); });
              }.width('100%')
              if (this.favMsg) {
                Text(this.favMsg).fontSize(13).fontColor('#626F84').lineHeight(20).width('100%');
              }
            }
          }
        }.width('100%').padding({ left: 20, right: 20, top: 8, bottom: 24 })
      }.width('100%').height('100%').scrollBar(BarState.Off).align(Alignment.Top)
    }
  }
}