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
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void {
    this.load();
  }

  aboutToDisappear(): void {
    this.disposed = true;
  }

  onAuthChange(): void {
    this.notes = [];
    this.msg = '';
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
      const r = await api.notesContext(this.materialId, this.nodeId);
      if (gen !== AppStore.authGen || this.disposed) {
        return;
      }
      this.notes = r.notes;
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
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
        Row() {
          Text('我的笔记与收藏').fontSize(16).fontWeight(FontWeight.Bold).layoutWeight(1);
          Button('收藏本知识点').height(36).fontSize(12).enabled(!this.busy).onClick(() => { this.favorite(); });
        }.width('100%')
        Text('仅自己可见，默认不进入公共课程；保留本知识点的材料、页码与出处。').fontSize(11).fontColor('#748B7A').width('100%');
        if (this.msg) {
          Text(this.msg).fontSize(12).fontColor('#607C65').width('100%');
        }
        Text(this.nodeTitle + ' · 第 ' + this.pageNo + ' 页' + (this.evidenceQuote ? ' · 出处：“' + this.evidenceQuote + '”' : '')).fontSize(12).fontColor('#748B7A').maxLines(2).width('100%');
        TextArea({ placeholder: '写下你的理解、易错点或想记住的一句话', text: this.body }).height(90).onChange((v: string) => { this.body = v; }).width('100%');
        Row({ space: 10 }) {
          Button(this.busy ? '保存中…' : (this.editingId ? '保存修改' : '保存笔记')).height(42).layoutWeight(1).enabled(!this.busy).onClick(() => { this.save(); });
          if (this.editingId) {
            Button('取消编辑').height(42).layoutWeight(1).onClick(() => { this.editingId = ''; this.body = ''; });
          }
        }.width('100%')
        ForEach(this.notes, (n: NoteVM) => {
          Column({ space: 6 }) {
            Row({ space: 8 }) {
              Text(n.kind === 'favorite' ? '收藏' : '笔记').fontSize(11).fontColor(n.kind === 'favorite' ? '#9A6200' : '#157F63');
              Text('第 ' + n.page_no + ' 页').fontSize(11).fontColor('#748B7A');
            }.width('100%')
            if (n.source_available === false) {
              Text(n.source_warning ? n.source_warning : '来源已撤回，暂无法打开原页').fontSize(11).fontColor('#9A6200').width('100%');
            }
            if (n.body) {
              Text(n.body).fontSize(13).lineHeight(20).width('100%');
            }
            if (n.quote && n.source_available !== false) {
              Text('“' + n.quote + '”').fontSize(11).fontColor('#48537A').width('100%');
            }
            Row({ space: 14 }) {
              if (n.kind === 'note' && n.source_available !== false) {
                Text('编辑').fontSize(12).fontColor('#157F63').onClick(() => { this.startEdit(n); });
              }
              Text('删除').fontSize(12).fontColor('#AF5B4A').onClick(() => { this.remove(n.id); });
            }.width('100%')
          }.alignItems(HorizontalAlign.Start).padding(12).backgroundColor('#FBFCFE').borderRadius(10).width('100%')
        }, (n: NoteVM) => n.id)
        if (this.notes.length === 0) {
          Text('还没有针对这个知识点的笔记或收藏。').fontSize(13).fontColor('#7D8F7D').padding(12).width('100%');
        }
      }.width('100%').padding(16)
    }.width('100%').height('100%').scrollBar(BarState.Off).align(Alignment.Top)
  }
}