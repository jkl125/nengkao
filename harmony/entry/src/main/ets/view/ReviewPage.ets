import { UiTheme } from './UiTheme';
import { AppStore, StudyParam, MockParam, makeEmpty } from '../common/AppStore';
import { StudyApi, Mistake, Exam } from '../common/StudyApi';
import { recoveryText } from './StudyPageRecovery';

@Component
export struct ReviewPage {
  stack: NavPathStack = new NavPathStack();
  @State mistakes: Mistake[] = [];
  @State resolved: number = 0;
  @State examId: string = '';
  @State examName: string = '';
  @State msg: string = '';
  @State busy: boolean = false;
  @State loading: boolean = false;
  @State connected: boolean = false;
  @State hasService: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private disposed: boolean = false;
  private seq: number = 0;

  onAuthChange(): void {
    this.mistakes = [];
    this.resolved = 0;
    this.examId = '';
    this.examName = '';
    this.msg = '';
    this.load();
  }

  aboutToAppear(): void {
    this.disposed = false;
    this.load();
  }

  aboutToDisappear(): void {
    this.disposed = true;
    this.seq++;
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async load(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.connected = false;
      this.hasService = false;
      this.loading = false;
      return;
    }
    const gen = AppStore.authGen;
    const my = ++this.seq;
    this.hasService = true;
    this.connected = true;
    this.busy = true;
    this.loading = true;
    this.msg = '';
    try {
      const ex = await api.exams();
      const m = await api.mistakes();
      if (my !== this.seq || gen !== AppStore.authGen || this.disposed) {
        return;
      }
      const eid = ex.current_exam_id ? ex.current_exam_id : (ex.exams.length > 0 ? ex.exams[0].id : '');
      let name = '';
      for (let i = 0; i < ex.exams.length; i++) {
        if (ex.exams[i].id === eid) {
          name = ex.exams[i].name;
          break;
        }
      }
      this.examId = eid;
      this.examName = name;
      this.mistakes = m.mistakes;
      this.resolved = m.resolved.length;
      this.msg = '';
    } catch (e) {
      if (my === this.seq && gen === AppStore.authGen && !this.disposed) {
        this.msg = recoveryText((e as Error).message);
      }
    } finally {
      if (my === this.seq) {
        this.loading = false;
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
        Column({ space: 8 }) {
          Text('复习与模拟').fontSize(26).lineHeight(34).fontWeight(FontWeight.Bold).fontColor(UiTheme.ink).width('100%');
          Text('已解决错题 ' + this.resolved + ' 题；错题与模拟记录按账号分别保存。').fontSize(14).lineHeight(21)
            .fontColor('#526C5D').width('100%');
        }.width('100%').padding(16).backgroundColor(UiTheme.header('review')).borderRadius(12).alignItems(HorizontalAlign.Start)
        if (!this.hasService) {
          Text('还没有连接能考服务。请到“我的”填写服务地址并登录。').fontSize(15).lineHeight(23)
            .fontColor(UiTheme.muted).padding(20).width('100%');
        } else {
          if (this.loading) {
            Text('正在读取错题与当前考试…').fontSize(14).fontColor(UiTheme.muted).width('100%');
          }
          Text('当前考试：' + (this.examName ? this.examName : (this.examId ? '已选择' : '未选择')))
            .fontSize(14).lineHeight(21).fontColor(this.examName || this.examId ? '#365FC1' : '#9A6200').width('100%');
          if (!this.loading && !this.examId) {
            Text('先到“资料”或课程里选择考试，再进入模拟考场。').fontSize(13).lineHeight(20)
              .fontColor(UiTheme.muted).width('100%');
          }
          Row({ space: 8 }) {
            Button('进入模拟考场', { type: ButtonType.Normal }).height(46).fontSize(14).padding({left:16,right:16})
              .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
              .enabled(!this.loading && !!this.examId).onClick(() => { this.openMock(); })
            Button('学习记录/小结', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).fontSize(14).padding({left:8,right:8})
              .backgroundColor(Color.Transparent).fontColor('#365FC1')
              .enabled(!this.loading).onClick(() => { this.stack.pushPathByName('records', makeEmpty('review')); })
          }.width('100%')
          if (this.msg) {
            Row({ space: 8 }) {
              Text(this.msg).fontSize(13).lineHeight(20).fontColor('#AF5B4A').layoutWeight(1);
              Button('重试', { type: ButtonType.Normal }).height(44).fontSize(14)
                .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.load(); });
            }.width('100%')
          }
          Text('错题回顾').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
          if (!this.loading && !this.msg && this.mistakes.length === 0) {
            Text('暂时没有待复习错题。').fontSize(14).lineHeight(22).fontColor(UiTheme.muted).padding(20).width('100%');
          }
          ForEach(this.mistakes, (m: Mistake) => {
            Column({ space: 10 }) {
              Text(m.stem).fontSize(15).lineHeight(24).fontColor('#26344B').width('100%');
              Text(m.node_title + ' · 第 ' + m.page_no + ' 页').fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
              Row() {
                Blank()
                Button('练一题巩固', { type: ButtonType.Normal }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor('#365FC1')
                  .onClick(() => { this.openNode(m.material_id, m.node_id); });
              }.width('100%')
            }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
          }, (m: Mistake) => m.question_id)
        }
      }.width('100%').padding({ left: 20, right: 20, top: 16, bottom: 28 })
    }.width('100%').height('100%').backgroundColor(UiTheme.page('review')).scrollBar(BarState.Off).align(Alignment.Top)
  }
}