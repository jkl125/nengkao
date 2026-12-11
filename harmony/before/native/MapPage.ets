import { AppStore, MapParam, StudyParam, statusLabel, statusColor } from '../common/AppStore';
import { StudyApi, Node, MapNode, Edge } from '../common/StudyApi';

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

interface GraphPos {
  id: string;
  x: number;
  y: number;
  r: number;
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
  @State canvasH: number = 280;
  @State currentExamId: string = '';
  @State enqMsg: string = '';
  @State enrolling: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private ctx: CanvasRenderingContext2D = new CanvasRenderingContext2D(new RenderingContextSettings(true));
  private positions: GraphPos[] = [];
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
    const nodes = this.filteredNodes();
    this.groups = this.buildGroups(nodes);
    const cols = 3;
    const rows = nodes.length === 0 ? 1 : Math.ceil(nodes.length / cols);
    this.canvasH = Math.max(280, 70 + rows * 96);
    if (this.view === 1) {
      this.drawGraph();
    }
  }

  // 3 列网格、行距 96vp：保证最小间距、80 节点不重叠、字号 11vp 可读；canvasH 由 rebuild 同步。
  private layoutPositions(nodes: UNode[], width: number): GraphPos[] {
    const cols = 3;
    const padX = 30;
    const top = 46;
    const rowH = 96;
    const pos: GraphPos[] = [];
    for (let i = 0; i < nodes.length; i++) {
      const col = i % cols;
      const row = Math.floor(i / cols);
      let x = width / 2;
      if (cols > 1) {
        x = padX + (width - 2 * padX) * (col / (cols - 1));
      }
      const y = top + row * rowH;
      const p: GraphPos = { id: nodes[i].id, x: x, y: y, r: 14 };
      pos.push(p);
    }
    return pos;
  }

  private drawGraph(): void {
    const width = this.ctx.width;
    if (width <= 0) {
      return;
    }
    this.ctx.clearRect(0, 0, width, this.canvasH);
    this.ctx.fillStyle = '#F7FAF8';
    this.ctx.fillRect(0, 0, width, this.canvasH);
    const nodes = this.filteredNodes();
    if (nodes.length === 0) {
      this.positions = [];
      return;
    }
    const pos = this.layoutPositions(nodes, width);
    this.positions = pos;
    const findPos = (id: string): GraphPos | undefined => {
      for (let i = 0; i < pos.length; i++) {
        if (pos[i].id === id) {
          return pos[i];
        }
      }
      return undefined;
    };
    this.ctx.lineWidth = 1;
    for (let i = 0; i < this.edges.length; i++) {
      const e = this.edges[i];
      const a = findPos(e.from_node_id);
      const b = findPos(e.to_node_id);
      if (a && b) {
        this.ctx.beginPath();
        this.ctx.strokeStyle = e.confirmed ? '#7FA893' : '#C2CCC6';
        this.ctx.setLineDash(e.confirmed ? [] : [4, 4]);
        this.ctx.moveTo(a.x, a.y);
        this.ctx.lineTo(b.x, b.y);
        this.ctx.stroke();
      }
    }
    this.ctx.setLineDash([]);
    this.ctx.font = '11vp sans-serif';
    for (let i = 0; i < pos.length; i++) {
      const p = pos[i];
      let status = '';
      let label = '';
      for (let j = 0; j < nodes.length; j++) {
        if (nodes[j].id === p.id) {
          status = nodes[j].status;
          label = nodes[j].title;
          break;
        }
      }
      this.ctx.beginPath();
      this.ctx.fillStyle = statusColor(status);
      this.ctx.arc(p.x, p.y, p.r, 0, 2 * Math.PI);
      this.ctx.fill();
      this.ctx.fillStyle = '#2C3E34';
      const short = label.length > 7 ? label.substring(0, 7) : label;
      this.ctx.fillText(short, p.x - 34, p.y + p.r + 15);
    }
  }

  // 画布点击命中：就近圆点（含容差）直接打开稳定 materialId/nodeId 知识点。
  private handleTap(x: number, y: number): void {
    let best: GraphPos | undefined = undefined;
    let bestD = 1000000000;
    for (let i = 0; i < this.positions.length; i++) {
      const p = this.positions[i];
      const dx = p.x - x;
      const dy = p.y - y;
      const d = dx * dx + dy * dy;
      if (d < bestD) {
        bestD = d;
        best = p;
      }
    }
    if (!best) {
      return;
    }
    const reach = (best.r + 26) * (best.r + 26);
    if (bestD > reach) {
      return;
    }
    const nodes = this.filteredNodes();
    for (let i = 0; i < nodes.length; i++) {
      if (nodes[i].id === best.id) {
        this.openNode(nodes[i]);
        return;
      }
    }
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

  @Builder
  nodeRow(n: UNode) {
    Row({ space: 10 }) {
      Column({ space: 5 }) {
        Row({ space: 8 }) {
          Text(n.title).fontSize(15).fontWeight(FontWeight.Medium).layoutWeight(1);
          Text(statusLabel(n.status)).fontSize(11).fontColor(statusColor(n.status));
        }.width('100%')
        Text('第 ' + n.page_no + ' 页' + (n.evidence_quote ? ' · ' + n.evidence_quote : '')).fontSize(12).fontColor('#738A75').maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis });
      }.alignItems(HorizontalAlign.Start).layoutWeight(1)
      Text('›').fontSize(20).fontColor('#99A');
    }
    .width('100%')
    .padding({ top: 14, bottom: 14, left: 14, right: 14 })
    .backgroundColor(Color.White)
    .borderRadius(10)
    .onClick(() => { this.openNode(n); })
  }

  build() {
    NavDestination() {
      Column() {
        Row({ space: 10 }) {
          Button('← 返回').fontSize(13).height(38).onClick(() => { this.stack.pop(); })
          Column({ space: 2 }) {
            Text(this.title).fontSize(18).fontWeight(FontWeight.Bold).maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis });
            Text(this.allNodes.length + ' 个考点 · 真实数据').fontSize(11).fontColor('#748B7A');
          }.alignItems(HorizontalAlign.Start).layoutWeight(1)
        }.width('100%').padding({ left: 12, right: 12, top: 10, bottom: 10 })

        Row({ space: 8 }) {
          Button('目录').height(38).layoutWeight(1).fontSize(13)
            .backgroundColor(this.view === 0 ? '#157F63' : '#E7EEE9').fontColor(this.view === 0 ? '#FFFFFF' : '#3E5A4B')
            .onClick(() => { this.view = 0; })
          Button('关系图').height(38).layoutWeight(1).fontSize(13)
            .backgroundColor(this.view === 1 ? '#157F63' : '#E7EEE9').fontColor(this.view === 1 ? '#FFFFFF' : '#3E5A4B')
            .onClick(() => { this.view = 1; this.drawGraph(); })
        }.width('100%').padding({ left: 12, right: 12 })

        Row({ space: 8 }) {
          TextInput({ placeholder: '按名称搜索考点', text: this.keyword }).onChange((v: string) => { this.keyword = v; this.rebuild(); }).layoutWeight(1);
          Select(this.statusOptions()).value(this.statusIdx === 0 ? '全部状态' : statusLabel(this.statusFilter)).selected(this.statusIdx).onSelect((index: number) => {
            const vals: string[] = ['', 'needs_improvement', 'mastering', 'proficient', 'unverified', 'untested'];
            this.statusIdx = index;
            this.statusFilter = vals[index];
            this.rebuild();
          }).width(120);
        }.width('100%').padding({ left: 12, right: 12, top: 8, bottom: 8 })

        if (this.param.source === 'personal' && this.currentExamId) {
          Column({ space: 4 }) {
            Button(this.enrolling ? '纳入中…' : '纳入当前考试（无需共享）').height(40).enabled(!this.enrolling).onClick(() => { this.enrollCurrent(); }).width('100%');
            Text('个人材料纳入后与当前考试共用同一预算。').fontSize(11).fontColor('#748B7A').width('100%');
            if (this.enqMsg) {
              Text(this.enqMsg).fontSize(11).fontColor('#607C65').width('100%');
            }
          }.width('100%').padding({ left: 12, right: 12, bottom: 6 })
        }

        if (this.loading) {
          Text('正在加载知识目录…').fontSize(14).fontColor('#748B7A').padding(28);
        } else if (this.msg) {
          Column({ space: 12 }) {
            Text('无法打开这个目录').fontSize(16).fontWeight(FontWeight.Bold);
            Text(this.msg).fontSize(13).fontColor('#8A2B2B');
            Button('返回').height(40).onClick(() => { this.stack.pop(); });
          }.alignItems(HorizontalAlign.Start).padding(20).width('100%');
        } else if (this.allNodes.length === 0) {
          Text('这个范围还没有可读的考点。可能材料尚未共享确认，或还没有建立关系。').fontSize(14).fontColor('#7D8F7D').padding(24).width('100%');
        } else if (this.view === 0) {
          Scroll(this.scroller) {
            Column({ space: 12 }) {
              ForEach(this.groups, (g: NodeGroup) => {
                Column({ space: 8 }) {
                  Text(g.name).fontSize(13).fontColor('#5C7A66').fontWeight(FontWeight.Medium);
                  ForEach(g.nodes, (n: UNode) => {
                    this.nodeRow(n)
                  }, (n: UNode) => n.id)
                }.alignItems(HorizontalAlign.Start).width('100%')
              }, (g: NodeGroup) => g.materialId)
            }.width('100%').padding({ left: 12, right: 12, bottom: 24 })
          }.layoutWeight(1).scrollBar(BarState.Off).onScroll((xOffset: number, yOffset: number) => { this.scrollY = yOffset; }).align(Alignment.Top)
        } else {
          Scroll() {
            Column({ space: 10 }) {
              Canvas(this.ctx)
                .width('100%')
                .height(this.canvasH)
                .backgroundColor('#F7FAF8')
                .onReady(() => { this.drawGraph(); })
                .onClick((event: ClickEvent) => { this.handleTap(event.x, event.y); })
              Text('点按图上的圆点可直接打开对应知识点；实线=已确认，虚线=AI 建议未确认。下方列表为辅助，图本身可点击。').fontSize(11).fontColor('#748B7A').width('100%');
              ForEach(this.filteredNodes(), (n: UNode) => {
                this.nodeRow(n)
              }, (n: UNode) => n.id)
            }.width('100%').padding({ left: 12, right: 12, bottom: 24 })
}.layoutWeight(1).scrollBar(BarState.Off).align(Alignment.Top)
        }
      }
      .width('100%')
      .height('100%')
      .backgroundColor('#F3F6F4')
    }
    .hideTitleBar(true)
    .onShown(() => { this.fetch(true); })
  }
}