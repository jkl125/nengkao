import { AppStore, makeEmpty } from '../common/AppStore';
import { CompanionKnowledgeItem } from '../common/StudyApi';
import { AbstractWaveSea } from './AbstractWaveSea';
import { KnowledgeFeedPanel } from './KnowledgeFeedPanel';

interface SeaBubble { id: number; x: number; y: number; }

@Component
export struct OceanCompanion {
  stack: NavPathStack = new NavPathStack();
  @Prop @Watch('onActive') active: boolean = false;
  @State nickname: string = '小考';
  @State quiet: boolean = false;
  @State hidden: boolean = false;
  @State motion: string = 'standard';
  @State tone: string = 'calm';
  @State night: boolean = false;
  @State swimming: boolean = true;
  @State dragging: boolean = false;
  @State px: number = 110;
  @State py: number = 130;
  @State facing: number = 1;
  @State angle: number = 0;
  @State mascotScale: number = 1;
  @State seaWidth: number = 320;
  @State seaHeight: number = 350;
  @State msg: string = '把小书放下啦。拖着我，一起去海里转转。';
  @State error: string = '';
  @State mode: string = 'free';
  @State food: boolean = false;
  @State foodX: number = 200;
  @State foodY: number = 170;
  @State bubbles: SeaBubble[] = [];
  @State pops: number = 0;
  @State touches: number = 0;
  @State snacks: number = 0;
  @State restUntil: number = 0;
  @State remaining: number = 0;
  @State breath: string = '慢慢吸气';
  @State log: string = '来到小考的海';
  @State knowledgeTitle: string = '';
  @State knowledgeBites: number = 0;
  @State stageNote: string = '';
  @State knowledgeBubble: boolean = false;
  @State knowledgeBubbleX: number = 70;
  @State knowledgeBubbleY: number = 120;
  @StorageLink('appForeground') @Watch('onActive') appForeground: boolean = true;
  @StorageLink('authGen') @Watch('onAuth') authGen: number = 0;
  @StorageLink('companionVersion') @Watch('load') companionVersion: number = 0;
  @StorageLink('companionPlacement') placement: string = 'global';
  private timer: number = -1;
  private reactionTimer: number = -1;
  private stageNoteTimer: number = -1;
  private scroller: Scroller = new Scroller();
  private tx: number = 180;
  private ty: number = 100;
  private startX: number = 0;
  private lastDragEnd: number = 0;
  private fingerX: number = 0;
  private fingerY: number = 0;
  private dragged: boolean = false;
  private lastTap: number = 0;
  private startY: number = 0;
  private nextTurn: number = 0;

  aboutToAppear(): void { this.load(); this.onActive(); }
  aboutToDisappear(): void { this.setDragging(false); AppStorage.setOrCreate('oceanPageActive', false); this.stop(); if (this.reactionTimer >= 0) { clearTimeout(this.reactionTimer); } if (this.stageNoteTimer >= 0) { clearTimeout(this.stageNoteTimer); } }
  onActive(): void { this.setDragging(false); this.stop(); AppStorage.setOrCreate('oceanPageActive', this.active && this.appForeground); if (this.active && this.appForeground) { this.timer = setInterval(() => { this.tick(); }, 100); } }
  private stop(): void { if (this.timer >= 0) { clearInterval(this.timer); this.timer = -1; } }
  onAuth(): void { this.setDragging(false); this.bubbles = []; this.food = false; this.restUntil = 0; this.remaining = 0; this.touches = 0; this.snacks = 0; this.pops = 0; this.knowledgeBites = 0; this.knowledgeBubble = false; this.stageNote = ''; this.hidden = false; this.quiet = false; this.motion = 'standard'; this.nickname = '小考'; this.log = '来到小考的海'; this.msg = '把小书放下啦。拖着我，一起去海里转转。'; this.load(); }
  async load(): Promise<void> {
    const api = AppStore.ensureApi(); if (!api) { return; } const gen = AppStore.authGen;
    try { const c = await api.getCompanion(); if (gen !== AppStore.authGen) { return; } this.nickname = c.nickname || '小考'; this.quiet = c.quiet; this.hidden = c.hidden; this.motion = c.prefs && c.prefs.motion ? c.prefs.motion : 'standard'; this.tone = c.appearance && c.appearance.tone ? c.appearance.tone : 'calm'; const p = c.prefs && c.prefs.placement ? c.prefs.placement : (c.hidden ? 'hidden' : 'global'); this.placement = p; AppStorage.setOrCreate('companionPlacement', p); AppStorage.setOrCreate('companionHidden', c.hidden); this.error = ''; }
    catch(e) { if(gen === AppStore.authGen) { this.error = '设置暂未同步，可继续在海里玩。'; } }
  }
  private setDragging(value: boolean): void {
    this.dragging = value;
    AppStorage.setOrCreate('oceanDragActive', value);
  }
  private touchFish(event: TouchEvent): void {
    event.stopPropagation();
    if (event.type === TouchType.Down && event.touches.length > 0) {
      this.fingerX = event.touches[0].windowX; this.fingerY = event.touches[0].windowY;
      this.startX = this.px; this.startY = this.py; this.setDragging(true); this.dragged = false;
    } else if (event.type === TouchType.Move && this.dragging && event.touches.length > 0) {
      const dx = event.touches[0].windowX - this.fingerX; const dy = event.touches[0].windowY - this.fingerY;
      if (Math.abs(dx) + Math.abs(dy) > 5) { this.dragged = true; }
      this.px = this.clampX(this.startX + dx); this.py = this.clampY(this.startY + dy); this.facing = dx > 0 ? -1 : 1;
    } else if (event.type === TouchType.Up) {
      this.setDragging(false);
      if (!this.food && !this.knowledgeBubble) { this.tx = this.px; this.ty = this.py; } this.nextTurn = Date.now() + 4000;
      if (this.dragged) { this.lastDragEnd = Date.now(); this.react(); this.say('嘿，兜了一小圈！再让我自己游一会。'); this.log = '刚刚 · 带着小考游了一圈'; }
      else if (Date.now() - this.lastTap < 350) { this.lastTap = 0; this.roll(); }
      else { this.lastTap = Date.now(); this.pet(); }
    } else if (event.type === TouchType.Cancel) { this.setDragging(false); }
  }
  private say(text: string): void { if (!this.quiet) { this.msg = text; } }
  private clampX(x: number): number { return Math.max(8, Math.min(this.seaWidth - 120, x)); }
  private clampY(y: number): number { return Math.max(55, Math.min(this.seaHeight - 125, y)); }
  private target(x: number, y: number): void {
    this.tx = this.clampX(x); this.ty = this.clampY(y);
    if (this.motion !== 'standard') {
      this.px = this.tx; this.py = this.ty;
      if (this.food) { this.eat(); } else if (this.knowledgeBubble) { this.eatKnowledge(); }
    }
  }
  private tick(): void {
    if (this.restUntil > 0) {
      this.remaining = Math.max(0, Math.ceil((this.restUntil - Date.now()) / 1000));
      this.breath = Math.floor((Date.now() - this.restUntil + 180000) / 1000) % 10 < 4 ? '慢慢吸气' : '轻轻呼气';
      if (this.remaining === 0) { this.endRest(); } return;
    }
    if (this.dragging || this.hidden || this.motion !== 'standard' || (!this.swimming && !this.food && !this.knowledgeBubble)) { return; }
    const dx = this.tx - this.px; const dy = this.ty - this.py; const distance = Math.sqrt(dx * dx + dy * dy);
    if (distance > 2) { const step = Math.min(distance, this.food || this.knowledgeBubble ? 11 : 2.6); if (Math.abs(dx) > 2) { this.facing = dx > 0 ? -1 : 1; } this.px += dx / distance * step; this.py += dy / distance * step; }
    else if (this.food) { this.eat(); }
    else if (this.knowledgeBubble) { this.eatKnowledge(); }
    else if (Date.now() > this.nextTurn) { this.target(Math.random() * (this.seaWidth - 120), 65 + Math.random() * (this.seaHeight - 205)); this.nextTurn = Date.now() + 5000; }
  }
  private react(roll: boolean = false): void {
    if (this.reactionTimer >= 0) { clearTimeout(this.reactionTimer); }
    if (this.motion !== 'standard') { return; }
    this.angle = roll ? 360 : -14; this.mascotScale = 1.08;
    this.reactionTimer = setTimeout(() => { this.angle = 0; this.mascotScale = 1; }, 650);
  }
  private pet(): void { this.touches++; this.react(); this.say(this.touches % 2 ? '摸摸收到了，我也碰一下你的手。' : '今天不赶路，我陪着你。'); this.log = '刚刚 · 摸了摸小考'; }
  private roll(): void { this.react(true); this.say('看我翻个跟头！'); this.log = '刚刚 · 小考翻了个跟头'; }
  private eat(): void { this.food = false; this.snacks++; this.react(); this.say('咔嚓！在海里追到的饼干特别香。'); this.log = '刚刚 · 小考追到了饼干'; }
  private onKnowledgeFed(item: CompanionKnowledgeItem, created: boolean): void {
    if (!created) { return; }
    if (this.restUntil > 0) { this.endRest(); }
    this.food = false;
    this.knowledgeTitle = item.title;
    this.knowledgeBubble = true;
    this.knowledgeBubbleX = this.clampX(this.px > this.seaWidth / 2 ? this.px - 108 : this.px + 108);
    this.knowledgeBubbleY = this.clampY(this.py > 130 ? this.py - 52 : this.py + 52);

    this.say('知识气泡飞过来啦！');
    this.flashStage('知识气泡：' + item.title + '，小考去追！');
    this.target(this.knowledgeBubbleX - 52, this.knowledgeBubbleY - 40);
    setTimeout(() => { this.scroller.scrollTo({ xOffset: 0, yOffset: 0 }); }, 0);
  }
  private flashStage(text: string): void {
    this.stageNote = text;
    if (this.stageNoteTimer >= 0) { clearTimeout(this.stageNoteTimer); }
    this.stageNoteTimer = setTimeout(() => { this.stageNote = ''; this.stageNoteTimer = -1; }, 2800);
  }
  private stageFg(): string { return this.night ? '#FFFFFF' : '#16445A'; }
  private eatKnowledge(): void {
    this.knowledgeBubble = false;
    this.knowledgeBites++;
    this.react();
    this.say('吃到「' + this.knowledgeTitle + '」啦，开心！只记陪伴，不加掌握度。');
    this.flashStage('吃到「' + this.knowledgeTitle + '」知识气泡，真开心！');
    this.log = '刚刚 · 吃掉一个知识气泡';
  }
  private feed(): void {
    if (this.restUntil) { this.endRest(); } this.mode = 'food'; this.bubbles = [];
    this.foodX = this.clampX(this.px > this.seaWidth / 2 ? this.px - 95 : this.px + 95) + 56;
    this.foodY = this.clampY(this.py > 130 ? this.py - 55 : this.py + 55) + 48;
    this.food = true; this.say('我来追饼干啦！也可以点海水换个位置。'); this.target(this.foodX - 56, this.foodY - 48);
  }
  private play(): void {
    if (this.restUntil) { this.endRest(); } this.mode = 'bubbles'; this.food = false;
    const out: SeaBubble[] = []; for (let i = 0; i < 5; i++) { out.push({id:i,x:18 + i * (this.seaWidth - 84) / 4,y:95 + (i % 2) * 100}); }
    this.bubbles = out; this.say('点点泡泡，听海里安静下来。');
  }
  private pop(id: number): void { this.bubbles = this.bubbles.filter((b: SeaBubble) => b.id !== id); this.pops++; if (this.bubbles.length === 0) { this.react(); this.say('五个泡泡都散开啦，想玩就再来一轮。'); this.log = '刚刚 · 完成一轮泡泡游戏'; } }
  private async rest(): Promise<void> {
    this.food = false; this.bubbles = []; this.restUntil = Date.now() + 180000; this.remaining = 180; this.mode = 'rest'; this.say('跟着海水慢慢呼吸，不用急着完成什么。'); this.log = '刚刚 · 开始呼吸休息';
    const api = AppStore.ensureApi(); if (api) { const gen = AppStore.authGen; try { await api.companionEvent('rest', '{}'); if (gen === AppStore.authGen) { AppStore.bumpCompanion(); } } catch(e) { if (gen === AppStore.authGen) { this.error = '休息可继续，本次休息记录未同步。'; } } }
  }
  private endRest(): void { this.restUntil = 0; this.remaining = 0; this.mode = 'free'; this.say('准备好了就继续，也可以再待一会。'); this.log = '刚刚 · 结束呼吸休息'; }
  private clock(): string { return Math.floor(this.remaining / 60).toString() + ':' + (this.remaining % 60).toString().padStart(2, '0'); }
  private async preference(quiet: boolean, hidden: boolean): Promise<void> {
    const api = AppStore.ensureApi();
    const placement = hidden ? this.placement : (this.placement === 'hidden' ? 'global' : this.placement);
    if (!api) { this.quiet = quiet; this.hidden = hidden; this.error = '偏好仅本次生效，连接服务后可保存。'; return; }
    const gen = AppStore.authGen; try { await api.saveCompanion(this.nickname, this.tone, this.motion, quiet, hidden, placement); if (gen !== AppStore.authGen) { return; } this.quiet = quiet; this.hidden = hidden; this.placement = placement; AppStorage.setOrCreate('companionPlacement', placement); this.error = ''; AppStore.bumpCompanion(); }
    catch(e) { if (gen === AppStore.authGen) { this.error = '设置未保存，请连接服务后重试。'; } }
  }
  @Builder
  action(label: string, kind: string) {
    Button(label).fontSize(14).height(46).layoutWeight(1).borderRadius(10).backgroundColor('#E3EFEE').fontColor('#235C6B').onClick(() => {
      if (kind === 'pet') { this.pet(); } else if (kind === 'food') { this.feed(); } else if (kind === 'bubbles') { this.play(); } else { this.rest(); }
    }).enabled(!this.hidden || kind === 'rest')
  }
  build() {
    Scroll(this.scroller) {
      Column({space:16}) {
        Row({space:12}) {
          Column({space:5}) { Text('小考的海').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#26344B'); Text('陪 ' + this.nickname + ' 游一会，按自己的节奏来。').fontSize(13).fontColor('#626F84'); }.layoutWeight(1).alignItems(HorizontalAlign.Start)
          Button('外观与纪念').height(44).fontSize(12).fontColor('#365FC1').backgroundColor(Color.White).onClick(() => { this.stack.pushPathByName('companion', makeEmpty('companion')); });
        }.width('100%')
        Stack({alignContent:Alignment.TopStart}) {
          AbstractWaveSea({ active: this.active && !this.hidden, night: this.night, motion: this.motion })
          Row() {
            Text(this.night ? '月光海湾' : '晴日浅海').fontSize(12).fontColor(this.stageFg()).layoutWeight(1);
            Button(this.night ? '切换白天' : '切换夜晚').height(44).fontSize(12).backgroundColor('#F0FAFF').fontColor('#235C6B').onClick(() => { this.night = !this.night; });
          }.position({x:12,y:10}).width('92%')
          if (this.restUntil > 0) {
            Column({space:4}) { Text(this.breath).fontSize(23).fontWeight(FontWeight.Medium).fontColor(this.stageFg()); Text(this.clock()).fontSize(14).fontColor(this.stageFg()); }.position({x:0,y:70}).width('100%')
          }
          if (!this.hidden && this.placement !== 'hidden') {
            if (this.food) { Row().id('ocean-native-food').width(18).height(18).borderRadius(9).backgroundColor('#F1C889').borderColor('#B98145').borderWidth(2).position({x:this.foodX,y:this.foodY}) }
            if (this.knowledgeBubble) {
              Column({ space: 2 }) {
                Text('知识气泡').fontSize(11).fontColor('#9A6200').width('100%');
                Text(this.knowledgeTitle).fontSize(12).lineHeight(17).fontColor('#26344B').maxLines(2).width('100%');
              }.width(122).padding(8).backgroundColor('#FFF6DF').borderRadius(10)
                .position({ x: this.knowledgeBubbleX, y: this.knowledgeBubbleY }).hitTestBehavior(HitTestMode.None)
            }
            Stack() {
              Image($rawfile('sea-whale.svg')).width(112).height(100).objectFit(ImageFit.Contain).scale({x:this.facing,y:1}).hitTestBehavior(HitTestMode.None)
            }.id('ocean-native-fish').width(112).height(100).scale({x:this.mascotScale,y:this.mascotScale}).rotate({angle:this.angle}).animation({duration:this.motion === 'standard' ? 400 : 0,curve:Curve.EaseOut}).position({x:this.px,y:this.py}).accessibilityText('小考，可拖动、点击摸摸、双击翻身').onTouch((event:TouchEvent) => { this.touchFish(event); })
            ForEach(this.bubbles, (b: SeaBubble) => { Button('').id('ocean-bubble-' + b.id).width(48).height(48).borderRadius(24).backgroundColor('#409EDFF5').borderWidth(2).borderColor('#ECFAFF').position({x:b.x,y:b.y}).accessibilityText('戳破泡泡 ' + (b.id + 1)).onClick(() => { this.pop(b.id); }); }, (b: SeaBubble) => b.id.toString())
          } else if (this.hidden || this.placement === 'hidden') {
            Button('唤回小考').height(44).fontSize(14).position({x:80,y:150}).onClick(() => { this.preference(this.quiet, false); });
          }
          if (this.stageNote) {
            Text(this.stageNote).fontSize(13).fontColor('#26344B').maxLines(2).textAlign(TextAlign.Center)
              .padding({ left: 10, right: 10, top: 7, bottom: 7 }).backgroundColor('#FFF4C7').borderRadius(8)
              .width('92%').position({ x: 12, y: 246 }).hitTestBehavior(HitTestMode.None)
          }
          Text(this.restUntil > 0 ? '陪你呼吸 · 随时可以结束休息' : this.dragging ? '跟着你的手游动' : this.mode === 'food' ? (this.food ? '点海水放饼干 · 小考会游过去' : '本次追到 ' + this.snacks + ' 块饼干') : this.mode === 'bubbles' ? '本次戳破 ' + this.pops + ' 个泡泡' : '拖动带它游 · 点击摸摸 · 双击翻身').fontSize(12).fontColor('#FFFFFF').padding(9).backgroundColor('#D9173D58').borderRadius(8).position({x:12,y:310})
        }.width('100%').height(350).backgroundColor('#082D49').borderRadius(14).clip(true).id('ocean-native-stage').onAreaChange((_old:Area, area:Area) => { this.seaWidth = Number(area.width); this.px = this.clampX(this.px); this.tx = this.clampX(this.tx); }).onClick((event:ClickEvent) => {
          if (this.mode === 'food' && !this.hidden && this.placement !== 'hidden') { this.foodX = this.clampX(event.x - 56) + 56; this.foodY = this.clampY(event.y - 48) + 48; this.food = true; this.target(this.foodX - 56,this.foodY - 48); }
        })
        KnowledgeFeedPanel({ stack: this.stack, onFed: (item: CompanionKnowledgeItem, created: boolean) => { this.onKnowledgeFed(item, created); } })
        Row({space:12}) { Text(this.nickname).fontSize(15).fontWeight(FontWeight.Medium).fontColor('#246875'); Text(this.quiet ? '安静陪着你，想互动随时叫我。' : this.msg).fontSize(14).fontColor('#394F66').layoutWeight(1); }.width('100%').alignItems(VerticalAlign.Top)
        if (this.placement !== 'hidden') {
          Row({space:8}) { this.action('摸摸','pet'); this.action('追饼干','food'); }.width('100%')
          Row({space:8}) { this.action('玩泡泡','bubbles'); this.action('呼吸休息','rest'); }.width('100%')
        }
        if (this.restUntil > 0) { Button('结束休息').height(44).fontSize(14).onClick(() => { this.endRest(); }); }
        if (this.error) { Text(this.error).fontSize(13).fontColor('#9A542B').width('100%'); Button('重试同步').height(44).fontSize(13).onClick(() => { this.load(); }); }
        Row() { Text('自由游动').fontSize(15).layoutWeight(1); Toggle({type: ToggleType.Switch, isOn:this.swimming}).onChange((v:boolean) => { this.swimming = v; }); }.width('100%')
        if (this.motion !== 'standard') { Text('已遵循减少/关闭动态偏好，拖动与游戏仍可使用。').fontSize(12).fontColor('#626F84').width('100%'); }
        Row() { Text('安静陪伴').fontSize(15).layoutWeight(1); Toggle({type: ToggleType.Switch, isOn:this.quiet}).onChange((v:boolean) => { this.preference(v,this.hidden); }); }.width('100%')
        Column({space:10}) { Text('这一会儿').fontSize(18).fontWeight(FontWeight.Medium).width('100%'); Text('摸摸 ' + this.touches + ' 次 · 追到 ' + this.snacks + ' 块饼干 · 知识气泡 ' + this.knowledgeBites + ' 个').fontSize(14).fontColor('#526B7B').width('100%'); Text(this.log).fontSize(14).fontColor('#526B7B').width('100%'); Text('仅本次互动，不计入成绩或掌握度。').fontSize(12).fontColor('#626F84').width('100%'); }.padding({top:12,bottom:12}).width('100%')
        Button('一起专注').height(48).fontSize(15).width('100%').onClick(() => { this.stack.pushPathByName('focus',makeEmpty('companion')); });
        Button(this.hidden ? '唤回小考' : '让小考歇一会').height(44).fontSize(13).fontColor('#365FC1').backgroundColor(Color.Transparent).onClick(() => { this.preference(this.quiet,!this.hidden); });
      }.width('100%').padding({left:16,right:16,top:20,bottom:30}).alignItems(HorizontalAlign.Start)
    }.width('100%').height('100%').scrollable(ScrollDirection.Vertical).enableScrollInteraction(!this.dragging).backgroundColor('#F6F7FB').scrollBar(BarState.Off).align(Alignment.Top)
  }
}
