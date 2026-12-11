import { common } from '@kit.AbilityKit';
import { AppStore } from '../common/AppStore';
import { StudyApi, CompanionVM } from '../common/StudyApi';
import { CompanionPrefsStore } from './CompanionPrefsStore';

// 跨 NavDestination 的全局陪伴层：只显示真实鲸鱼与按需面板，空白区域透传。
// 只在本应用内覆盖，不申请系统悬浮窗；考试/作答安静时隐藏，退出恢复偏好。
@Component
export struct GlobalCompanionLayer {
  stack: NavPathStack = new NavPathStack();
  @StorageLink('companionPlacement') placement: string = 'global';
  @StorageLink('companionHidden') hidden: boolean = false;
  @StorageLink('simQuiet') @Watch('onEnv') simQuiet: boolean = false;
  @StorageLink('appForeground') @Watch('onEnv') appForeground: boolean = true;
  @StorageLink('oceanPageActive') @Watch('onEnv') oceanPageActive: boolean = false;
  @StorageLink('authGen') @Watch('onAuth') authGen: number = 0;
  @StorageLink('companionVersion') @Watch('onVer') companionVersion: number = 0;
  @State name: string = '小考';
  @State tone: string = 'calm';
  @State motion: string = 'standard';
  @State quiet: boolean = false;
  @State fishX: number = 260;
  @State fishY: number = 420;
  @State screenW: number = 390;
  @State screenH: number = 844;
  @State panelOpen: boolean = false;
  @State dragging: boolean = false;
  @State petScale: number = 1;
  @State angle: number = 0;
  @State bubble: string = '点点我，或拖我去别的页面。';
  @State restText: string = '';
  @State msg: string = '';
  @State ready: boolean = false;
  @State prefsLoaded: boolean = false;
  @State navDepth: number = 0;
  private depthTimer: number = -1;
  private startX: number = 0;
  private positionSeq: number = 0;
  private lastNx: number = -1;
  private lastNy: number = -1;
  private sizeKnown: boolean = false;
  private startY: number = 0;
  private fingerX: number = 0;
  private fingerY: number = 0;
  private dragged: boolean = false;
  private lastTap: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void {
    this.disposed = false;
    this.navDepth = this.stack.size();
    this.ready = AppStore.ensureApi() !== undefined;
    this.depthTimer = setInterval(() => {
      const depth = this.stack.size();
      if (depth !== this.navDepth) { this.navDepth = depth; }
      const apiReady = AppStore.ensureApi() !== undefined;
      if (apiReady !== this.ready) {
        this.ready = apiReady;
        if (apiReady) { this.load(); }
      }
    }, 300);
    this.load();
    this.loadPosition();
  }

  aboutToDisappear(): void {
    this.disposed = true;
    if (this.depthTimer >= 0) { clearInterval(this.depthTimer); this.depthTimer = -1; }
    this.setDragging(false);
    this.panelOpen = false;
  }

  onAuth(): void {
    this.panelOpen = false;
    this.setDragging(false);
    this.bubble = '点点我，或拖我去别的页面。';
    this.msg = '';
    this.ready = AppStore.ensureApi() !== undefined;
    this.prefsLoaded = false;
    this.load();
    this.loadPosition();
  }

  onVer(): void { this.ready = AppStore.ensureApi() !== undefined; this.load(); }
  onEnv(): void {
    this.ready = AppStore.ensureApi() !== undefined;
    if (!this.appForeground || this.oceanPageActive) {
      this.panelOpen = false;
      this.setDragging(false);
    }
  }

  private api(): StudyApi | undefined { return AppStore.ensureApi(); }

  private async load(): Promise<void> {
    const api = this.api();
    if (!api) { this.ready = false; return; }
    this.ready = true;
    const gen = AppStore.authGen;
    try {
      const c = await api.getCompanion();
      if (gen !== AppStore.authGen || this.disposed) { return; }
      this.apply(c);
      this.prefsLoaded = true;
    } catch (e) {
      // 保留当前显示；首次恢复失败不猜测 hidden，保持不显示直到成功。
    }
  }

  private apply(c: CompanionVM): void {
    this.name = c.nickname ? c.nickname : '小考';
    this.tone = (c.appearance && c.appearance.tone) ? c.appearance.tone : 'calm';
    this.motion = (c.prefs && c.prefs.motion) ? c.prefs.motion : 'standard';
    this.quiet = c.quiet;
    this.hidden = c.hidden;
    const p = (c.prefs && c.prefs.placement) ? c.prefs.placement : (c.hidden ? 'hidden' : 'global');
    this.placement = p;
    AppStorage.setOrCreate('companionPlacement', p);
    AppStorage.setOrCreate('companionHidden', c.hidden);
  }

  private async loadPosition(): Promise<void> {
    const my = ++this.positionSeq;
    const identity = AppStore.identity;
    const api = this.api();
    const base = api ? api.base : AppStore.server;
    const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
    const saved = await CompanionPrefsStore.loadPosition(ctx, identity, base);
    const apiNow = this.api();
    const baseNow = apiNow ? apiNow.base : AppStore.server;
    if (my !== this.positionSeq || this.disposed || AppStore.identity !== identity || baseNow !== base) {
      return;
    }
    if (saved && typeof saved.nx === 'number' && typeof saved.ny === 'number') {
      this.lastNx = saved.nx;
      this.lastNy = saved.ny;
      this.fishX = this.denormX(saved.nx);
      this.fishY = this.denormY(saved.ny);
    } else if (saved && typeof saved.x === 'number' && typeof saved.y === 'number') {
      // 兼容旧版本绝对 vp；等真实 onAreaChange 后再归一化，避免用默认 390×844 造成漂移。
      this.fishX = this.clampX(saved.x);
      this.fishY = this.clampY(saved.y);
      if (this.sizeKnown) { this.rememberNormalized(); }
    } else {
      this.fishX = this.clampX(this.screenW - 118);
      this.fishY = this.clampY(this.screenH - 190);
      if (this.sizeKnown) { this.rememberNormalized(); }
    }
  }

  private async savePosition(): Promise<void> {
    this.rememberNormalized();
    const identity = AppStore.identity;
    const api = this.api();
    const base = api ? api.base : AppStore.server;
    const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
    await CompanionPrefsStore.savePosition(ctx, identity, base, this.lastNx, this.lastNy);
  }

  private rememberNormalized(): void {
    const xMin = 8;
    const xMax = Math.max(120, this.screenW - 116);
    const yMin = 80;
    const yMax = Math.max(160, this.screenH - 170);
    this.lastNx = (this.fishX - xMin) / Math.max(1, xMax - xMin);
    this.lastNy = (this.fishY - yMin) / Math.max(1, yMax - yMin);
  }

  private denormX(nx: number): number {
    const xMin = 8;
    const xMax = Math.max(120, this.screenW - 116);
    return this.clampX(xMin + nx * Math.max(1, xMax - xMin));
  }

  private denormY(ny: number): number {
    const yMin = 80;
    const yMax = Math.max(160, this.screenH - 170);
    return this.clampY(yMin + ny * Math.max(1, yMax - yMin));
  }

  private visible(): boolean {
    // 先无条件读取所有可观察依赖，避免 && 短路导致首次渲染不登记状态依赖。
    const ready = this.ready;
    const loaded = this.prefsLoaded;
    const placement = this.placement;
    const hidden = this.hidden;
    const simQuiet = this.simQuiet;
    const foreground = this.appForeground;
    const oceanActive = this.oceanPageActive;
    const depth = this.navDepth;
    return ready && loaded && placement === 'global' && !hidden && !simQuiet && foreground && !(oceanActive && depth === 0);
  }

  private clampX(x: number): number {
    return Math.max(8, Math.min(this.screenW - 116, x));
  }

  private clampY(y: number): number {
    return Math.max(80, Math.min(this.screenH - 170, y));
  }

  private setDragging(value: boolean): void {
    this.dragging = value;
    AppStorage.setOrCreate('oceanDragActive', value);
  }

  // 触摸事件会冒泡；在局部的鱼/面板/按钮上终止冒泡，避免同一触摸继续传给下层页面。
  // 跨层“点击同时命中下层”由 monopolizeEvents 解决（API 11），不能给全屏空白加拦截。
  private sealTouch(event: TouchEvent): void {
    event.stopPropagation();
  }

  private touchFish(event: TouchEvent): void {
    event.stopPropagation();
    if (event.type === TouchType.Down && event.touches.length > 0) {
      this.fingerX = event.touches[0].windowX;
      this.fingerY = event.touches[0].windowY;
      this.startX = this.fishX;
      this.startY = this.fishY;
      this.dragged = false;
      this.setDragging(true);
    } else if (event.type === TouchType.Move && this.dragging && event.touches.length > 0) {
      const dx = event.touches[0].windowX - this.fingerX;
      const dy = event.touches[0].windowY - this.fingerY;
      if (Math.abs(dx) + Math.abs(dy) > 5) { this.dragged = true; }
      this.fishX = this.clampX(this.startX + dx);
      this.fishY = this.clampY(this.startY + dy);
    } else if (event.type === TouchType.Up) {
      this.setDragging(false);
      if (this.dragged) {
        this.savePosition();
        this.bubble = '换个地方陪你。';
      } else if (Date.now() - this.lastTap < 350) {
        this.lastTap = 0;
        this.roll();
      } else {
        this.lastTap = Date.now();
        this.panelOpen = !this.panelOpen;
        this.pet();
      }
    } else if (event.type === TouchType.Cancel) {
      this.setDragging(false);
    }
  }

  private pet(): void {
    if (this.motion !== 'off') {
      this.petScale = 1.1;
      setTimeout(() => { this.petScale = 1; }, 220);
    }
    this.bubble = this.quiet ? '安静陪着你，我在这。' : '摸摸收到，我在。';
  }

  private roll(): void {
    if (this.motion !== 'off') {
      this.angle = 360;
      setTimeout(() => { this.angle = 0; }, 520);
    }
    this.bubble = '看我翻个跟头！';
  }

  private playBubbles(): void {
    this.bubble = '泡泡飘起来了，慢慢来就好。';
    this.restText = '';
  }

  private async rest(): Promise<void> {
    this.bubble = '一起慢慢呼吸，不用急着完成什么。';
    this.restText = '陪你呼吸 3 分钟';
    const api = this.api();
    if (api) {
      const gen = AppStore.authGen;
      try {
        await api.companionEvent('rest', '{}');
        if (gen === AppStore.authGen) { AppStore.bumpCompanion(); }
      } catch (e) {
        if (gen === AppStore.authGen) { this.msg = '本次呼吸记录未同步，可继续。'; }
      }
    }
  }

  private async saveQuiet(value: boolean): Promise<void> {
    const api = this.api();
    this.quiet = value;
    if (api) {
      const gen = AppStore.authGen;
      try {
        await api.saveCompanion(this.name, this.tone, this.motion, value, this.hidden, this.placement);
        if (gen === AppStore.authGen) { AppStore.bumpCompanion(); }
      } catch (e) {
        if (gen === AppStore.authGen) { this.quiet = !value; this.msg = '安静设置未保存。'; }
      }
    }
  }

  private async hide(): Promise<void> {
    const api = this.api();
    this.panelOpen = false;
    this.hidden = true;
    AppStorage.setOrCreate('companionHidden', true);
    if (api) {
      const gen = AppStore.authGen;
      try {
        await api.saveCompanion(this.name, this.tone, this.motion, this.quiet, true, this.placement);
        if (gen === AppStore.authGen) { AppStore.bumpCompanion(); }
      } catch (e) {
        if (gen === AppStore.authGen) { this.hidden = false; AppStorage.setOrCreate('companionHidden', false); this.msg = '隐藏设置未保存。'; }
      }
    }
  }

  private panelLeft(): number {
    return Math.max(12, Math.min(this.fishX - 150, this.screenW - 304));
  }

  private panelTop(): number {
    return Math.max(74, this.fishY - 226);
  }

  build() {
    Stack({ alignContent: Alignment.TopStart }) {
      if (this.visible()) {
        if (this.panelOpen) {
          Column({ space: 8 }) {
            Row({ space: 8 }) {
              Text(this.name).fontSize(15).fontWeight(FontWeight.Bold).fontColor('#245B47');
              Text('· 学习搭子').fontSize(12).fontColor('#7A8E84').layoutWeight(1);
              Button('收起', { type: ButtonType.Normal }).height(44).fontSize(13)
                .backgroundColor(Color.Transparent).fontColor('#556')
                .hitTestBehavior(HitTestMode.Block)
                .monopolizeEvents(true)
                .onTouch((event: TouchEvent) => { this.sealTouch(event); })
                .onClick(() => { this.panelOpen = false; });
            }.width('100%')
            Text(this.quiet ? '安静陪伴中，我不主动说话。' : this.bubble).fontSize(13).lineHeight(20).fontColor('#294A40').width('100%');
            if (this.restText) { Text(this.restText).fontSize(12).fontColor('#39785B').width('100%'); }
            Row({ space: 6 }) {
              Button('摸摸', { type: ButtonType.Normal }).height(44).fontSize(13).layoutWeight(1)
                .hitTestBehavior(HitTestMode.Block)
                .monopolizeEvents(true)
                .onTouch((event: TouchEvent) => { this.sealTouch(event); })
                .onClick(() => { this.pet(); })
              Button('翻身', { type: ButtonType.Normal }).height(44).fontSize(13).layoutWeight(1)
                .hitTestBehavior(HitTestMode.Block)
                .monopolizeEvents(true)
                .onTouch((event: TouchEvent) => { this.sealTouch(event); })
                .onClick(() => { this.roll(); })
              Button('泡泡', { type: ButtonType.Normal }).height(44).fontSize(13).layoutWeight(1)
                .hitTestBehavior(HitTestMode.Block)
                .monopolizeEvents(true)
                .onTouch((event: TouchEvent) => { this.sealTouch(event); })
                .onClick(() => { this.playBubbles(); })
            }.width('100%')
            Row({ space: 6 }) {
              Button('呼吸', { type: ButtonType.Normal }).height(44).fontSize(13).layoutWeight(1)
                .hitTestBehavior(HitTestMode.Block)
                .monopolizeEvents(true)
                .onTouch((event: TouchEvent) => { this.sealTouch(event); })
                .onClick(() => { this.rest(); })
              Button(this.quiet ? '恢复回应' : '安静', { type: ButtonType.Normal }).height(44).fontSize(13).layoutWeight(1)
                .hitTestBehavior(HitTestMode.Block)
                .monopolizeEvents(true)
                .onTouch((event: TouchEvent) => { this.sealTouch(event); })
                .onClick(() => { this.saveQuiet(!this.quiet); })
              Button('隐藏', { type: ButtonType.Normal }).height(44).fontSize(13).fontColor('#AF5B4A')
                .hitTestBehavior(HitTestMode.Block)
                .monopolizeEvents(true)
                .onTouch((event: TouchEvent) => { this.sealTouch(event); })
                .onClick(() => { this.hide(); })
            }.width('100%')
            if (this.msg) { Text(this.msg).fontSize(12).fontColor('#AF5B4A').width('100%'); }
          }.width(292).padding(12).backgroundColor('#F1F8F3').borderRadius(14)
            .position({ x: this.panelLeft(), y: this.panelTop() })
            .hitTestBehavior(HitTestMode.Default)
            .monopolizeEvents(true)
            // 面板空白处也在本层吃掉触摸；按钮已 Block 掉祖先，不会抢按钮点击。
            .onTouch((event: TouchEvent) => { this.sealTouch(event); })
        }
        Stack() {
          Image($rawfile('sea-whale.svg')).width(100).height(90).objectFit(ImageFit.Contain).hitTestBehavior(HitTestMode.None)
        }.width(100).height(90).scale({ x: this.petScale, y: this.petScale })
          .rotate({ angle: this.angle })
          .id('global-companion-fish')
          .animation({ duration: this.motion === 'standard' ? 300 : 0, curve: Curve.EaseOut })
          .position({ x: this.fishX, y: this.fishY })
          .hitTestBehavior(HitTestMode.Block)
          .monopolizeEvents(true)
          .accessibilityText('小考，可拖动、点击展开、双击翻身')
          .focusable(true)
          .onKeyEvent((event: KeyEvent) => {
            if (event.keyCode === 2072) { this.panelOpen = false; }
          })
          .onBlur(() => { this.setDragging(false); })
          .onTouch((event: TouchEvent) => { this.touchFish(event); })
      }
    }.width('100%').height('100%').hitTestBehavior(HitTestMode.Transparent)
      .onAreaChange((_old: Area, area: Area) => {
        this.screenW = Number(area.width);
        this.screenH = Number(area.height);
        this.sizeKnown = true;
        if (this.lastNx >= 0 && this.lastNy >= 0) {
          this.fishX = this.denormX(this.lastNx);
          this.fishY = this.denormY(this.lastNy);
        } else {
          this.fishX = this.clampX(this.fishX);
          this.fishY = this.clampY(this.fishY);
          this.rememberNormalized();
        }
      })
  }
}