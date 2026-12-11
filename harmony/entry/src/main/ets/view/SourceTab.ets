import { AppStore } from '../common/AppStore';
import { StudyApi } from '../common/StudyApi';
import { image } from '@kit.ImageKit';
import { SourceRequestGuard, SourceRequestToken, sourceResultCurrent } from './SourcePageRecovery';
import { normalizePageNo, recoveryText } from './StudyPageRecovery';

// 原文页：按 active 按需加载；页码/材料/账号/隐藏都会失效旧请求并释放 PixelMap。
// 失败保留当前材料与物理页，显示原因与“重试加载原页”；迟到结果不覆盖新页。
@Component
export struct SourceTab {
  @Prop @Watch('onMaterialChange') materialId: string = '';
  @Prop @Watch('onPageChange') pageNo: number = 1;
  evidenceQuote: string = '';
  @Prop @Watch('onActiveChange') active: boolean = false;
  @State pixel: image.PixelMap | undefined = undefined;
  @State loading: boolean = false;
  @State msg: string = '';
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  private guard: SourceRequestGuard = new SourceRequestGuard();
  private disposed: boolean = false;

  aboutToAppear(): void {
    this.disposed = false;
    if (this.active) {
      this.load();
    }
  }

  aboutToDisappear(): void {
    this.disposed = true;
    this.guard.invalidate();
    this.releasePixel();
    this.loading = false;
    this.msg = '';
  }

  onActiveChange(): void {
    if (this.active) {
      if (!this.pixel && !this.loading) {
        this.load();
      }
    } else {
      this.guard.invalidate();
      this.releasePixel();
      this.loading = false;
    }
  }

  onPageChange(): void {
    this.resetAndReload();
  }

  onMaterialChange(): void {
    this.resetAndReload();
  }

  onAuthChange(): void {
    this.resetAndReload();
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private resetAndReload(): void {
    this.guard.invalidate();
    this.releasePixel();
    this.msg = '';
    this.loading = false;
    if (this.active && !this.disposed) {
      this.load();
    }
  }

  private releasePixel(): void {
    if (this.pixel) {
      this.pixel.release();
      this.pixel = undefined;
    }
  }

  private current(token: SourceRequestToken): boolean {
    return sourceResultCurrent(
      this.guard,
      token,
      this.materialId,
      normalizePageNo(this.pageNo),
      AppStore.authGen,
      this.disposed
    );
  }

  private async load(): Promise<void> {
    const api = this.api();
    if (!api) {
      this.msg = '还没有连接服务，无法加载原页；请先到“我的”连接。';
      this.loading = false;
      return;
    }
    const mid = this.materialId;
    const page = normalizePageNo(this.pageNo);
    const token = this.guard.begin(mid, page, AppStore.authGen);
    this.loading = true;
    this.msg = '';
    this.releasePixel();
    try {
      const buffer = await api.preview(mid, page);
      if (!this.current(token)) {
        return;
      }
      const source = image.createImageSource(buffer);
      let pm: image.PixelMap | undefined = undefined;
      try {
        pm = await source.createPixelMap();
      } finally {
        source.release();
      }
      if (!this.current(token)) {
        if (pm) {
          pm.release();
        }
        return;
      }
      this.releasePixel();
      this.pixel = pm;
    } catch (e) {
      if (this.current(token)) {
        this.msg = recoveryText((e as Error).message);
      }
    } finally {
      if (this.current(token)) {
        this.loading = false;
      }
    }
  }

  build() {
    Scroll() {
      Column({ space: 12 }) {
        Text('原文 · 第 ' + normalizePageNo(this.pageNo) + ' 页').fontSize(16).fontWeight(FontWeight.Bold).width('100%');
        Text('页码按原 PDF 物理页码；共享材料仅能查看已确认共享的页码。').fontSize(12).fontColor('#626F84').width('100%');
        if (this.evidenceQuote) {
          Text('“' + this.evidenceQuote + '”').fontSize(13).lineHeight(22).fontColor('#48537A').padding(12).backgroundColor('#F7F9FF').borderRadius(8).width('100%');
        }
        if (this.loading) {
          Text('正在加载原页…').fontSize(13).fontColor('#626F84').width('100%');
        }
        if (this.msg) {
          Text(this.msg).fontSize(13).fontColor('#AF5B4A').lineHeight(20).width('100%');
        }
        if (this.pixel) {
          Image(this.pixel).width('100%').objectFit(ImageFit.Contain).borderRadius(8);
        } else if (!this.loading) {
          Button(this.msg ? '重试加载原页' : '加载原页图片').height(44).width('100%')
            .backgroundColor('#365FC1').fontColor('#FFFFFF')
            .onClick(() => { this.load(); });
        }
      }.width('100%').padding(16)
    }.width('100%').height('100%').scrollBar(BarState.Off).align(Alignment.Top)
  }
}