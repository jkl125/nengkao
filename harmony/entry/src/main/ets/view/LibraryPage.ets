import { UiTheme } from './UiTheme';
import { AppStore, MapParam } from '../common/AppStore';
import { StudyApi, Material, Course, Exam, MapMaterial } from '../common/StudyApi';
import { picker, fileIo } from '@kit.CoreFileKit';
import { common } from '@kit.AbilityKit';

@Component
export struct LibraryPage {
  stack: NavPathStack = new NavPathStack();
  @State seg: number = 0;
  @State showUpload: boolean = false;
  @State query: string = '';

  private visibleMaterials(): Material[] {
    const q = this.query.trim().toLowerCase();
    return this.materials.filter((m: Material) => !q || m.filename.toLowerCase().includes(q));
  }

  private currentExamName(): string {
    for (let i = 0; i < this.exams.length; i++) {
      if (this.exams[i].id === this.currentExamId) { return this.exams[i].name; }
    }
    return '未选择';
  }
  @State materials: Material[] = [];
  @State courses: Course[] = [];
  @State exams: Exam[] = [];
  @State uploadStart: string = '';
  @State uploadEnd: string = '';
  @State msg: string = '';
  @State busy: boolean = false;
  @State connected: boolean = false;
  @State currentExamId: string = '';
  @State enrolledIds: string[] = [];
  @State enrollMsg: string = '';
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;

  onAuthChange(): void {
    this.materials = [];
    this.courses = [];
    this.exams = [];
    this.currentExamId = '';
    this.enrolledIds = [];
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
      const m = await api.materials();
      const c = await api.courses();
      const e = await api.exams();
      if (gen !== AppStore.authGen) {
        return;
      }
      this.materials = m.materials;
      this.courses = c.courses;
      this.exams = e.exams;
      this.currentExamId = e.current_exam_id ? e.current_exam_id : (this.exams.length > 0 ? this.exams[0].id : '');
      await this.refreshEnrolled();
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

  // 已纳入当前考试的个人材料（考试地图中 is_personal=true 的材料）
  private async refreshEnrolled(): Promise<void> {
    const api = this.api();
    if (!api || !this.currentExamId) {
      this.enrolledIds = [];
      return;
    }
    const gen = AppStore.authGen;
    try {
      const map = await api.examMap(this.currentExamId);
      if (gen !== AppStore.authGen) {
        return;
      }
      const ids: string[] = [];
      for (let i = 0; i < map.materials.length; i++) {
        const mm: MapMaterial = map.materials[i];
        if (mm.is_personal) {
          ids.push(mm.id);
        }
      }
      this.enrolledIds = ids;
    } catch (e) {
      // 保留上一次已纳入集合；不阻断列表
    }
  }

  private isEnrolled(id: string): boolean {
    return this.enrolledIds.indexOf(id) >= 0;
  }

  private async toggleEnroll(m: Material): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    if (!this.currentExamId) {
      this.enrollMsg = '请先选择当前考试';
      return;
    }
    const gen = AppStore.authGen;
    this.busy = true;
    this.enrollMsg = '';
    try {
      if (this.isEnrolled(m.id)) {
        await api.unenroll(m.id, this.currentExamId);
        if (gen !== AppStore.authGen) {
          return;
        }
        this.enrollMsg = '已移出当前考试';
      } else {
        await api.enroll(m.id, this.currentExamId);
        if (gen !== AppStore.authGen) {
          return;
        }
        this.enrollMsg = '已纳入当前考试（无需共享，与当前考试共用预算）';
      }
      await this.refreshEnrolled();
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.enrollMsg = (e as Error).message;
      }
    } finally {
      if (gen === AppStore.authGen) {
        this.busy = false;
      }
    }
  }

  private openPersonal(m: Material): void {
    const p: MapParam = { source: 'personal', materialId: m.id };
    this.stack.pushPathByName('map', p);
  }

  private openCourse(c: Course): void {
    const p: MapParam = { source: 'courses', courseId: c.id };
    this.stack.pushPathByName('map', p);
  }

  private openExam(e: Exam): void {
    const p: MapParam = { source: 'exam', examId: e.id };
    this.stack.pushPathByName('map', p);
  }

  private context(): common.UIAbilityContext {
    return this.getUIContext().getHostContext() as common.UIAbilityContext;
  }

  private async uploadPdf(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '请先到“我的”连接服务';
      return;
    }
    const options = new picker.DocumentSelectOptions();
    options.maxSelectNumber = 1;
    options.fileSuffixFilters = ['PDF 文档|.pdf'];
    try {
      const uris = await new picker.DocumentViewPicker(this.context()).select(options);
      if (!uris || uris.length === 0) {
        return;
      }
      this.busy = true;
      const file = fileIo.openSync(uris[0], fileIo.OpenMode.READ_ONLY);
      let bytes: ArrayBuffer;
      try {
        const size = fileIo.statSync(file.fd).size;
        if (size > 25 * 1024 * 1024) {
          throw new Error('文件超过 25 MB，请缩小后再试');
        }
        bytes = new ArrayBuffer(size);
        const n = fileIo.readSync(file.fd, bytes);
        if (n !== size) {
          throw new Error('文件读取不完整，请重试');
        }
      } finally {
        fileIo.closeSync(file);
      }
      const name = decodeURIComponent(uris[0].split('/').pop() || '学习资料.pdf');
      await api.upload(bytes, name, this.uploadStart, this.uploadEnd);
      await this.load();
      this.seg = 0;
      this.msg = '导入完成，可点击资料查看考点。';
    } catch (e) {
      this.msg = (e as Error).message;
    } finally {
      this.busy = false;
    }
  }

  // 顶部分段：透明文字 + 选中字重与 20vp 短底线，不铺蓝胶囊。
  @Builder
  segTab(label: string, idx: number) {
    Button() {
      Column({ space: 6 }) {
        Text(label)
          .fontSize(15)
          .fontWeight(this.seg === idx ? FontWeight.Bold : FontWeight.Normal)
          .fontColor(this.seg === idx ? '#26344B' : '#6B7789')
          .lineHeight(20)
        Row()
          .width(20)
          .height(2)
          .borderRadius(1)
          .backgroundColor(this.seg === idx ? '#365FC1' : Color.Transparent)
      }.justifyContent(FlexAlign.Center)
    }
    .type(ButtonType.Normal)
    .height(44)
    .padding({ left: 10, right: 10 })
    .backgroundColor(Color.Transparent)
    .stateEffect(true)
    .onClick(() => { this.seg = idx; })
  }

  @Builder
  materialCard(m: Material) {
    Column() {
      Row({ space: 14 }) {
        Column({ space: 2 }) {
          Text('PDF').fontSize(12).fontWeight(FontWeight.Medium).fontColor('#5B4B85');
          Text(m.page_count + ' 页').fontSize(12).fontColor('#7E6FA0');
        }
        .width(48)
        .height(62)
        .backgroundColor('#EDE7F6')
        .borderRadius(8)
        .justifyContent(FlexAlign.Center)

        Column({ space: 6 }) {
          Text(m.filename.replace(/\.pdf$/i, '')).fontSize(16).lineHeight(23).fontWeight(FontWeight.Medium)
            .fontColor('#26344B').maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%');
          Text(m.node_count + ' 个考点 · ' + m.page_count + ' 页').fontSize(12).fontColor(UiTheme.muted).width('100%');
        }.alignItems(HorizontalAlign.Start).layoutWeight(1)

        Text('›').fontSize(20).fontColor('#94A0B2');
      }
      .width('100%')
      .padding({ left: 16, right: 14, top: 14, bottom: 12 })
      .onClick(() => { this.openPersonal(m); })
      .stateStyles({
        normal: { .backgroundColor(Color.White) },
        pressed: { .backgroundColor('#F7F8FC') }
      })

      Divider().strokeWidth(1).color('#EDEFF4').margin({ left: 16, right: 16 });

      Row({ space: 10 }) {
        Text(this.isEnrolled(m.id) ? '已纳入当前考试' : '未纳入当前考试').fontSize(12)
          .fontColor(this.isEnrolled(m.id) ? '#365FC1' : '#6B7789');
        Blank()
        Button(this.isEnrolled(m.id) ? '移出当前考试' : '纳入当前考试', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL })
          .height(44)
          .fontSize(14)
          .fontColor(this.isEnrolled(m.id) ? '#45659A' : '#365FC1')
          .backgroundColor(Color.Transparent)
          .padding({ left: 8, right: 0 })
          .enabled(!this.busy && !!this.currentExamId)
          .onClick(() => { this.toggleEnroll(m); })
      }
      .width('100%')
      .padding({ left: 16, right: 10 })
    }
    .width('100%')
    .backgroundColor(Color.White)
    .borderRadius(12)
    .clip(true)
  }

  @Builder
  courseRow(c: Course) {
    Row({ space: 12 }) {
      Column({ space: 4 }) {
        Text(c.name).fontSize(16).lineHeight(23).fontWeight(FontWeight.Medium).fontColor('#26344B')
          .maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%');
        Text('已确认共享资料 ' + (c.confirmed_material_count ? c.confirmed_material_count : 0) + ' 份 · 考点 ' + (c.node_count ? c.node_count : 0))
          .fontSize(12).fontColor(UiTheme.muted).width('100%');
      }.alignItems(HorizontalAlign.Start).layoutWeight(1)
      Text('›').fontSize(20).fontColor('#94A0B2');
    }
    .width('100%')
    .padding({ left: 16, right: 14, top: 14, bottom: 14 })
    .onClick(() => { this.openCourse(c); })
    .stateStyles({
      normal: { .backgroundColor(Color.Transparent) },
      pressed: { .backgroundColor('#F7F8FC') }
    })
  }

  @Builder
  examRow(e: Exam) {
    Row({ space: 12 }) {
      Column({ space: 4 }) {
        Text(e.name).fontSize(16).lineHeight(23).fontWeight(FontWeight.Medium).fontColor('#26344B')
          .maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%');
        Text('关系图 · 目录').fontSize(12).fontColor(UiTheme.muted).width('100%');
      }.alignItems(HorizontalAlign.Start).layoutWeight(1)
      Text('›').fontSize(20).fontColor('#94A0B2');
    }
    .width('100%')
    .padding({ left: 16, right: 14, top: 14, bottom: 14 })
    .onClick(() => { this.openExam(e); })
    .stateStyles({
      normal: { .backgroundColor(Color.Transparent) },
      pressed: { .backgroundColor('#F7F8FC') }
    })
  }

  @Builder
  sectionCaption(text: string) {
    Text(text).fontSize(13).lineHeight(20).fontWeight(FontWeight.Medium).fontColor('#5A6B86').width('100%');
  }

  build() {
    Scroll() {
      Column() {
        Column({ space: 6 }) {
          Text('资料与课程').fontSize(26).lineHeight(34).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
          Text('本人的资料、已确认共享的课程资料，以及考试关系图。')
            .fontSize(13).lineHeight(20).fontColor(UiTheme.muted).width('100%');
        }.width('100%').padding(16).backgroundColor(UiTheme.header('materials')).borderRadius(12).alignItems(HorizontalAlign.Start)

        Row({ space: 20 }) {
          this.segTab('我的资料', 0)
          this.segTab('课程', 1)
          this.segTab('考试地图', 2)
        }
        .width('100%')
        .margin({ top: 8 })

        if (this.busy && !this.connected) {
          Text('正在读取资料…').fontSize(14).fontColor(UiTheme.muted).width('100%').margin({ top: 20 });
        } else if (!this.connected) {
          Text('还没有连接能考服务。请到“我的”填写服务地址并登录。')
            .fontSize(14).lineHeight(22).fontColor(UiTheme.muted).width('100%').margin({ top: 20 });
        } else if (this.seg === 0) {
          Column() {
            Row({ space: 10 }) {
              TextInput({ placeholder: '搜索我的资料', text: this.query })
                .height(44)
                .fontSize(14)
                .fontColor('#26344B')
                .placeholderColor(UiTheme.muted)
                .placeholderFont({ size: 14 })
                .backgroundColor(Color.White)
                .borderRadius(10)
                .padding({ left: 12, right: 12 })
                .layoutWeight(1)
                .onChange((v: string) => { this.query = v; })
              Button(this.showUpload ? '收起' : '导入资料', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL })
                .height(44)
                .fontSize(14)
                .fontColor('#365FC1')
                .backgroundColor(Color.Transparent)
                .padding({ left: 8, right: 0 })
                .onClick(() => { this.showUpload = !this.showUpload; })
            }.width('100%')

            if (this.showUpload) {
              Column({ space: 12 }) {
                Text('导入 PDF').fontSize(15).fontWeight(FontWeight.Medium).fontColor('#26344B').width('100%');
                Text('真实 AI 识别，单次最多 20 页；可只导入指定页。')
                  .fontSize(12).lineHeight(18).fontColor(UiTheme.muted).width('100%');
                Row({ space: 10 }) {
                  TextInput({ placeholder: '起始页（可选）', text: this.uploadStart })
                    .type(InputType.Number)
                    .height(44)
                    .fontSize(14)
                    .fontColor('#26344B')
                    .placeholderColor(UiTheme.muted)
                    .placeholderFont({ size: 13 })
                    .backgroundColor('#F4F6FA')
                    .borderRadius(8)
                    .padding({ left: 12, right: 12 })
                    .layoutWeight(1)
                    .onChange((v: string) => { this.uploadStart = v; })
                  TextInput({ placeholder: '结束页（可选）', text: this.uploadEnd })
                    .type(InputType.Number)
                    .height(44)
                    .fontSize(14)
                    .fontColor('#26344B')
                    .placeholderColor(UiTheme.muted)
                    .placeholderFont({ size: 13 })
                    .backgroundColor('#F4F6FA')
                    .borderRadius(8)
                    .padding({ left: 12, right: 12 })
                    .layoutWeight(1)
                    .onChange((v: string) => { this.uploadEnd = v; })
                }.width('100%')
                Button(this.busy ? '处理中…' : '选择 PDF 并导入', { type: ButtonType.Normal })
                  .height(46)
                  .padding({ left: 20, right: 20 })
                  .backgroundColor(UiTheme.action).fontColor(Color.White)
                  .borderRadius(10)
                  .fontSize(15)
                  .fontWeight(FontWeight.Medium)
                  .enabled(!this.busy)
                  .onClick(() => { this.uploadPdf(); })
              }
              .padding(16)
              .width('100%')
              .backgroundColor(Color.White)
              .borderRadius(12)
              .margin({ top: 12 })
            }

            Text('当前考试：' + this.currentExamName()).fontSize(12).lineHeight(18).fontColor('#4D5A70')
              .width('100%').margin({ top: 14 });
            Text('个人材料纳入后与当前考试共用预算，无需共享给他人。')
              .fontSize(12).lineHeight(18).fontColor(UiTheme.muted).width('100%').margin({ top: 2 });
            if (this.enrollMsg) {
              Text(this.enrollMsg).fontSize(12).lineHeight(18)
                .fontColor(this.enrollMsg.indexOf('已') === 0 ? '#4F7A5C' : '#AF5B4A')
                .width('100%').margin({ top: 4 });
            }

            if (this.materials.length === 0) {
              Text('还没有个人资料。可导入 PDF，或先在 Web 端上传。')
                .fontSize(14).lineHeight(22).fontColor(UiTheme.muted).width('100%').margin({ top: 20 });
            } else if (this.visibleMaterials().length === 0) {
              Text('没有匹配的资料，换个关键词试试。')
                .fontSize(14).lineHeight(22).fontColor(UiTheme.muted).width('100%').margin({ top: 20 });
            } else {
              Column() {
                this.sectionCaption(this.visibleMaterials().length + ' 份资料');
              }.width('100%').margin({ top: 20, bottom: 8 })
              Column({ space: 12 }) {
                ForEach(this.visibleMaterials(), (m: Material) => {
                  this.materialCard(m)
                }, (m: Material) => m.id)
              }.width('100%')
            }
          }.width('100%').margin({ top: 16 }).alignItems(HorizontalAlign.Start)
        } else if (this.seg === 1) {
          Column() {
            if (this.courses.length === 0) {
              Text('暂无课程。课程资料由所有者在 Web 端共享确认后出现。')
                .fontSize(14).lineHeight(22).fontColor(UiTheme.muted).width('100%').margin({ top: 20 });
            } else {
              Column() {
                this.sectionCaption('已确认共享 ' + this.courses.length + ' 门课程');
              }.width('100%').margin({ bottom: 8 })
              Column() {
                ForEach(this.courses, (c: Course, idx: number) => {
                  Column() {
                    this.courseRow(c)
                    if (idx < this.courses.length - 1) {
                      Divider().strokeWidth(1).color('#EDEFF4').margin({ left: 16, right: 16 });
                    }
                  }.width('100%')
                }, (c: Course) => c.id)
              }.width('100%').backgroundColor(Color.White).borderRadius(12).clip(true)
            }
          }.width('100%').margin({ top: 16 }).alignItems(HorizontalAlign.Start)
        } else {
          Column() {
            Text('考试地图把该考试已确认共享的课程资料与本人纳入的个人材料合并，使用真实节点与关系边。')
              .fontSize(13).lineHeight(20).fontColor('#4D5A70').width('100%');
            if (this.exams.length === 0) {
              Text('暂无考试。可在“我的”创建个人考试。')
                .fontSize(14).lineHeight(22).fontColor(UiTheme.muted).width('100%').margin({ top: 20 });
            } else {
              Column() {
                this.sectionCaption(this.exams.length + ' 个考试');
              }.width('100%').margin({ top: 20, bottom: 8 })
              Column() {
                ForEach(this.exams, (e: Exam, idx: number) => {
                  Column() {
                    this.examRow(e)
                    if (idx < this.exams.length - 1) {
                      Divider().strokeWidth(1).color('#EDEFF4').margin({ left: 16, right: 16 });
                    }
                  }.width('100%')
                }, (e: Exam) => e.id)
              }.width('100%').backgroundColor(Color.White).borderRadius(12).clip(true)
            }
          }.width('100%').margin({ top: 16 }).alignItems(HorizontalAlign.Start)
        }

        if (this.msg) {
          Text(this.msg).fontSize(12).lineHeight(18)
            .fontColor(this.msg.indexOf('导入完成') === 0 ? '#4F7A5C' : '#AF5B4A')
            .width('100%').margin({ top: 16 });
        }
      }
      .width('100%')
      .padding({ left: 20, right: 20, top: 16, bottom: 32 })
      .alignItems(HorizontalAlign.Start)
    }.width('100%').height('100%').backgroundColor(UiTheme.page('materials')).scrollBar(BarState.Off).align(Alignment.Top)
  }
}
