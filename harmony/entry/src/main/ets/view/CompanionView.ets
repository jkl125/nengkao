import { AppStore } from '../common/AppStore';
import { StudyApi, CompanionVM } from '../common/StudyApi';

// 原创小考：触摸/投喂动效、以明确 restUntil 截止时间的休息计时、安静陪伴、收起/唤回。
// tone 影响配色、motion 控制动效；模拟开始暂停休息计时（按截止时间恢复/结束，不卡死）；成长不写成绩/掌握度。
@Component
export struct CompanionView {
  docked: boolean = true;
  @State name: string = '小考';
  @State tone: string = 'calm';
  @State motion: string = 'standard';
  @State quiet: boolean = false;
  @State hidden: boolean = false;
  @State mood: string = 'idle';
  @State petScale: number = 1;
  @State open: boolean = false;
  @State bubble: string = '我是小考。点点我，或者带我一起学。';
  @State restLeft: number = 0;
  @StorageLink('authGen') @Watch('onAuth') authGen: number = 0;
  @StorageLink('companionVersion') @Watch('onVer') ver: number = 0;
  @StorageLink('simQuiet') @Watch('onSim') simQuiet: boolean = false;
  private restUntil: number = 0;
  private restTimer: number = -1;

  aboutToAppear(): void {
    this.load();
    if (this.restUntil > Date.now()) {
      this.scheduleRest();
    }
  }

  aboutToDisappear(): void {
    this.stopRestTimer();
  }

  onAuth(): void {
    this.reset();
    this.load();
  }

  onVer(): void {
    this.load();
  }

  onSim(): void {
    if (this.simQuiet) {
      this.open = false;
      // 暂停计时但保留 restUntil；模拟结束后按截止时间恢复或结束
      this.stopRestTimer();
    } else if (this.restUntil > Date.now()) {
      this.scheduleRest();
    } else if (this.restUntil > 0) {
      this.finishRest();
    }
  }

  private api(): StudyApi | undefined {
    return AppStore.ensureApi();
  }

  private reset(): void {
    this.name = '小考';
    this.tone = 'calm';
    this.motion = 'standard';
    this.quiet = false;
    this.hidden = false;
    this.open = false;
    this.bubble = '我是小考。点点我，或者带我一起学。';
  }

  private async load(): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    const gen = AppStore.authGen;
    try {
      const c = await api.getCompanion();
      if (gen !== AppStore.authGen) {
        return;
      }
      this.apply(c);
    } catch (e) {
      // 保留当前显示；联网后随 companionVersion 变化重试
    }
  }

  private apply(c: CompanionVM): void {
    this.name = c.nickname ? c.nickname : '小考';
    this.tone = (c.appearance && c.appearance.tone) ? c.appearance.tone : 'calm';
    this.motion = (c.prefs && c.prefs.motion) ? c.prefs.motion : 'standard';
    this.quiet = c.quiet;
    this.hidden = c.hidden;
  }

  private animateScale(to: number): void {
    if (this.motion === 'off') {
      return;
    }
    const dur = this.motion === 'reduce' ? 120 : 240;
    animateTo({ duration: dur, curve: Curve.EaseOut }, () => { this.petScale = to; });
    setTimeout(() => {
      animateTo({ duration: dur, curve: Curve.EaseOut }, () => { this.petScale = 1; });
    }, dur + 40);
  }

  private speak(text: string, mood: string): void {
    if (this.quiet || this.simQuiet) {
      return;
    }
    this.bubble = text;
    this.mood = mood;
    this.open = true;
  }

  private pet(): void {
    this.animateScale(1.12);
    if (this.quiet) {
      this.open = true;
      this.bubble = '安静陪伴中，我在这。';
      return;
    }
    this.speak('收到摸摸！这次换我陪着你。', 'happy');
  }

  private feed(): void {
    this.animateScale(1.18);
    this.speak('咔嚓，饼干收到了！这块不用拿成绩来换。', 'fed');
  }

  private toneBg(): string {
    if (this.tone === 'lively') {
      return '#FBF1E1';
    }
    if (this.tone === 'standard') {
      return '#EAF2FF';
    }
    return '#E9F3EE';
  }

  private scheduleRest(): void {
    this.stopRestTimer();
    this.tickRest();
    if (this.restUntil > 0 && !this.simQuiet) {
      this.restTimer = setInterval(() => { this.tickRest(); }, 1000);
    }
  }

  private tickRest(): void {
    if (this.restUntil <= 0) {
      this.restLeft = 0;
      return;
    }
    const left = Math.max(0, Math.ceil((this.restUntil - Date.now()) / 1000));
    this.restLeft = left;
    if (left <= 0) {
      this.finishRest();
    }
  }

  private startRest(): void {
    const api = this.api();
    if (api) {
      api.companionEvent('rest', '{}').catch(() => {});
    }
    this.restUntil = Date.now() + 180000;
    this.restLeft = 180;
    this.mood = 'resting';
    this.bubble = '我先陪你歇 3 分钟，想继续随时说。';
    this.open = true;
    this.scheduleRest();
  }

  private finishRest(): void {
    this.stopRestTimer();
    this.restUntil = 0;
    this.restLeft = 0;
    this.mood = 'idle';
    this.bubble = '休息结束啦。想继续就继续，也可以再歇一会。';
  }

  private stopRestTimer(): void {
    if (this.restTimer >= 0) {
      clearInterval(this.restTimer);
      this.restTimer = -1;
    }
  }

  private endRest(): void {
    this.restUntil = 0;
    this.stopRestTimer();
    this.restLeft = 0;
    this.mood = 'idle';
    this.bubble = '休息结束啦。我们慢慢来。';
  }

  private restLabel(): string {
    const m = Math.floor(this.restLeft / 60);
    const s = this.restLeft % 60;
    return m + ':' + s.toString().padStart(2, '0');
  }

  private async saveQuiet(v: boolean): Promise<void> {
    const api = this.api();
    this.quiet = v;
    if (api) {
      try {
        await api.saveCompanion(this.name, this.tone, this.motion, v, this.hidden);
        AppStore.bumpCompanion();
      } catch (e) {
        this.quiet = !v;
      }
    }
  }

  private async hideCompanion(): Promise<void> {
    const api = this.api();
    this.hidden = true;
    this.open = false;
    if (api) {
      try {
        await api.saveCompanion(this.name, this.tone, this.motion, this.quiet, true);
        AppStore.bumpCompanion();
      } catch (e) {
        this.hidden = false;
      }
    }
  }

  private async restoreCompanion(): Promise<void> {
    const api = this.api();
    this.hidden = false;
    if (api) {
      try {
        await api.saveCompanion(this.name, this.tone, this.motion, this.quiet, false);
        AppStore.bumpCompanion();
      } catch (e) {
        this.hidden = true;
      }
    }
    if (this.restUntil > Date.now()) {
      this.scheduleRest();
    } else if (this.restUntil > 0) {
      this.finishRest();
    }
  }

  build() {
    Column({ space: 6 }) {
      if (this.hidden) {
        Button('唤回小考').height(36).fontSize(12).backgroundColor('#F1F8F3').fontColor('#245B47').onClick(() => { this.restoreCompanion(); });
      } else {
        if (this.open && !this.simQuiet) {
          Column({ space: 8 }) {
            Row() {
              Text(this.name).fontSize(13).fontWeight(FontWeight.Bold).fontColor('#245B47');
              Text('· 学习搭子').fontSize(12).fontColor('#7A8E84').layoutWeight(1);
              Button('关闭').height(44).fontSize(13).backgroundColor(Color.Transparent).fontColor('#556').onClick(() => { this.open = false; });
            }.width('100%')
            Text(this.quiet ? '安静陪伴中，我不主动说话。' : this.bubble).fontSize(12).lineHeight(18).fontColor('#294A40').width('100%');
            if (this.restLeft > 0) {
              Row() {
                Text('一起休息 ' + this.restLabel()).fontSize(12).fontColor('#39785B').layoutWeight(1);
                Button('结束休息').height(44).fontSize(13).onClick(() => { this.endRest(); });
              }.width('100%').padding(6).backgroundColor('#EDF5F0').borderRadius(8)
            }
            Row({ space: 6 }) {
              Button('摸摸').height(44).fontSize(13).onClick(() => { this.pet(); });
              Button('喂块饼干').height(44).fontSize(13).onClick(() => { this.feed(); });
              Button('一起歇会').height(44).fontSize(13).onClick(() => { this.startRest(); });
            }.width('100%')
            Row({ space: 6 }) {
              Button(this.quiet ? '恢复回应' : '安静陪伴').height(44).fontSize(13).layoutWeight(1).onClick(() => { this.saveQuiet(!this.quiet); });
              Button('暂时收起').height(44).fontSize(13).layoutWeight(1).onClick(() => { this.hideCompanion(); });
            }.width('100%')
          }.width(286).padding(12).backgroundColor(this.toneBg()).borderRadius(14).alignItems(HorizontalAlign.Start)
        }
        Button() {
          Image($r('app.media.app_icon')).id('companion-character').width(64).height(64).scale({ x: this.petScale, y: this.petScale }).opacity(this.simQuiet ? 0.4 : 1);
        }
        .width(72)
        .height(72)
        .backgroundColor(Color.Transparent)
        .onClick(() => { this.pet(); })
      }
    }
    .alignItems(this.docked ? HorizontalAlign.End : HorizontalAlign.Center)
    .margin({ right: this.docked ? 14 : 0, bottom: this.docked ? 74 : 0 })
  }
}