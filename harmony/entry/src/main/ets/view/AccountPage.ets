import { UiTheme } from './UiTheme';
import { AppStore, ConnectResult, makeEmpty } from '../common/AppStore';
import { Auth } from '../common/StudyApi';
import { common } from '@kit.AbilityKit';

@Component
export struct AccountPage {
  stack: NavPathStack = new NavPathStack();
  @State server: string = '';
  @State username: string = '';
  @State password: string = '';
  @State identity: string = '访客';
  @State connected: boolean = false;
  @State migrateGuest: boolean = false;
  @State msg: string = '';
  @State busy: boolean = false;
  @State connectMsg: string = '';
  @State connectFailed: boolean = false;
  @State showConn: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;
  @StorageLink('sessionRestore') restoreState: string = 'idle';
  @StorageLink('sessionRestoreMsg') restoreMsg: string = '';

  onAuthChange(): void {
    this.syncState();
  }

  aboutToAppear(): void {
    this.init();
  }

  private context(): common.UIAbilityContext {
    return this.getUIContext().getHostContext() as common.UIAbilityContext;
  }

  private syncState(): void {
    this.identity = AppStore.identity;
    this.connected = AppStore.api !== undefined;
    this.restoreState = AppStore.restoreState;
    this.restoreMsg = AppStore.restoreMessage;
  }

  private async init(): Promise<void> {
    this.server = await AppStore.loadServer(this.context());
    this.syncState();
    // 启动恢复与页面懒加载共用同一去重任务；不会并行重复向服务端核验。
    if (this.server.length > 0 && AppStore.restoreState === 'idle' && !AppStore.loggedIn) {
      AppStore.restoreSession(this.context());
    }
  }

  private async connect(): Promise<void> {
    if (!/^https?:\/\//.test(this.server)) {
      this.connectFailed = true;
      this.connectMsg = '请填写以 http:// 或 https:// 开头的能考地址；本地调试用 http://局域网IP:18080。';
      this.msg = '';
      return;
    }
    this.busy = true;
    this.connectFailed = false;
    this.connectMsg = '正在连接…';
    this.msg = '';
    try {
      const r: ConnectResult = await AppStore.connect(this.context(), this.server);
      this.syncState();
      if (r.mode === 'restored') {
        this.connectMsg = '已恢复登录。';
      } else if (r.mode === 'guest') {
        this.connectMsg = r.message.length > 0 ? ('已连接；' + r.message) : '已连接。学习记录由能考服务保存。';
      } else if (r.mode === 'offline') {
        this.connectFailed = true;
        this.connectMsg = r.message;
      } else {
        this.connectMsg = '';
      }
    } catch (e) {
      this.connectFailed = true;
      this.connectMsg = (e as Error).message + '（未保留该地址的登录态；请检查地址与网络后重试）';
      this.syncState();
    } finally {
      this.busy = false;
    }
  }

  private async retryRestore(): Promise<void> {
    if (this.busy) {
      return;
    }
    if (AppStore.server.length === 0) {
      this.msg = '请先填写服务地址并连接。';
      return;
    }
    this.busy = true;
    this.msg = '';
    try {
      await AppStore.restoreSession(this.context());
    } finally {
      this.busy = false;
      this.syncState();
    }
  }

  private async doAuth(register: boolean): Promise<void> {
    const api = AppStore.ensureApi();
    if (!api) {
      this.msg = '请先连接服务';
      return;
    }
    if (!this.username.trim() || !this.password) {
      this.msg = '请填写用户名和密码';
      return;
    }
    // 捕获请求所属会话：换服/退出后旧登录响应不得给新实例标旧身份。
    const epoch = AppStore.sessionEpoch;
    this.busy = true;
    try {
      const a: Auth = register
        ? await api.register(this.username, this.password, this.migrateGuest)
        : await api.login(this.username, this.password, this.migrateGuest);
      if (!AppStore.sessionStill(api, epoch)) {
        this.msg = '连接或账号状态已变化，本次登录结果已忽略，请重新连接后再登录。';
        return;
      }
      if (!a.authenticated) {
        this.msg = '登录未得到服务端确认，请重试。';
        return;
      }
      // 登录成功/账号切换：markLoggedIn 推进代次并安全保存服务端换发的 Cookie（失败不回退明文）
      await AppStore.markLoggedIn(a.username ? a.username : '访客');
      this.password = '';
      this.syncState();
      const base = register ? '注册成功，已登录。' : '登录成功。';
      this.msg = AppStore.restoreState === 'unavailable'
        ? base + '系统安全存储不可用：本次登录仅本次会话有效，重启后需重新登录。'
        : base + '登录会话已安全保存，可用于下次恢复。';
    } catch (e) {
      this.msg = (e as Error).message;
    } finally {
      this.busy = false;
    }
  }

  private async logout(): Promise<void> {
    this.busy = true;
    try {
      await AppStore.logout();
      this.syncState();
      this.msg = AppStore.restoreMessage.length > 0 ? AppStore.restoreMessage : '已退出登录，当前为访客。';
    } catch (e) {
      // 撤销失败：本机凭据已失效，但明确告知服务端会话可能仍有效
      this.syncState();
      this.msg = (e as Error).message;
    } finally {
      this.busy = false;
    }
  }

  @Builder
  entry(label: string, dest: string) {
    Row() {
      Text(label).fontSize(16).fontColor('#26344B').layoutWeight(1);
      Text('›').fontSize(20).fontColor(UiTheme.muted);
    }.width('100%').padding({top:16,bottom:16}).constraintSize({minHeight:52})
      .onClick(() => { this.stack.pushPathByName(dest, makeEmpty('account')); })
  }

  build() {
    Scroll() {
      Column({ space: 24 }) {
        Column({space:8}) {
          Text('我的学习空间').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#26344B').width('100%');
          Text('当前身份：' + this.identity).fontSize(15).fontColor(UiTheme.muted).width('100%');
        }.width('100%').padding(16).backgroundColor(UiTheme.header('account')).borderRadius(12).alignItems(HorizontalAlign.Start)

        if (this.restoreState === 'restoring') {
          Text('正在核验已保存的登录状态…').fontSize(14).fontColor(UiTheme.muted).lineHeight(22).width('100%');
        }
        if (this.restoreState === 'offline' && this.restoreMsg.length > 0) {
          Column({space:8}) {
            Text(this.restoreMsg).fontSize(14).fontColor('#AF5B4A').lineHeight(22).width('100%');
            if (this.server.length > 0) {
              Button(this.busy ? '重试中…' : '重试恢复登录', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).borderRadius(8).fontSize(15).fontColor('#365FC1').backgroundColor(Color.Transparent).enabled(!this.busy).onClick(() => { this.retryRestore(); });
            }
          }.width('100%').alignItems(HorizontalAlign.Start)
        }
        if ((this.restoreState === 'expired' || this.restoreState === 'unavailable' || this.restoreState === 'anonymous') && this.restoreMsg.length > 0) {
          Text(this.restoreMsg).fontSize(14).fontColor('#7A6A33').lineHeight(22).width('100%');
        }

        if (this.connected && this.identity !== '访客') {
          Column({space:0}) {
            Text('学习与考试').fontSize(18).fontWeight(FontWeight.Medium).fontColor('#26344B').width('100%').margin({bottom:8});
            this.entry('学习记录 / 专注统计', 'records')
            this.entry('小考设置与纪念', 'companion')
            Button('创建个人考试', { type: ButtonType.Normal }).height(48).width('100%').borderRadius(8).fontSize(15).fontColor('#365FC1').backgroundColor(Color.Transparent).onClick(() => { this.stack.pushPathByName('createExam', makeEmpty('account')); });
          }.padding(20).width('100%').backgroundColor(Color.White).borderRadius(12).alignItems(HorizontalAlign.Start)

          Column({space:8}) {
            Text('账号与连接').fontSize(18).fontWeight(FontWeight.Medium).fontColor('#26344B').width('100%');
            Text('学习记录与考试设置属于当前账号。').fontSize(14).fontColor(UiTheme.muted).lineHeight(22).width('100%');
            Row({space:8}) {
              Button(this.showConn ? '收起连接设置' : '连接与账号设置', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).layoutWeight(1).borderRadius(8).fontSize(14).backgroundColor(Color.Transparent).fontColor('#365FC1').onClick(() => { this.showConn = !this.showConn; });
              Button('退出登录', { type: ButtonType.Normal }).height(44).borderRadius(8).fontSize(14).backgroundColor(Color.Transparent).fontColor('#A33C42').enabled(!this.busy).onClick(() => { this.logout(); });
            }.width('100%')
            if (this.showConn) {
              Text('能考服务地址').fontSize(14).fontColor('#26344B').width('100%').margin({top:12});
              TextInput({ placeholder: '例如 http://192.168.1.10:18080', text: this.server }).height(48).fontSize(15).onChange((v: string) => { this.server = v; }).width('100%');
              Button(this.busy ? '连接中…' : '连接服务', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).borderRadius(8).fontSize(15).backgroundColor(Color.Transparent).fontColor('#365FC1').enabled(!this.busy).onClick(() => { this.connect(); });
              if (this.connectMsg) {
                Text(this.connectMsg).fontSize(14).lineHeight(22).width('100%').fontColor(this.connectFailed ? '#AF5B4A' : '#3E5A4B');
              }
            }
          }.width('100%').alignItems(HorizontalAlign.Start)
          Text('登录会话加密保存在系统安全存储中，重启后可恢复；退出登录会清除。').fontSize(13).fontColor(UiTheme.muted).lineHeight(21).width('100%');
        } else {
          Column({space:10}) {
            Text('连接能考').fontSize(18).fontWeight(FontWeight.Medium).fontColor('#26344B').width('100%');
            Text('能考服务地址').fontSize(14).fontColor(UiTheme.muted).width('100%');
            TextInput({ placeholder: '例如 http://192.168.1.10:18080', text: this.server }).height(48).fontSize(15).onChange((v: string) => { this.server = v; }).width('100%');
            Button(this.busy ? '连接中…' : '连接服务', { type: ButtonType.Normal, buttonStyle: ButtonStyleMode.TEXTUAL }).height(44).borderRadius(8).fontSize(15).backgroundColor(Color.Transparent).fontColor('#365FC1').enabled(!this.busy).onClick(() => { this.connect(); });
            if (this.connectMsg) {
              Text(this.connectMsg).fontSize(14).lineHeight(22).width('100%').fontColor(this.connectFailed ? '#AF5B4A' : '#3E5A4B');
            }
          }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start)
          Column({space:10}) {
            Text('登录后，接着学习').fontSize(18).fontWeight(FontWeight.Medium).fontColor('#26344B').width('100%');
            Text('用户名').fontSize(14).fontColor(UiTheme.muted).width('100%');
            TextInput({ placeholder: '用户名', text: this.username }).height(48).fontSize(15).onChange((v: string) => { this.username = v; }).width('100%');
            Text('密码').fontSize(14).fontColor(UiTheme.muted).width('100%').margin({top:6});
            TextInput({ placeholder: '密码', text: this.password }).height(48).fontSize(15).type(InputType.Password).onChange((v: string) => { this.password = v; }).width('100%');
            Row({space:8}) {
              Toggle({ type: ToggleType.Checkbox, isOn: this.migrateGuest }).onChange((v: boolean) => { this.migrateGuest = v; });
              Text('将本次访客资料迁移到空账号').fontSize(13).fontColor(UiTheme.muted).layoutWeight(1);
            }.width('100%').constraintSize({minHeight:44})
            Row({space:12}) {
              Button('登录并同步', { type: ButtonType.Normal }).height(46).padding({left:20,right:20}).borderRadius(10).fontSize(15).backgroundColor('#365FC1').fontColor(Color.White).enabled(!this.busy).onClick(() => { this.doAuth(false); })
              Button('注册新账号', { type: ButtonType.Normal }).height(46).borderRadius(8).fontSize(15).fontColor('#365FC1').backgroundColor(Color.Transparent).enabled(!this.busy).onClick(() => { this.doAuth(true); })
            }.width('100%').margin({top:8})
          }.width('100%').padding(16).backgroundColor(UiTheme.surface).borderRadius(12).alignItems(HorizontalAlign.Start)
          Text('密码不会保存在手机上；登录会话加密保存在系统安全存储中，重启后可自动恢复；退出登录会清除。只记住上次使用的服务地址。').fontSize(13).fontColor(UiTheme.muted).lineHeight(21).width('100%');
        }
        if (this.msg) {
          Text(this.msg).fontSize(14).fontColor('#3E5A4B').lineHeight(22).width('100%');
        }
      }.width('100%').padding({left:20,right:20,top:24,bottom:32}).alignItems(HorizontalAlign.Start)
    }.width('100%').height('100%').backgroundColor(UiTheme.page('account')).scrollBar(BarState.Off).align(Alignment.Top)
  }
}
