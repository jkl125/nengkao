import { AppStore } from '../common/AppStore';
import { StudyApi } from '../common/StudyApi';
import { image } from '@kit.ImageKit';

// 原文页：按 active 按需加载；异步完成前若组件销毁/切换则丢弃结果并释放 PixelMap，避免泄漏。
@Component
export struct SourceTab {
  materialId: string = '';
  @Prop @Watch('onPageChange') pageNo: number = 1;
  evidenceQuote: string = '';
  @Prop @Watch('onActiveChange') active: boolean = false;
  @State pixel: image.PixelMap | undefined = undefined;
  @State loading: boolean = false;
  @State msg: string = '';
  private seq: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void {
    if (this.active) {
      this.load();
    }
  }

  aboutToDisappear(): void {
    this.disposed = true;
    if (this.pixel) {
      this.pixel.release();
      this.pixel = undefined;
    }
  }

  onActiveChange(): void {
    if (this.active && !this.pixel) {
      this.load();
    }
  }

  onPageChange(): void {
    if (this.pixel) {
      this.pixel.release();
      this.pixel = undefined;
    }
    if (this.active) {
      this.load();
    }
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
    const my = ++this.seq;
    this.loading = true;
    this.msg = '';
    try {
      const buffer = await api.preview(this.materialId, this.pageNo);
      if (my !== this.seq || gen !== AppStore.authGen || this.disposed) {
        return;
      }
      const source = image.createImageSource(buffer);
      const pm = await source.createPixelMap();
      source.release();
      if (my !== this.seq || gen !== AppStore.authGen || this.disposed) {
        pm.release();
        return;
      }
      if (this.pixel) {
        this.pixel.release();
      }
      this.pixel = pm;
    } catch (e) {
      if (my === this.seq && gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    } finally {
      if (my === this.seq) {
        this.loading = false;
      }
    }
  }

  build() {
    Scroll() {
      Column({ space: 12 }) {
        Text('原文 · 第 ' + this.pageNo + ' 页').fontSize(16).fontWeight(FontWeight.Bold).width('100%');
        Text('页码按原 PDF 物理页码；共享材料仅能查看已确认共享的页码。').fontSize(11).fontColor('#748B7A').width('100%');
        if (this.evidenceQuote) {
          Text('“' + this.evidenceQuote + '”').fontSize(13).lineHeight(22).fontColor('#48537A').padding(12).backgroundColor('#F7F9FF').borderRadius(8).width('100%');
        }
        if (this.loading) {
          Text('正在加载原页…').fontSize(13).fontColor('#748B7A').width('100%');
        }
        if (this.msg) {
          Text(this.msg).fontSize(13).fontColor('#AF5B4A').width('100%');
        }
        if (this.pixel) {
          Image(this.pixel).width('100%').objectFit(ImageFit.Contain).borderRadius(8);
        } else if (!this.loading && !this.msg) {
          Button('加载原页图片').height(44).onClick(() => { this.load(); });
        }
      }.width('100%').padding(16)
    }.width('100%').height('100%').scrollBar(BarState.Off).align(Alignment.Top)
  }
}