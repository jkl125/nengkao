// 抽象波浪海：三层几何波面，API17 Canvas 绘制，不使用位图背景。
// 只在海洋页启用；减少/关闭动效时保持静态层次，前后台/隐藏时停止绘制。
@Component
export struct AbstractWaveSea {
  @Prop @Watch('onRun') active: boolean = false;
  @Prop @Watch('onRun') night: boolean = false;
  @Prop @Watch('onRun') motion: string = 'standard';
  @StorageLink('appForeground') @Watch('onRun') appForeground: boolean = true;
  private settings: RenderingContextSettings = new RenderingContextSettings(true);
  private ctx: CanvasRenderingContext2D = new CanvasRenderingContext2D(this.settings);
  private timer: number = -1;
  private phase: number = 0;
  private w: number = 0;
  private h: number = 0;
  private disposed: boolean = false;

  aboutToAppear(): void { this.disposed = false; this.start(); }
  aboutToDisappear(): void { this.disposed = true; this.stop(); }

  onRun(): void { this.start(); }

  private start(): void {
    this.stop();
    this.draw();
    if (this.active && this.appForeground && this.motion === 'standard' && !this.disposed) {
      this.timer = setInterval(() => {
        this.phase = this.phase + 0.055;
        this.draw();
      }, 90);
    }
  }

  private stop(): void {
    if (this.timer >= 0) {
      clearInterval(this.timer);
      this.timer = -1;
    }
  }

  private wave(base: number, amplitude: number, speed: number, color: string, offset: number): void {
    const ctx = this.ctx;
    const w = this.w;
    const h = this.h;
    if (w <= 0 || h <= 0) { return; }
    ctx.beginPath();
    ctx.moveTo(0, h);
    ctx.lineTo(0, base);
    for (let x = 0; x <= w + 8; x = x + 8) {
      const y = base + Math.sin((x / w) * Math.PI * 2 + this.phase * speed + offset) * amplitude;
      ctx.lineTo(x, y);
    }
    ctx.lineTo(w, h);
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
  }

  private draw(): void {
    const ctx = this.ctx;
    const w = this.w;
    const h = this.h;
    if (w <= 0 || h <= 0) { return; }
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = this.night ? '#082D49' : '#EAF7FF';
    ctx.fillRect(0, 0, w, h);
    const far = this.night ? '#0D4762' : '#C9E9F4';
    const mid = this.night ? '#0E5E75' : '#8FD4E5';
    const near = this.night ? '#166F84' : '#4DAEC5';
    this.wave(h * 0.50, 9, 0.75, far, 0.1);
    this.wave(h * 0.64, 12, 1.00, mid, 1.5);
    this.wave(h * 0.79, 15, 1.28, near, 3.0);
  }

  build() {
    Canvas(this.ctx)
      .width('100%')
      .height('100%')
      .onReady(() => { this.draw(); })
      .onAreaChange((_old: Area, area: Area) => {
        this.w = Number(area.width);
        this.h = Number(area.height);
        this.draw();
      })
  }
}