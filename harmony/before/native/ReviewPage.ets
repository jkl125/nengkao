import { AppStore, StudyParam, MockParam, makeEmpty } from '../common/AppStore';
import { StudyApi, Mistake, Exam } from '../common/StudyApi';

@Component
export struct ReviewPage {
  stack: NavPathStack = new NavPathStack();
  @State mistakes: Mistake[] = [];
  @State resolved: number = 0;
  @State examId: string = '';
  @State msg: string = '';
  @State busy: boolean = false;
  @State connected: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;

  onAuthChange(): void {
    this.mistakes = [];
    this.resolved = 0;
    this.examId = '';
    this.load();
  }

  aboutToAppear(): void {
    this.load();
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async load(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.connected = false;
      return;
    }
    const gen = AppStore.authGen;
    this.busy = true;
    try {
      const ex = await api.exams();
      const m = await api.mistakes();
      if (gen !== AppStore.authGen) {
        return;
      }
      this.examId = ex.current_exam_id ? ex.current_exam_id : (ex.exams.length > 0 ? ex.exams[0].id : '');
      this.mistakes = m.mistakes;
      this.resolved = m.resolved.length;
      this.connected = true;
      this.msg = '';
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

  private openMock(): void {
    const p: MockParam = { examId: this.examId };
    this.stack.pushPathByName('mock', p);
  }

  private openNode(mid: string, nid: string): void {
    const p: StudyParam = { materialId: mid, nodeId: nid, tab: 'practice', source: 'review' };
    this.stack.pushPathByName('study', p);
  }

  build() {
    Scroll() {
      Column({ space: 14 }) {
        Text('复习与模拟').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#173F31').width('100%');
        Text('已解决错题 ' + this.resolved + ' 题；每个人的记录分别保存。').fontSize(13).fontColor('#748B7A').width('100%');
        if (!this.connected) {
          Text('还没有连接能考服务。请到“我的”填写服务地址并登录。').fontSize(14).fontColor('#7D8F7D').padding(20).width('100%');
        } else {
          Row({ space: 10 }) {
            Button('进入模拟考场').height(48).layoutWeight(1).onClick(() => { this.openMock(); })
            Button('学习记录/小结').height(48).layoutWeight(1).onClick(() => { this.stack.pushPathByName('records', makeEmpty('review')); })
          }.width('100%')
          Text('错题回顾').fontSize(18).fontWeight(FontWeight.Bold).width('100%');
          if (this.mistakes.length === 0) {
            Text('暂时没有待复习错题。').fontSize(14).fontColor('#7D8F7D').padding(20).width('100%');
          }
          ForEach(this.mistakes, (m: Mistake) => {
            Column({ space: 10 }) {
              Text(m.stem).fontSize(15).lineHeight(24);
              Text(m.node_title + ' · 第 ' + m.page_no + ' 页').fontSize(12).fontColor('#718574');
              Button('练一题巩固').height(40).onClick(() => { this.openNode(m.material_id, m.node_id); });
            }.alignItems(HorizontalAlign.Start).padding(16).backgroundColor(Color.White).borderRadius(12).width('100%')
          }, (m: Mistake) => m.question_id)
          if (this.msg) {
            Text(this.msg).fontSize(12).fontColor('#AF5B4A');
          }
        }
      }.width('100%').padding({ left: 18, right: 18, top: 18, bottom: 28 })
    }.width('100%').height('100%').backgroundColor('#F3F6F4').scrollBar(BarState.Off).align(Alignment.Top)
  }
}