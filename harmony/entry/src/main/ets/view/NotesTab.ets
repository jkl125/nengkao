import { AppStore } from '../common/AppStore';
import { StudyApi, NoteVM } from '../common/StudyApi';

// 笔记页：仅本人可见；保留 materialId/nodeId/page/quote。编辑用“新建+删除旧条”（API17 无 PATCH）。
// 组件常驻（由父页可见性切换），未保存草稿保留；异步请求用 authGen + disposed 隔离。
@Component
export struct NotesTab {
  materialId: string = '';
  nodeId: string = '';
  pageNo: number = 1;
  nodeTitle: string = '';
  evidenceQuote: string = '';
  @State notes: NoteVM[] = [];
  @State body: string = '';
  @State editingId: string = '';
  @State msg: string = '';
  @State busy: boolean = false;
  @State loading: boolean = false;
  @State loadFailed: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private disposed: boolean = false;
  private seq: number = 0;

  aboutToAppear(): void {
    this.disposed = false;
    this.load();
  }

  aboutToDisappear(): void {
    this.disposed = true;
    this.seq++;
  }

  onAuthChange(): void {
    this.notes = [];
    this.msg = '';
    this.loadFailed = false;
    this.load();
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private async load(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务。';
      this.loading = false;
      return;
    }
    const gen = AppStore.authGen;
    const my = ++this.seq;
    const wasFailed = this.loadFailed;
    this.loading = true;
    try {
      const r = await api.notesContext(this.materialId, this.nodeId);
      if (my !== this.seq || gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.notes = r.notes;
      this.loadFailed = false;
      if (wasFailed) {
        this.msg = '';
      }
    } catch (e) {
      if (my === this.seq && gen === AppStore.authGen && !this.disposed) {
        this.loadFailed = true;
        this.msg = (e as Error).message;
      }
    } finally {
      if (my === this.seq) {
        this.loading = false;
      }
    }
  }

  private async save(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务。';
      return;
    }
    if (!this.body.trim()) {
      this.msg = '先写一点内容再保存';
      return;
    }
    this.busy = true;
    this.msg = '';
    const gen = AppStore.authGen;
    try {
      if (this.editingId) {
        // 原位更新同一 id：保留创建时间/来源；失败不会产生重复或半编辑
        await api.updateNote(this.editingId, this.body, this.evidenceQuote, this.pageNo);
        if (gen !== AppStore.authGen) {
          return;
        }
        this.editingId = '';
        this.msg = '笔记已更新';
      } else {
        await api.createNote(this.materialId, this.nodeId, this.pageNo, this.evidenceQuote, this.body, 'note', 'node');
        if (gen !== AppStore.authGen) {
          return;
        }
        this.msg = '已保存到我的笔记';
        // 真实保存成功后向服务端确认第一笔记纪念；失败不伪造成长
        try {
          await api.companionEvent('first_note', '{}');
          AppStore.bumpCompanion();
        } catch (e2) {
          // 纪念确认失败不影响笔记保存
        }
      }
      this.body = '';
      await this.load();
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

  private async favorite(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务。';
      return;
    }
    this.busy = true;
    this.msg = '';
    const gen = AppStore.authGen;
    try {
      await api.createNote(this.materialId, this.nodeId, this.pageNo, this.evidenceQuote, '', 'favorite', this.evidenceQuote ? 'quote' : 'node');
      if (gen !== AppStore.authGen) {
        return;
      }
      this.msg = '已收藏这个知识点';
      await this.load();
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

  private startEdit(n: NoteVM): void {
    this.editingId = n.id;
    this.body = n.body;
  }

  private async remove(id: string): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    const gen = AppStore.authGen;
    try {
      await api.deleteNote(id);
      if (gen !== AppStore.authGen) {
        return;
      }
      await this.load();
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    }
  }

  build() {
    Scroll() {
      Column({ space: 12 }) {
        Row({ space: 8 }) {
          Text('我的笔记与收藏').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#26344B').layoutWeight(1);
          Button('收藏本知识点', { type: ButtonType.Normal }).height(44).fontSize(14).enabled(!this.busy)
            .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.favorite(); });
        }.width('100%')
        Text('仅自己可见，默认不进入公共课程；保留本知识点的材料、页码与出处。').fontSize(13).lineHeight(20).fontColor('#626F84').width('100%');
        if (this.msg) {
          Text(this.msg).fontSize(13).lineHeight(20).fontColor('#626F84').width('100%');
        }
        Text(this.nodeTitle + ' · 第 ' + this.pageNo + ' 页' + (this.evidenceQuote ? ' · 出处：“' + this.evidenceQuote + '”' : ''))
          .fontSize(13).lineHeight(20).fontColor('#626F84').maxLines(3).width('100%');
        if (this.loading && this.notes.length === 0) {
          Text('正在读取笔记…').fontSize(14).fontColor('#626F84').width('100%');
        }
        if (this.loadFailed && !this.loading) {
          Row() {
            Button('重新读取笔记', { type: ButtonType.Normal }).height(44).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.load(); });
          }.width('100%')
        }
        Text(this.editingId ? '编辑笔记内容' : '笔记内容').fontSize(13).fontColor('#626F84').width('100%');
        TextArea({ placeholder: '写下你的理解、易错点或想记住的一句话', text: this.body }).height(100).onChange((v: string) => { this.body = v; }).width('100%');
        Row({ space: 8 }) {
          Button(this.busy ? '保存中…' : (this.editingId ? '保存修改' : '保存笔记'), { type: ButtonType.Normal }).height(46).layoutWeight(1)
            .borderRadius(9).backgroundColor('#365FC1').fontColor('#FFFFFF')
            .enabled(!this.busy).onClick(() => { this.save(); });
          if (this.editingId) {
            Button('取消编辑', { type: ButtonType.Normal }).height(46).width(96).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor('#626F84')
              .enabled(!this.busy).onClick(() => { this.editingId = ''; this.body = ''; });
          }
        }.width('100%')
        ForEach(this.notes, (n: NoteVM) => {
          Column({ space: 8 }) {
            Text((n.kind === 'favorite' ? '收藏' : '笔记') + ' · 第 ' + n.page_no + ' 页')
              .fontSize(13).fontColor(n.kind === 'favorite' ? '#9A6200' : '#365FC1').width('100%');
            if (n.source_available === false) {
              Text(n.source_warning ? n.source_warning : '来源已撤回，暂无法打开原页').fontSize(13).lineHeight(20).fontColor('#9A6200').width('100%');
            }
            if (n.body) {
              Text(n.body).fontSize(15).lineHeight(23).fontColor('#26344B').width('100%');
            }
            if (n.quote && n.source_available !== false) {
              Text('“' + n.quote + '”').fontSize(13).lineHeight(21).fontColor('#48537A')
                .padding(10).backgroundColor('#F7F9FF').borderRadius(8).width('100%');
            }
            Row({ space: 8 }) {
              Blank()
              if (n.kind === 'note' && n.source_available !== false) {
                Button('编辑', { type: ButtonType.Normal }).height(44).fontSize(14)
                  .backgroundColor(Color.Transparent).fontColor('#365FC1')
                  .onClick(() => { this.startEdit(n); });
              }
              Button('删除', { type: ButtonType.Normal }).height(44).fontSize(14)
                .backgroundColor(Color.Transparent).fontColor('#AF5B4A')
                .onClick(() => { this.remove(n.id); });
            }.width('100%')
          }.alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#FFFFFF').borderRadius(12).width('100%')
        }, (n: NoteVM) => n.id)
        if (!this.loading && this.notes.length === 0 && !this.msg) {
          Text('还没有针对这个知识点的笔记或收藏。').fontSize(14).lineHeight(21).fontColor('#626F84').padding(12).width('100%');
        }
      }.width('100%').padding({ left: 20, right: 20, top: 8, bottom: 24 })
    }.width('100%').height('100%').scrollBar(BarState.Off).align(Alignment.Top)
  }
}