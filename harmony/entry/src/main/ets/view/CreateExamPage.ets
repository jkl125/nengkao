import { AppStore, ExamEditParam } from '../common/AppStore';
import { StudyApi, Course } from '../common/StudyApi';

// 个人考试创建/编辑：日期、每日预算、关联多课程、范围；公共考试只读。
@Component
export struct CreateExamPage {
  stack: NavPathStack = new NavPathStack();
  param: ExamEditParam = {};
  @State name: string = '';
  @State date: string = '';
  @State minutes: string = '30';
  @State courseIds: string[] = [];
  @State scope: string = '';
  @State courses: Course[] = [];
  @State msg: string = '';
  @State busy: boolean = false;
  @State isEdit: boolean = false;
  @State examId: string = '';
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;

  aboutToAppear(): void {
    this.isEdit = !!this.param.examId;
    this.examId = this.param.examId ? this.param.examId : '';
    this.load();
  }

  onAuthChange(): void {
    this.courses = [];
    this.courseIds = [];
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
      const c = await api.courses();
      if (gen !== AppStore.authGen) { return; }
      this.courses = c.courses;
      if (this.isEdit) {
        const d = await api.examDetail(this.examId);
        if (gen !== AppStore.authGen) { return; }
        this.name = d.name;
        this.date = d.exam_date ? d.exam_date : '';
        this.minutes = (d.daily_minutes ? d.daily_minutes : 30).toString();
        this.courseIds = d.course_ids;
        this.scope = d.scope_titles.join('，');
        if (!d.editable) {
          this.msg = d.is_public ? '公共考试只读，不能编辑。请创建自己的考试。' : '这个考试不是你的，不能编辑。';
        }
      } else if (this.courses.length > 0 && this.courseIds.length === 0) {
        this.courseIds = [this.courses[0].id];
      }
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    }
  }

  private inCourses(id: string): boolean {
    for (let i = 0; i < this.courseIds.length; i++) {
      if (this.courseIds[i] === id) { return true; }
    }
    return false;
  }

  private toggleCourse(id: string): void {
    const next: string[] = [];
    let found = false;
    for (let i = 0; i < this.courseIds.length; i++) {
      if (this.courseIds[i] === id) {
        found = true;
      } else {
        next.push(this.courseIds[i]);
      }
    }
    if (!found) { next.push(id); }
    this.courseIds = next;
    this.msg = '';
  }

  private scopeTitles(): string[] {
    const parts = this.scope.split(/[，,、;；]/);
    const out: string[] = [];
    for (let i = 0; i < parts.length; i++) {
      const t = parts[i].trim();
      if (t) { out.push(t); }
    }
    return out;
  }

  private async save(): Promise<void> {
    const api = this.api();
    if (!api) { return; }
    const name = this.name.trim();
    if (!name) {
      this.msg = '请填写考试名称';
      return;
    }
    const m = Number(this.minutes);
    if (!m || m < 5 || m > 180) {
      this.msg = '每日可用学习时间需在 5–180 分钟。';
      return;
    }
    if (this.courseIds.length === 0) {
      this.msg = '至少选择一门课程。';
      return;
    }
    this.busy = true;
    const gen = AppStore.authGen;
    try {
      if (this.isEdit) {
        await api.updateExam(this.examId, name, this.date, m, this.courseIds, this.scopeTitles());
      } else {
        await api.createExamMulti(name, this.date, m, this.courseIds, this.scopeTitles());
      }
      if (gen !== AppStore.authGen) { return; }
      AppStore.bumpAuth();
      this.stack.pop();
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

  build() {
    NavDestination() {
      Column() {
        Row({ space: 10 }) {
          Button('← 返回').fontSize(13).height(38).onClick(() => { this.stack.pop(); })
          Text(this.isEdit ? '编辑我的考试' : '创建个人考试').fontSize(18).fontWeight(FontWeight.Bold).layoutWeight(1);
        }.width('100%').padding({ left: 12, right: 12, top: 10, bottom: 8 })
        Scroll() {
          Column({ space: 12 }) {
            Text('资料纳入后共用同一个每日时间预算；个人材料无需先共享即可纳入考试。').fontSize(12).fontColor('#626F84').width('100%');
            TextInput({ placeholder: '考试名称', text: this.name }).onChange((v: string) => { this.name = v; }).width('100%');
            TextInput({ placeholder: '考试日期 YYYY-MM-DD（可选）', text: this.date }).onChange((v: string) => { this.date = v; }).width('100%');
            TextInput({ placeholder: '每日分钟 5–180', text: this.minutes }).type(InputType.Number).onChange((v: string) => { this.minutes = v; }).width('100%');
            Text('关联课程（可多选，至少 1 门）').fontSize(12).fontColor('#626F84').width('100%');
            ForEach(this.courses, (c: Course) => {
              Row({ space: 8 }) {
                Toggle({ type: ToggleType.Checkbox, isOn: this.inCourses(c.id) }).onChange(() => { this.toggleCourse(c.id); });
                Text(c.name).fontSize(13).layoutWeight(1);
              }.width('100%')
            }, (c: Course) => c.id)
            TextInput({ placeholder: '考试范围考点名称，用逗号分隔；留空=全部课程节点', text: this.scope }).onChange((v: string) => { this.scope = v; }).width('100%');
            Button(this.busy ? '保存中…' : (this.isEdit ? '保存修改' : '创建并使用')).height(46).width('100%').enabled(!this.busy && this.name.trim().length > 0).onClick(() => { this.save(); });
            if (this.msg) {
              Text(this.msg).fontSize(12).fontColor('#607C65').width('100%');
            }
          }.width('100%').padding(14)
        }.layoutWeight(1).scrollBar(BarState.Off).align(Alignment.Top)
      }.width('100%').height('100%').backgroundColor('#F6F7FB')
    }
    .hideTitleBar(true)
  }
}