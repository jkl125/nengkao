import { UiTheme } from './UiTheme';
import { AppStore } from '../common/AppStore';
import { StudyApi, CompanionMilestone } from '../common/StudyApi';

// 小考设置与纪念（NavDestination 根）。Select 索引和显示文字均绑定现有状态，支持异步加载恢复。
@Component
export struct CompanionPage {
  stack: NavPathStack = new NavPathStack();
  @State nickname: string = '小考';
  @State tone: string = 'calm';
  @State motion: string = 'standard';
  @State quiet: boolean = false;
  @State hidden: boolean = false;
  @State placement: string = 'global';
  @State milestones: CompanionMilestone[] = [];
  @State msg: string = '';
  @State busy: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;

  aboutToAppear(): void {
    this.load();
  }

  onAuthChange(): void {
    this.milestones = [];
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
      const c = await api.getCompanion();
      if (gen !== AppStore.authGen) {
        return;
      }
      this.nickname = c.nickname;
      this.tone = (c.appearance && c.appearance.tone) ? c.appearance.tone : 'calm';
      this.motion = (c.prefs && c.prefs.motion) ? c.prefs.motion : 'standard';
      this.quiet = c.quiet;
      this.hidden = c.hidden;
      const p = (c.prefs && c.prefs.placement) ? c.prefs.placement : (c.hidden ? 'hidden' : 'global');
      this.placement = p;
      AppStorage.setOrCreate('companionPlacement', p);
      AppStorage.setOrCreate('companionHidden', c.hidden);
      this.milestones = c.milestones ? c.milestones : [];
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    }
  }

  private async save(): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    this.busy = true;
    this.msg = '';
    const gen = AppStore.authGen;
    try {
      const effectiveHidden = this.hidden || this.placement === 'hidden';
      await api.saveCompanion(this.nickname, this.tone, this.motion, this.quiet, effectiveHidden, this.placement);
      if (gen !== AppStore.authGen) {
        return;
      }
      this.hidden = effectiveHidden;
      AppStorage.setOrCreate('companionPlacement', this.placement);
      AppStorage.setOrCreate('companionHidden', effectiveHidden);
      AppStore.bumpCompanion();
      this.msg = '小考设置已保存（显示范围即时生效）。';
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

  private async rest(): Promise<void> {
    const api = this.api();
    if (!api) {
      return;
    }
    const gen = AppStore.authGen;
    try {
      await api.companionEvent('rest', '{}');
      if (gen !== AppStore.authGen) {
        return;
      }
      this.msg = '已记录一次主动休息；休息不计分、不惩罚。';
      await this.load();
    } catch (e) {
      if (gen === AppStore.authGen) {
        this.msg = (e as Error).message;
      }
    }
  }

  private toneIndex(): number {
    if (this.tone === 'standard') {
      return 1;
    }
    if (this.tone === 'lively') {
      return 2;
    }
    return 0;
  }

  private motionIndex(): number {
    if (this.motion === 'reduce') {
      return 1;
    }
    if (this.motion === 'off') {
      return 2;
    }
    return 0;
  }

  private placementIndex(): number {
    if (this.placement === 'ocean') {
      return 1;
    }
    if (this.placement === 'hidden') {
      return 2;
    }
    return 0;
  }

  private placementOptions(): SelectOption[] {
    const labels: string[] = ['各页面陪伴', '仅小考的海', '隐藏'];
    const out: SelectOption[] = [];
    for (let i = 0; i < labels.length; i++) {
      const o: SelectOption = { value: labels[i] };
      out.push(o);
    }
    return out;
  }

  private toneOptions(): SelectOption[] {
    const labels: string[] = ['安静', '标准', '活泼'];
    const out: SelectOption[] = [];
    for (let i = 0; i < labels.length; i++) {
      const o: SelectOption = { value: labels[i] };
      out.push(o);
    }
    return out;
  }

  private motionOptions(): SelectOption[] {
    const labels: string[] = ['标准', '减少动态', '关闭动效'];
    const out: SelectOption[] = [];
    for (let i = 0; i < labels.length; i++) {
      const o: SelectOption = { value: labels[i] };
      out.push(o);
    }
    return out;
  }

  private milestoneLabel(type: string): string {
    if (type === 'focus_complete') { return '完成一次真实专注'; }
    if (type === 'first_note') { return '第一次整理笔记'; }
    if (type === 'first_answer') { return '第一次完成作答'; }
    if (type === 'learning_event') { return '继续学习'; }
    if (type === 'rest') { return '主动休息'; }
    if (type === 'comeback') { return '回来继续'; }
    return '学习纪念';
  }

  build() {
    NavDestination() {
      Column() {
        Row({ space: 10 }) {
          Button('← 返回', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).fontSize(13).fontColor('#365FC1').backgroundColor(Color.Transparent).borderRadius(8).height(44).padding({ left: 8, right: 8 }).onClick(() => { this.stack.pop(); })
          Text('小考设置与纪念').fontSize(18).fontWeight(FontWeight.Bold).layoutWeight(1);
        }.width('100%').padding({ left: 12, right: 12, top: 12, bottom: 12 }).backgroundColor(UiTheme.header('companion'))
        Scroll() {
          Column({ space: 16 }) {
            Column({ space: 12 }) {
              Text('陪伴成长与成绩、掌握度分开存储；真实笔记/作答/休息由服务端确认后生成纪念，重复请求不增加。').fontSize(12).fontColor(UiTheme.muted).lineHeight(18).width('100%');
              Row() {
                Text('昵称').fontSize(13).width(90);
                TextInput({ text: this.nickname }).height(44).borderRadius(8).onChange((v: string) => { this.nickname = v; }).layoutWeight(1);
              }.width('100%')
              Row() {
                Text('外观语气').fontSize(13).width(90);
                Select(this.toneOptions()).selected(this.toneIndex()).value(this.tone === 'standard' ? '标准' : this.tone === 'lively' ? '活泼' : '安静').fontColor('#26344B').height(44).onSelect((index: number) => {
                  const vals: string[] = ['calm', 'standard', 'lively'];
                  this.tone = vals[index] ?? 'calm';
                }).layoutWeight(1);
              }.width('100%')
              Row() {
                Text('动效偏好').fontSize(13).width(90);
                Select(this.motionOptions()).selected(this.motionIndex()).value(this.motion === 'reduce' ? '减少动态' : this.motion === 'off' ? '关闭动效' : '标准').fontColor('#26344B').height(44).onSelect((index: number) => {
                  const vals: string[] = ['standard', 'reduce', 'off'];
                  this.motion = vals[index] ?? 'standard';
                }).layoutWeight(1);
              }.width('100%')
              Row() {
                Text('显示范围').fontSize(13).width(90);
                Select(this.placementOptions()).selected(this.placementIndex()).value(this.placement === 'ocean' ? '仅小考的海' : this.placement === 'hidden' ? '隐藏' : '各页面陪伴').fontColor('#26344B').height(44).onSelect((index: number) => {
                  const vals: string[] = ['global', 'ocean', 'hidden'];
                  this.placement = vals[index] ?? 'global';
                  if (this.placement === 'hidden') { this.hidden = true; }
                  if (this.placement !== 'hidden' && this.hidden) { this.hidden = false; }
                }).layoutWeight(1);
              }.width('100%')
              Text('各页面陪伴只在本应用内显示；仅小考的海不跨页；隐藏不会唤出旧设置。考试作答中会自动避让。').fontSize(12).lineHeight(18).fontColor(UiTheme.muted).width('100%');
              Row({ space: 8 }) {
                Toggle({ type: ToggleType.Checkbox, isOn: this.quiet }).onChange((v: boolean) => { this.quiet = v; });
                Text('安静陪伴（不主动说话）').fontSize(13).lineHeight(20).layoutWeight(1);
              }.width('100%').constraintSize({minHeight:44})
              Row({ space: 8 }) {
                Toggle({ type: ToggleType.Checkbox, isOn: this.hidden }).onChange((v: boolean) => { this.hidden = v; });
                Text('临时隐藏（不改显示范围）').fontSize(13).lineHeight(20).layoutWeight(1);
              }.width('100%').constraintSize({minHeight:44})
              Row({ space: 10 }) {
                Button(this.busy ? '保存中…' : '保存设置', { type: ButtonType.Normal }).fontSize(14).fontColor(Color.White).backgroundColor('#365FC1').borderRadius(10).height(46).padding({ left: 20, right: 20 }).enabled(!this.busy).onClick(() => { this.save(); });
                Button('一起休息一下', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).fontSize(14).fontColor('#365FC1').backgroundColor(Color.Transparent).borderRadius(8).height(44).padding({ left: 12, right: 12 }).onClick(() => { this.rest(); });
              }.width('100%')
              if (this.msg) {
                Text(this.msg).fontSize(12).fontColor('#607C65').width('100%');
              }
            }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start)
            Text('阶段纪念').fontSize(18).fontWeight(FontWeight.Bold).width('100%');
            if (this.milestones.length === 0) {
              Text('完成真实学习步骤后，这里会出现阶段纪念。').fontSize(12).fontColor(UiTheme.muted).width('100%');
            }
            ForEach(this.milestones, (m: CompanionMilestone) => {
              Text(this.milestoneLabel(m.type)).fontSize(14).lineHeight(22).fontColor(UiTheme.ink).width('100%').padding({top:10,bottom:10}).border({width:{bottom:1},color:UiTheme.divider});
            }, (m: CompanionMilestone) => m.dedupe_key)
          }.width('100%').padding({left:20,right:20,top:20,bottom:32}).alignItems(HorizontalAlign.Start)
        }.layoutWeight(1).scrollBar(BarState.Off).align(Alignment.Top)
      }.width('100%').height('100%').backgroundColor(UiTheme.page('companion'))
    }
    .hideTitleBar(true)
  }
}