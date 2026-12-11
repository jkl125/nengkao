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

  @Builder
  segBtn(label: string, idx: number) {
    Button(label).height(40).layoutWeight(1).fontSize(13)
      .backgroundColor(this.seg === idx ? '#365FC1' : '#EBEFF8')
      .fontColor(this.seg === idx ? '#FFFFFF' : '#566985')
      .onClick(() => { this.seg = idx; })
  }

  build() {
    Scroll() {
      Column({ space: 14 }) {
        Text('资料与课程').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#173F31').width('100%');
        Text('本人的资料、已确认共享的课程资料，以及考试关系图。').fontSize(13).fontColor('#748B7A').width('100%');
        Row({ space: 8 }) {
          this.segBtn('我的资料', 0)
          this.segBtn('课程', 1)
          this.segBtn('考试地图', 2)
        }.width('100%')

        if (!this.connected) {
          Text('还没有连接能考服务。请到“我的”填写服务地址并登录。').fontSize(14).fontColor('#7D8F7D').padding(20).width('100%');
        } else if (this.seg === 0) {
          Row() {
            TextInput({placeholder:'搜索我的资料',text:this.query}).onChange((v:string)=>{this.query=v;}).layoutWeight(1);
            Button(this.showUpload ? '收起' : '导入资料').height(44).fontSize(14).backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(()=>{this.showUpload=!this.showUpload;});
          }.width('100%')
          if (this.showUpload) {
          Row({ space: 8 }) {
            TextInput({ placeholder: '起始页(可选)', text: this.uploadStart }).type(InputType.Number).onChange((v: string) => { this.uploadStart = v; }).layoutWeight(1);
            TextInput({ placeholder: '结束页(可选)', text: this.uploadEnd }).type(InputType.Number).onChange((v: string) => { this.uploadEnd = v; }).layoutWeight(1);
          }.width('100%')
          Button(this.busy ? '处理中…' : '导入 PDF（真实 AI 单次最多 20 页）').height(44).enabled(!this.busy).onClick(() => { this.uploadPdf(); }).width('100%');
          }
          Text('当前考试：' + this.currentExamName() + '（个人材料可纳入此考试共用预算）').fontSize(11).fontColor('#748B7A').width('100%');
          if (this.enrollMsg) {
            Text(this.enrollMsg).fontSize(11).fontColor('#607C65').width('100%');
          }
          if (this.materials.length === 0) {
            Text('还没有个人资料。可导入 PDF，或先在 Web 端上传。').fontSize(14).fontColor('#7D8F7D').padding(20).width('100%');
          }
          if (this.materials.length > 0 && this.visibleMaterials().length === 0) {
            Text('没有匹配的资料，换个关键词试试。').fontSize(14).fontColor('#626F84').width('100%');
          }
          ForEach(this.visibleMaterials(), (m: Material) => {
            Column({ space: 8 }) {
              Row({ space: 16 }) {
                Column({space:8}) {
                  Text('PDF').fontSize(14).fontWeight(FontWeight.Medium).fontColor('#63538E');
                  Text(m.page_count.toString() + ' 页').fontSize(12).fontColor('#63538E');
                }.width(58).height(84).backgroundColor('#E9E4F6').borderRadius(6).justifyContent(FlexAlign.Center)
                Column({ space: 8 }) {
                  Text(m.filename.replace(/\.pdf$/i, '')).fontSize(15).maxLines(2);
                  Text(m.node_count + ' 个考点 · ' + m.page_count + ' 页').fontSize(12).fontColor('#879A85');
                }.alignItems(HorizontalAlign.Start).layoutWeight(1)
                Text('›').fontSize(22).fontColor('#99A');
              }.width('100%').onClick(() => { this.openPersonal(m); })
              Row({ space: 8 }) {
                Text(this.isEnrolled(m.id) ? '已纳入当前考试' : '未纳入当前考试').fontSize(11).fontColor(this.isEnrolled(m.id) ? '#157F63' : '#9A6200').layoutWeight(1);
                Button(this.isEnrolled(m.id) ? '移出当前考试' : '纳入当前考试').height(44).fontSize(13).enabled(!this.busy && !!this.currentExamId).onClick(() => { this.toggleEnroll(m); });
              }.width('100%')
            }.width('100%').padding(16).backgroundColor(Color.White).borderRadius(12)
          }, (m: Material) => m.id)
        } else if (this.seg === 1) {
          if (this.courses.length === 0) {
            Text('暂无课程。课程资料由所有者在 Web 端共享确认后出现。').fontSize(14).fontColor('#7D8F7D').padding(20).width('100%');
          }
          ForEach(this.courses, (c: Course) => {
            Row({ space: 12 }) {
              Column({ space: 6 }) {
                Text(c.name).fontSize(16).fontWeight(FontWeight.Medium);
                Text('已确认共享资料 ' + (c.confirmed_material_count ? c.confirmed_material_count : 0) + ' 份 · 考点 ' + (c.node_count ? c.node_count : 0)).fontSize(12).fontColor('#879A85');
              }.alignItems(HorizontalAlign.Start).layoutWeight(1)
              Text('›').fontSize(22).fontColor('#99A');
            }.width('100%').padding(16).backgroundColor(Color.White).borderRadius(12).onClick(() => { this.openCourse(c); })
          }, (c: Course) => c.id)
        } else {
          Text('考试地图把该考试已确认共享的课程资料与本人纳入的个人材料合并，使用真实节点与关系边。').fontSize(12).fontColor('#748B7A').width('100%');
          if (this.exams.length === 0) {
            Text('暂无考试。可在“我的”创建个人考试。').fontSize(14).fontColor('#7D8F7D').padding(20).width('100%');
          }
          ForEach(this.exams, (e: Exam) => {
            Row({ space: 12 }) {
              Text(e.name).fontSize(16).fontWeight(FontWeight.Medium).layoutWeight(1);
              Text('关系图/目录 ›').fontSize(13).fontColor('#157F63');
            }.width('100%').padding(16).backgroundColor(Color.White).borderRadius(12).onClick(() => { this.openExam(e); })
          }, (e: Exam) => e.id)
        }
        if (this.msg) {
          Text(this.msg).fontSize(12).fontColor('#607C65').width('100%');
        }
      }.width('100%').padding({ left: 18, right: 18, top: 18, bottom: 28 })
    }.width('100%').height('100%').backgroundColor('#F3F6F4').scrollBar(BarState.Off).align(Alignment.Top)
  }
}