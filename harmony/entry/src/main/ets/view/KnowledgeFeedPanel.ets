import { AppStore, StudyParam } from '../common/AppStore';
import { StudyApi, CompanionKnowledgeItem } from '../common/StudyApi';

// 知识投喂：只读服务端已按权限剪枝的知识点；用户主动选择后才投喂。
// 不写作答/掌握度/成绩；重复当天同一知识点由服务端幂等，不伪造成功。
@Component
export struct KnowledgeFeedPanel {
  stack: NavPathStack = new NavPathStack();
  onFed: (item: CompanionKnowledgeItem, created: boolean) => void = () => {};
  @State open: boolean = false;
  @State loading: boolean = false;
  @State busyNode: string = '';
  @State examId: string = '';
  @State items: CompanionKnowledgeItem[] = [];
  @State note: string = '';
  @State fedToday: number = 0;
  @State msg: string = '';
  @State error: string = '';
  @State query: string = '';
  @State revealed: string = '';
  private revision: number = 0;
  @State showAll: boolean = false;
  @StorageLink('authGen') @Watch('onAuth') authGen: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void { this.disposed = false; }
  aboutToDisappear(): void { this.disposed = true; this.revision++; this.busyNode = ''; }

  onAuth(): void {
    this.revision++;
    this.busyNode = '';
    this.query = '';
    this.revealed = '';
    this.items = [];
    this.examId = '';
    this.note = '';
    this.msg = '';
    this.error = '';
    this.fedToday = 0;
    if (this.open) { this.load(); }
  }

  private api(): StudyApi | undefined { return AppStore.ensureApi(); }

  private async load(): Promise<void> {
    const request = ++this.revision;
    this.items = [];
    this.examId = '';
    this.fedToday = 0;
    this.revealed = '';
    this.note = '';
    const api = this.api();
    if (!api) {
      this.error = '还没有连接服务，无法读取知识点。';
      this.loading = false;
      return;
    }
    const gen = AppStore.authGen;
    this.loading = true;
    this.error = '';
    this.msg = '';
    try {
      const ex = await api.exams();
      if (gen !== AppStore.authGen || this.disposed || request !== this.revision) { return; }
      const eid = ex.current_exam_id ? ex.current_exam_id : (ex.exams.length > 0 ? ex.exams[0].id : '');
      if (!eid) {
        this.items = [];
        this.note = '还没有当前考试，请先在“资料/课程”里选择考试。';
        return;
      }
      const r = await api.companionKnowledge(eid);
      if (gen !== AppStore.authGen || this.disposed || request !== this.revision) { return; }
      this.examId = r.exam_id ? r.exam_id : eid;
      this.items = r.items ? r.items : [];
      this.note = r.note ? r.note : '';
      this.fedToday = r.fed_today_count ? r.fed_today_count : 0;
      this.showAll = false;
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed && request === this.revision) {
        this.error = (e as Error).message;
      }
    } finally {
      if (gen === AppStore.authGen && !this.disposed && request === this.revision) { this.loading = false; }
    }
  }

  private matches(): CompanionKnowledgeItem[] {
    const key = this.query.trim().toLowerCase();
    return this.items.filter((item: CompanionKnowledgeItem): boolean =>
      (item.title + ' ' + item.material_filename + ' ' + item.evidence_quote).toLowerCase().includes(key));
  }

  private toggle(): void {
    if (this.busyNode) { return; }
    this.open = !this.open;
    if (this.open) { this.load(); }
  }

  private openNode(item: CompanionKnowledgeItem): void {
    const p: StudyParam = { materialId: item.material_id, nodeId: item.node_id, pageNo: item.page_no, tab: 'source', source: 'ocean' };
    this.stack.pushPathByName('study', p);
  }

  private markFed(nodeId: string): void {
    const next: CompanionKnowledgeItem[] = [];
    for (let i = 0; i < this.items.length; i++) {
      const item = this.items[i];
      next.push({
        node_id: item.node_id,
        material_id: item.material_id,
        title: item.title,
        page_no: item.page_no,
        evidence_quote: item.evidence_quote,
        material_filename: item.material_filename,
        evidence_verified: item.evidence_verified,
        fed_today: item.node_id === nodeId ? true : item.fed_today
      });
    }
    this.items = next;
  }

  private async feed(item: CompanionKnowledgeItem): Promise<void> {
    if (this.busyNode || !this.examId || item.fed_today) { return; }
    const api = this.api();
    if (!api) {
      this.error = '还没有连接服务，投喂未执行。';
      return;
    }
    const gen = AppStore.authGen;
    const request = this.revision;
    this.busyNode = item.node_id;
    this.msg = '';
    this.error = '';
    try {
      const r = await api.feedCompanion(this.examId, item.node_id);
      if (gen !== AppStore.authGen || this.disposed || request !== this.revision) { return; }
      const created = r.created === true;
      if (r.fed_today_count !== undefined) {
        this.fedToday = r.fed_today_count;
      } else if (created) {
        this.fedToday = this.fedToday + 1;
      }
      this.msg = created ? ('喂到「' + item.title + '」啦，只记录陪伴，不增加掌握度。') : (r.note ? r.note : '这个知识点今天已经喂过了。');
      this.markFed(item.node_id);
      this.onFed(item, created);
    } catch (e) {
      if (gen === AppStore.authGen && !this.disposed && request === this.revision) {
        this.error = '投喂没有成功：' + (e as Error).message + '；可重试。';
      }
    } finally {
      if (gen === AppStore.authGen && request === this.revision) { this.busyNode = ''; }
    }
  }

  build() {
    Column({ space: 10 }) {
      Row({ space: 8 }) {
        Text('知识投喂').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').layoutWeight(1);
        Button(this.open ? '收起' : '选择知识点', { type: ButtonType.Normal }).height(44).fontSize(14)
          .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.toggle(); });
      }.width('100%')
      Text('先用自己的话讲一遍，再展开原文核对。投喂只记陪伴，不计成绩。').fontSize(13).lineHeight(20).fontColor('#626F84').width('100%');
      if (this.open) {
        if (this.loading) {
          Text('正在读取可投喂知识点…').fontSize(14).fontColor('#626F84').width('100%');
        }
        if (this.error) {
          Row({ space: 8 }) {
            Text(this.error).fontSize(13).lineHeight(20).fontColor('#AF5B4A').layoutWeight(1);
            Button('重试', { type: ButtonType.Normal }).height(44).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.load(); });
          }.width('100%')
        }
        if (this.note) {
          Text(this.note).fontSize(13).lineHeight(20).fontColor('#626F84').width('100%');
        }
        if (!this.loading && this.items.length === 0 && !this.note) {
          Text('当前没有可投喂的知识点；去资料里选择有引文的材料后再来。').fontSize(13).lineHeight(20).fontColor('#626F84').width('100%');
        }
        if (!this.loading && !this.error && this.items.length === 0) {
          Row() {
            Button('重新检查', { type: ButtonType.Normal }).height(44).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.load(); });
          }.width('100%')
        }
        if (this.items.length > 0) {
          TextInput({ text: this.query, placeholder: '搜索考点、资料或原文' }).height(44).fontSize(14)
            .backgroundColor('#EDF6F7').borderRadius(10).onChange((value: string) => {
              this.query = value; this.showAll = false; this.revealed = '';
            })
          if (this.matches().length === 0) {
            Button('没有匹配项 · 清空搜索').backgroundColor(Color.Transparent).fontColor('#176675')
              .onClick(() => { this.query = ''; })
          }
        }
        ForEach(this.showAll ? this.matches() : this.matches().slice(0, 3), (item: CompanionKnowledgeItem) => {
          Column({ space: 6 }) {
            Text(item.title).fontSize(15).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
            Text((item.material_filename ? item.material_filename : '材料') + ' · 第 ' + item.page_no + ' 页').fontSize(13).lineHeight(20).fontColor('#626F84').width('100%');
            if (this.revealed === item.node_id) {
              Text('“' + item.evidence_quote + '”').fontSize(13).lineHeight(20).fontColor('#48537A').width('100%');
            }
            Row({ space: 4 }) {
              Button(this.revealed === item.node_id ? '收起原文' : '核对原文', { type: ButtonType.Normal })
                .height(44).fontSize(14).layoutWeight(1).backgroundColor(Color.Transparent).fontColor('#176675')
                .onClick(() => { this.revealed = this.revealed === item.node_id ? '' : item.node_id; })
              Button(item.fed_today ? '已投喂' : (this.busyNode === item.node_id ? '投喂中…' : '投喂'), { type: ButtonType.Normal })
                .height(44).fontSize(14).layoutWeight(1)
                .backgroundColor(Color.Transparent)
                .fontColor(item.fed_today ? '#626F84' : '#365FC1')
                .enabled(!this.busyNode && !item.fed_today).onClick(() => { this.feed(item); });
              Button('看原页', { type: ButtonType.Normal }).height(44).fontSize(14).layoutWeight(1)
                .backgroundColor(Color.Transparent).fontColor('#365FC1')
                .onClick(() => { this.openNode(item); });
            }.width('100%')
          }.alignItems(HorizontalAlign.Start).padding(12).backgroundColor('#F7F9FF').borderRadius(10).width('100%')
        }, (item: CompanionKnowledgeItem) => item.node_id + ':' + (item.fed_today ? 'fed' : 'new'))
        if (this.matches().length > 3) {
          Row() {
            Button(this.showAll ? '收起知识点' : ('更多知识点（' + (this.matches().length - 3).toString() + '）'), { type: ButtonType.Normal })
              .height(44).fontSize(14).backgroundColor(Color.Transparent).fontColor('#365FC1')
              .onClick(() => { this.showAll = !this.showAll; });
          }.width('100%')
        }
        if (this.fedToday > 0) {
          Text('今天已投喂 ' + this.fedToday.toString() + ' 个知识点；重复投喂不会增加次数。').fontSize(12).lineHeight(18).fontColor('#626F84').width('100%');
        }
        if (this.msg) {
          Text(this.msg).fontSize(13).lineHeight(20).fontColor('#365FC1').width('100%');
        }
      }
    }.width('100%')
  }
}