import { AppStore, MapParam, StudyParam, statusLabel, statusColor } from '../common/AppStore';
import { StudyApi, Node, MapNode, Edge } from '../common/StudyApi';
import { relationNeighborhood, RelationLink } from './mapRelations';

interface UNode {
  id: string;
  title: string;
  status: string;
  page_no: number;
  material_id: string;
  material_filename: string;
  evidence_quote: string;
  legacy_point_id: string;
}

interface NodeGroup {
  materialId: string;
  name: string;
  nodes: UNode[];
}

// 知识目录 / 关系图（NavDestination 根）。onShown 刷新真实节点状态但保留筛选/视图/滚动；
// 来源：本人材料 / 课程（真实 nodes+edges）/ 考试地图（共享 + 个人纳入）。
@Component
export struct MapPage {
  stack: NavPathStack = new NavPathStack();
  param: MapParam = { source: 'personal' };
  @State title: string = '知识目录';
  @State loading: boolean = true;
  @State msg: string = '';
  @State allNodes: UNode[] = [];
  @State edges: Edge[] = [];
  @State groups: NodeGroup[] = [];
  @State view: number = 0;
  @State keyword: string = '';
  @State statusFilter: string = '';
  @State statusIdx: number = 0;
  @State graphMaterialId: string = '';
  @State graphFocusId: string = '';
  @State graphSuggestions: boolean = true;
  @State graphExpanded: boolean = false;
  @State currentExamId: string = '';
  @State enqMsg: string = '';
  @State enrolling: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private scroller: Scroller = new Scroller();
  private scrollY: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void {
    this.fetch(false);
  }

  aboutToDisappear(): void {
    this.disposed = true;
  }

  onAuthChange(): void {
    this.allNodes = [];
    this.edges = [];
    this.groups = [];
    this.keyword = '';
    this.statusFilter = '';
    this.statusIdx = 0;
    this.view = 0;
    this.graphMaterialId = '';
    this.graphFocusId = '';
    this.graphSuggestions = true;
    this.graphExpanded = false;
    this.enqMsg = '';
    this.fetch(false);
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private mapNodeT(n: Node): UNode {
    const mf: string = n.material_filename ? n.material_filename : '';
    const ml: string = n.material_id ? n.material_id : '';
    const lg: string = n.legacy_point_id ? n.legacy_point_id : '';
    return { id: n.id, title: n.title, status: n.status, page_no: n.page_no, material_id: ml, material_filename: mf, evidence_quote: n.evidence_quote, legacy_point_id: lg };
  }

  private mapNodeM(n: MapNode): UNode {
    const mf: string = n.material_filename ? n.material_filename : '';
    const lg: string = n.legacy_point_id ? n.legacy_point_id : '';
    return { id: n.id, title: n.title, status: n.status, page_no: n.page_no, material_id: n.material_id, material_filename: mf, evidence_quote: n.evidence_quote, legacy_point_id: lg };
  }

  private async fetch(preserveScroll: boolean): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务，请先到“我的”连接。';
      this.loading = false;
      return;
    }
    const gen = AppStore.authGen;
    this.loading = true;
    try {
      const out: UNode[] = [];
      if (this.param.source === 'personal') {
        const mid = this.param.materialId ? this.param.materialId : '';
        const st = await api.materialState(mid);
        const ex = await api.exams();
        if (gen !== AppStore.authGen || this.disposed) {
          return;
        }
        for (let i = 0; i < st.nodes.length; i++) {
          out.push(this.mapNodeT(st.nodes[i]));
        }
        this.title = '本人资料';
        this.edges = st.edges;
        this.currentExamId = ex.current_exam_id ? ex.current_exam_id : (ex.exams.length > 0 ? ex.exams[0].id : '');
      } else if (this.param.source === 'courses') {
        const cid = this.param.courseId ? this.param.courseId : '';
        const d = await api.course(cid);
        if (gen !== AppStore.authGen || this.disposed) {
          return;
        }
        for (let i = 0; i < d.nodes.length; i++) {
          out.push(this.mapNodeT(d.nodes[i]));
        }
        this.title = d.course.name;
        this.edges = d.edges;
      } else {
        const eid = this.param.examId ? this.param.examId : '';
        const d = await api.examMap(eid);
        if (gen !== AppStore.authGen || this.disposed) {
          return;
        }
        for (let i = 0; i < d.nodes.length; i++) {
          out.push(this.mapNodeM(d.nodes[i]));
        }
        this.title = d.exam.name;
        this.edges = d.edges;
      }
      this.allNodes = out;
      this.msg = '';
      this.rebuild();
      if (preserveScroll && this.scrollY > 0) {
        setTimeout(() => { this.scroller.scrollTo({ xOffset: 0, yOffset: this.scrollY }); }, 0);
      }
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed) {
        this.msg = (e as Error).message;
      }
    } finally {
      if (gen === AppStore.authGen) {
        this.loading = false;
      }
    }
  }

  private async enrollCurrent(): Promise<void> {
    const api = this.api();
    const mid = this.param.materialId ? this.param.materialId : '';
    if (!api || !mid || !this.currentExamId) {
      return;
    }
    this.enrolling = true;
    this.enqMsg = '';
    const gen = AppStore.authGen;
    try {
      await api.enroll(mid, this.currentExamId);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.enqMsg = '已纳入当前考试（与当前考试共用同一预算）。';
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.enqMsg = (e as Error).message;
      }
    } finally {
      this.enrolling = false;
    }
  }

  private filteredNodes(): UNode[] {
    const out: UNode[] = [];
    const kw = this.keyword.trim().toLowerCase();
    for (let i = 0; i < this.allNodes.length; i++) {
      const n = this.allNodes[i];
      if (kw && n.title.toLowerCase().indexOf(kw) < 0) {
        continue;
      }
      if (this.statusFilter && n.status !== this.statusFilter) {
        continue;
      }
      out.push(n);
    }
    return out;
  }

  private buildGroups(nodes: UNode[]): NodeGroup[] {
    const gs: NodeGroup[] = [];
    const indexOf: Map<string, number> = new Map();
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      let gi = indexOf.get(n.material_id);
      if (gi === undefined) {
        gi = gs.length;
        indexOf.set(n.material_id, gi);
        const g: NodeGroup = { materialId: n.material_id, name: n.material_filename ? n.material_filename : '材料', nodes: [] };
        gs.push(g);
      }
      gs[gi].nodes.push(n);
    }
    for (let i = 0; i < gs.length; i++) {
      gs[i].nodes.sort((a: UNode, b: UNode) => a.page_no - b.page_no);
    }
    return gs;
  }

  private distinctPages(nodes: UNode[]): number[] {
    const pages: number[] = [];
    for (let i = 0; i < nodes.length; i++) {
      if (pages.indexOf(nodes[i].page_no) < 0) {
        pages.push(nodes[i].page_no);
      }
    }
    pages.sort((a: number, b: number) => a - b);
    return pages;
  }

  private rebuild(): void {
    this.groups = this.buildGroups(this.filteredNodes());
    if (this.graphMaterialId && !this.groups.some((g: NodeGroup) => g.materialId === this.graphMaterialId)) {
      this.graphMaterialId = '';
      this.graphFocusId = '';
    }
  }

  private graphGroup(): NodeGroup | undefined {
    return this.groups.find((g: NodeGroup) => g.materialId === this.graphMaterialId) || (this.groups.length === 1 ? this.groups[0] : undefined);
  }

  private graphFocus(): UNode | undefined {
    const g = this.graphGroup();
    return g ? (g.nodes.find((n: UNode) => n.id === this.graphFocusId) || g.nodes[0]) : undefined;
  }

  private graphLinks(incoming: boolean): RelationLink[] {
    const n = this.graphFocus();
    if (!n) { return []; }
    const links = relationNeighborhood(this.filteredNodes(), this.edges, n.id, this.graphSuggestions);
    return incoming ? links.before : links.after;
  }

  private chooseGraphMaterial(id: string): void {
    this.graphMaterialId = id;
    this.graphFocusId = '';
    this.graphExpanded = false;
  }

  private focusRelation(id: string): void {
    const n = this.filteredNodes().find((p: UNode) => p.id === id);
    if (n) { this.graphMaterialId = n.material_id; this.graphFocusId = n.id; }
  }

  private openGraphNode(id: string): void {
    const n = this.allNodes.find((p: UNode) => p.id === id);
    if (n) { this.openNode(n); }
  }

  private graphOptions(): SelectOption[] {
    const g = this.graphGroup();
    return g ? g.nodes.map((n: UNode): SelectOption => { return { value: n.title + ' · 第 ' + n.page_no + ' 页' }; }) : [];
  }

  private graphIndex(): number {
    const g = this.graphGroup();
    const n = this.graphFocus();
    return g && n ? Math.max(0, g.nodes.findIndex((p: UNode) => p.id === n.id)) : 0;
  }

  // 视图切换：透明文字 + 选中字重与 20vp 短底线，不做整条胶囊。
  @Builder
  viewTab(label: string, idx: number) {
    Button() {
      Column({ space: 6 }) {
        Text(label)
          .fontSize(15)
          .fontWeight(this.view === idx ? FontWeight.Bold : FontWeight.Normal)
          .fontColor(this.view === idx ? '#26344B' : '#6B7789')
          .lineHeight(20)
        Row()
          .width(20)
          .height(2)
          .borderRadius(1)
          .backgroundColor(this.view === idx ? '#365FC1' : Color.Transparent)
      }.justifyContent(FlexAlign.Center)
    }
    .type(ButtonType.Normal)
    .height(44)
    .padding({ left: 10, right: 10 })
    .backgroundColor(Color.Transparent)
    .stateEffect(true)
    .onClick(() => { this.view = idx; })
  }

  @Builder
  graphConnector() {
    Row() {
      Path().commands('M12 1 L12 23 M6 17 L12 23 L18 17').stroke('#8093B1')
        .strokeWidth(1.5).fill(Color.Transparent).width(24).height(26)
    }.width('100%').justifyContent(FlexAlign.Center)
  }

  // 关系行：实线=已确认，虚线=未确认建议；点选即聚焦该考点。
  @Builder
  relationRow(link: RelationLink, direction: string) {
    Column({ space: 4 }) {
      Text(link.confirmed ? '已确认关系' : 'AI 建议 · 未确认').fontSize(12)
        .fontColor(link.confirmed ? '#62708A' : '#87621E').width('100%');
      Text(link.title).fontSize(16).lineHeight(23).fontWeight(FontWeight.Medium).fontColor('#26344B').width('100%');
      Text(statusLabel(link.status) + ' · 第 ' + link.page_no + ' 页').fontSize(12).lineHeight(18).fontColor('#626F84').width('100%');
      if (this.graphFocus() && link.material_id !== this.graphFocus()!.material_id) {
        Text(link.material_filename).fontSize(12).lineHeight(18).fontColor('#626F84').width('100%');
      }
    }.alignItems(HorizontalAlign.Start).padding({ left: 14, right: 14, top: 12, bottom: 12 }).width('100%').backgroundColor('#FFFFFF')
      .borderRadius(10).border({ width: 1, color: link.confirmed ? '#C3CDDB' : '#C7AE80', style: link.confirmed ? BorderStyle.Solid : BorderStyle.Dashed })
      .id('map-relation-' + direction + '-' + link.id).onClick(() => { this.focusRelation(link.id); })
  }

  // 当前考点卡：整个关系图只保留这一个视觉主动作。
  @Builder
  focusCard() {
    Column({ space: 8 }) {
      Text(this.graphFocus()!.title).fontSize(21).lineHeight(30).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
      Text(statusLabel(this.graphFocus()!.status) + ' · PDF 第 ' + this.graphFocus()!.page_no + ' 页')
        .fontSize(13).lineHeight(20).fontColor('#4D5A70').width('100%');
      Button('进入学习').height(46).width('100%').borderRadius(10).fontSize(15).fontWeight(FontWeight.Medium)
        .margin({ top: 6 }).onClick(() => { this.openGraphNode(this.graphFocus()!.id); })
    }.alignItems(HorizontalAlign.Start).padding(16).backgroundColor('#EAF0FD').borderRadius(12).width('100%').id('map-current-point')
  }

  @Builder
  materialPickRow(g: NodeGroup) {
    Row({ space: 12 }) {
      Column({ space: 4 }) {
        Text(g.name).fontSize(16).lineHeight(23).fontWeight(FontWeight.Medium).fontColor('#26344B')
          .maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%');
        Text(g.nodes.length + ' 个考点 · ' + this.distinctPages(g.nodes).length + ' 个已导入页')
          .fontSize(12).fontColor('#626F84').width('100%');
      }.alignItems(HorizontalAlign.Start).layoutWeight(1)
      Button('查看关系')
        .height(44)
        .fontSize(14)
        .fontColor('#365FC1')
        .backgroundColor(Color.Transparent)
        .padding({ left: 8, right: 0 })
        .id('map-material-' + g.materialId)
        .onClick(() => { this.chooseGraphMaterial(g.materialId); })
    }
    .width('100%')
    .padding({ left: 16, right: 8, top: 10, bottom: 10 })
    .stateStyles({
      normal: { .backgroundColor(Color.White) },
      pressed: { .backgroundColor('#F2F4F9') }
    })
  }

  @Builder
  graphPanel() {
    Column({ space: 0 }) {
      if (this.groups.length === 0) {
        Text('没有匹配的考点，请调整搜索或状态筛选。').fontSize(14).lineHeight(22).fontColor('#626F84').width('100%');
      } else if (!this.graphGroup()) {
        Text('按材料浏览关系').fontSize(19).lineHeight(26).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
        Text('先选择一份材料，展开后只看当前考点的直接关系。').fontSize(13).lineHeight(20)
          .fontColor('#626F84').width('100%').margin({ top: 6 });
        Column() {
          ForEach(this.groups, (g: NodeGroup, gi: number) => {
            Column() {
              this.materialPickRow(g)
              if (gi < this.groups.length - 1) {
                Divider().strokeWidth(1).color('#EDEFF4').margin({ left: 16, right: 16 });
              }
            }.width('100%')
          }, (g: NodeGroup) => g.materialId)
        }.width('100%').backgroundColor(Color.White).borderRadius(12).clip(true).margin({ top: 16 })
      } else if (this.graphFocus()) {
        if (this.groups.length > 1) {
          Button('← 全部材料')
            .height(44)
            .fontSize(14)
            .fontColor('#45659A')
            .backgroundColor(Color.Transparent)
            .padding({ left: 0, right: 8 })
            .onClick(() => { this.chooseGraphMaterial(''); })
        }
        Column({ space: 4 }) {
          Text(this.graphGroup()!.name).fontSize(16).lineHeight(24).fontWeight(FontWeight.Medium)
            .fontColor('#26344B').width('100%');
          Text(this.graphGroup()!.nodes.length + ' 个考点 · ' + this.distinctPages(this.graphGroup()!.nodes).length + ' 个已导入页')
            .fontSize(12).fontColor('#626F84').width('100%');
        }.width('100%').margin({ top: this.groups.length > 1 ? 4 : 0 })
        Column({ space: 6 }) {
          Text('当前考点').fontSize(12).fontColor('#626F84').width('100%');
          Select(this.graphOptions()).selected(this.graphIndex()).value(this.graphFocus()!.title).width('100%').height(44)
            .font({ size: 14 }).fontColor('#26344B').backgroundColor(Color.White).borderRadius(10)
            .onSelect((index: number) => {
              const g = this.graphGroup();
              if (g && g.nodes[index]) { this.focusRelation(g.nodes[index].id); }
            });
        }.width('100%').margin({ top: 16 })
        Row({ space: 10 }) {
          Toggle({ type: ToggleType.Switch, isOn: this.graphSuggestions })
            .selectedColor('#365FC1')
            .onChange((value: boolean) => { this.graphSuggestions = value; });
          Text('显示 AI 建议（未确认）').fontSize(13).fontColor('#4D5A70').layoutWeight(1);
        }.width('100%').margin({ top: 12 })
        Column({ space: 10 }) {
          Text('先修知识（' + this.graphLinks(true).length + '）')
            .fontSize(15).fontWeight(FontWeight.Medium).fontColor('#4D5A70').width('100%');
          if (this.graphLinks(true).length === 0) {
            Text(this.graphSuggestions ? '当前没有可显示的先修关系。' : '暂无已确认的先修关系，可开启 AI 建议查看。')
              .fontSize(13).lineHeight(20).fontColor('#6B7789').width('100%');
          }
          ForEach(this.graphLinks(true), (link: RelationLink) => { this.relationRow(link, 'before') }, (link: RelationLink) => link.id)
          if (this.graphLinks(true).length > 0) { this.graphConnector() }
          this.focusCard()
          if (this.graphLinks(false).length > 0) { this.graphConnector() }
          Text('后续知识（' + this.graphLinks(false).length + '）')
            .fontSize(15).fontWeight(FontWeight.Medium).fontColor('#4D5A70').width('100%');
          if (this.graphLinks(false).length === 0) {
            Text(this.graphSuggestions ? '当前没有可显示的后续关系。' : '暂无已确认的后续关系，可开启 AI 建议查看。')
              .fontSize(13).lineHeight(20).fontColor('#6B7789').width('100%');
          }
          ForEach(this.graphLinks(false), (link: RelationLink) => { this.relationRow(link, 'after') }, (link: RelationLink) => link.id)
        }.width('100%').margin({ top: 20 })
        Text('点选关联考点继续探索；箭头表示先修方向，虚线关系为未确认的 AI 建议。')
          .fontSize(12).lineHeight(19).fontColor('#6B7789').width('100%').margin({ top: 16 });
        Button((this.graphExpanded ? '收起' : '展开') + '本材料全部知识点（' + this.graphGroup()!.nodes.length + '）')
          .height(44).width('100%').fontSize(14).fontColor('#365FC1').backgroundColor(Color.Transparent)
          .margin({ top: 8 })
          .onClick(() => { this.graphExpanded = !this.graphExpanded; });
        if (this.graphExpanded) {
          Column() {
            ForEach(this.graphGroup()!.nodes, (n: UNode, idx: number) => {
              Column() {
                this.nodeRow(n)
                if (idx < this.graphGroup()!.nodes.length - 1) {
                  Divider().strokeWidth(1).color('#EDEFF4').margin({ left: 16, right: 16 });
                }
              }.width('100%')
            }, (n: UNode) => n.id)
          }.width('100%').backgroundColor(Color.White).borderRadius(12).clip(true).margin({ top: 4 })
        }
      }
    }.width('100%').alignItems(HorizontalAlign.Start)
  }

  private openNode(n: UNode): void {
    const p: StudyParam = {
      materialId: n.material_id,
      nodeId: n.id,
      nodeTitle: n.title,
      pageNo: n.page_no,
      tab: 'practice',
      courseId: this.param.courseId ? this.param.courseId : '',
      examId: this.param.examId ? this.param.examId : '',
      source: this.param.source,
      personal: this.param.source === 'personal'
    };
    this.stack.pushPathByName('study', p);
  }

  private statusOptions(): SelectOption[] {
    const vals: string[] = ['', 'needs_improvement', 'mastering', 'proficient', 'unverified', 'untested'];
    const out: SelectOption[] = [];
    for (let i = 0; i < vals.length; i++) {
      const o: SelectOption = { value: vals[i] === '' ? '全部状态' : statusLabel(vals[i]) };
      out.push(o);
    }
    return out;
  }

  // 目录行：标题、状态与页码在同一行读，原文只留一行，整行可点。
  @Builder
  nodeRow(n: UNode) {
    Row({ space: 12 }) {
      Column({ space: 5 }) {
        Text(n.title).fontSize(16).lineHeight(23).fontWeight(FontWeight.Medium).fontColor('#26344B')
          .maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%');
        Row({ space: 6 }) {
          Text(statusLabel(n.status)).fontSize(12).fontColor(statusColor(n.status));
          Text('·').fontSize(12).fontColor('#C0C7D3');
          Text('第 ' + n.page_no + ' 页').fontSize(12).fontColor('#626F84');
        }.width('100%')
        if (n.evidence_quote) {
          Text(n.evidence_quote).fontSize(12).lineHeight(18).fontColor('#626F84')
            .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%');
        }
      }.alignItems(HorizontalAlign.Start).layoutWeight(1)
      Text('›').fontSize(20).fontColor('#94A0B2');
    }
    .width('100%')
    .padding({ left: 16, right: 14, top: 14, bottom: 14 })
    .onClick(() => { this.openNode(n); })
    .stateStyles({
      normal: { .backgroundColor(Color.Transparent) },
      pressed: { .backgroundColor('#F2F4F9') }
    })
  }

  build() {
    NavDestination() {
      Column() {
        Row() {
          Button('← 返回')
            .height(44)
            .fontSize(14)
            .fontColor('#45659A')
            .backgroundColor(Color.Transparent)
            .padding({ left: 0, right: 8 })
            .onClick(() => { this.stack.pop(); })
          Blank()
          Text(this.loading ? '正在读取…' : (this.allNodes.length > 0 ? this.allNodes.length + ' 个考点 · 真实数据' : ''))
            .fontSize(12)
            .fontColor('#626F84')
        }
        .width('100%')
        .height(44)
        .padding({ left: 20, right: 20, top: 4 })

        Text(this.title)
          .fontSize(26)
          .lineHeight(34)
          .fontWeight(FontWeight.Bold)
          .fontColor('#26344B')
          .maxLines(2)
          .textOverflow({ overflow: TextOverflow.Ellipsis })
          .width('100%')
          .padding({ left: 20, right: 20 })
          .margin({ top: 2 })

        Row({ space: 20 }) {
          this.viewTab('目录', 0)
          this.viewTab('关系图', 1)
        }
        .width('100%')
        .padding({ left: 20, right: 20 })
        .margin({ top: 4 })

        if (!this.msg) {
          Row({ space: 10 }) {
            TextInput({ placeholder: '按名称搜索考点', text: this.keyword })
              .height(44)
              .fontSize(14)
              .fontColor('#26344B')
              .placeholderColor('#626F84')
              .placeholderFont({ size: 14 })
              .backgroundColor(Color.White)
              .borderRadius(10)
              .padding({ left: 12, right: 12 })
              .layoutWeight(1)
              .onChange((v: string) => { this.keyword = v; this.rebuild(); })
            Select(this.statusOptions())
              .selected(this.statusIdx)
              .value(this.statusIdx === 0 ? '全部状态' : statusLabel(this.statusFilter))
              .width(120)
              .height(44)
              .font({ size: 13 })
              .fontColor('#3E4C63')
              .backgroundColor(Color.White)
              .borderRadius(10)
              .onSelect((index: number) => {
                const vals: string[] = ['', 'needs_improvement', 'mastering', 'proficient', 'unverified', 'untested'];
                this.statusIdx = index;
                this.statusFilter = vals[index];
                this.rebuild();
              })
          }
          .width('100%')
          .padding({ left: 20, right: 20 })
          .margin({ top: 12 })
        }

        if (this.param.source === 'personal' && this.currentExamId) {
          Row({ space: 12 }) {
            Text('个人材料纳入后与当前考试共用同一预算。')
              .fontSize(12)
              .lineHeight(18)
              .fontColor('#626F84')
              .layoutWeight(1)
            Button(this.enrolling ? '纳入中…' : '纳入当前考试')
              .height(44)
              .fontSize(14)
              .fontColor('#365FC1')
              .backgroundColor(Color.Transparent)
              .padding({ left: 8, right: 0 })
              .enabled(!this.enrolling)
              .onClick(() => { this.enrollCurrent(); })
          }
          .width('100%')
          .padding({ left: 20, right: 20 })
          .margin({ top: 4 })
          if (this.enqMsg) {
            Text(this.enqMsg)
              .fontSize(12)
              .lineHeight(18)
              .fontColor(this.enqMsg.indexOf('已纳入') === 0 ? '#4F7A5C' : '#AF5B4A')
              .width('100%')
              .padding({ left: 20, right: 20 })
              .margin({ top: 2 })
          }
        }

        if (this.loading) {
          Text('正在加载知识目录…').fontSize(14).fontColor('#626F84').padding({ left: 20, right: 20, top: 24 });
        } else if (this.msg) {
          Column({ space: 12 }) {
            Text('无法打开这个目录').fontSize(19).fontWeight(FontWeight.Bold).fontColor('#26344B');
            Text(this.msg).fontSize(13).lineHeight(20).fontColor('#AF5B4A').width('100%');
            Button('返回')
              .height(44)
              .fontSize(14)
              .fontColor('#45659A')
              .backgroundColor(Color.Transparent)
              .padding({ left: 0, right: 8 })
              .onClick(() => { this.stack.pop(); });
          }
          .alignItems(HorizontalAlign.Start)
          .width('100%')
          .padding({ left: 20, right: 20, top: 24 });
        } else if (this.allNodes.length === 0) {
          Text('这个范围还没有可读的考点。可能材料尚未共享确认，或还没有建立关系。')
            .fontSize(14).lineHeight(22).fontColor('#626F84').width('100%')
            .padding({ left: 20, right: 20, top: 24 });
        } else if (this.view === 0) {
          Scroll(this.scroller) {
            Column({ space: 28 }) {
              ForEach(this.groups, (g: NodeGroup) => {
                Column() {
                  Row({ space: 8 }) {
                    Text(g.name).fontSize(14).lineHeight(20).fontWeight(FontWeight.Medium).fontColor('#4D5A70')
                      .maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis }).layoutWeight(1);
                    Text(g.nodes.length + ' 个').fontSize(12).fontColor('#6B7789');
                  }.width('100%').padding({ bottom: 8 })
                  Column() {
                    ForEach(g.nodes, (n: UNode, idx: number) => {
                      Column() {
                        this.nodeRow(n)
                        if (idx < g.nodes.length - 1) {
                          Divider().strokeWidth(1).color('#EDEFF4').margin({ left: 16, right: 16 });
                        }
                      }.width('100%')
                    }, (n: UNode) => n.id)
                  }.width('100%').backgroundColor(Color.White).borderRadius(12).clip(true)
                }.alignItems(HorizontalAlign.Start).width('100%')
              }, (g: NodeGroup) => g.materialId)
            }.width('100%').padding({ left: 20, right: 20, top: 16, bottom: 32 })
          }.layoutWeight(1).scrollBar(BarState.Off).onScroll((xOffset: number, yOffset: number) => { this.scrollY = yOffset; }).align(Alignment.Top)
        } else {
          Scroll() {
            Column({ space: 10 }) {
              this.graphPanel()
            }.width('100%').padding({ left: 20, right: 20, top: 16, bottom: 32 })
          }.layoutWeight(1).scrollBar(BarState.Off).align(Alignment.Top)
        }
      }
      .width('100%')
      .height('100%')
      .backgroundColor('#F6F7FB')
    }
    .hideTitleBar(true)
    .onShown(() => { this.disposed = false; this.fetch(true); })
  }
}
