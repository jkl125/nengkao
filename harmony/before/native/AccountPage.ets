import { AppStore, makeEmpty } from '../common/AppStore';
import { StudyApi, Auth } from '../common/StudyApi';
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
  @State msg: string = '先在下方填写能考服务地址并连接。';
  @State busy: boolean = false;
  @State connectMsg: string = '';
  @State connectFailed: boolean = false;
  @State showConn: boolean = false;
  @StorageLink('authGen') @Watch('onAuthChange') authGen: number = 0;

  onAuthChange(): void {
    this.identity = AppStore.identity;
    this.connected = AppStore.api !== undefined;
  }

  aboutToAppear(): void {
    this.init();
  }

  private context(): common.UIAbilityContext {
    return this.getUIContext().getHostContext() as common.UIAbilityContext;
  }

  private async init(): Promise<void> {
    this.server = await AppStore.loadServer(this.context());
    this.identity = AppStore.identity;
    this.connected = AppStore.api !== undefined;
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
    const api = AppStore.beginServer(this.server);
    try {
      await api.guest();
      // auth/status 对无 Cookie 也返回 200，不能作为连接成功依据；用需要访客会话的受保护接口验证。
      await api.exams();
      await AppStore.saveServer(this.context(), this.server);
      AppStore.finishConnect();
      this.connected = true;
      this.identity = '访客';
      this.connectFailed = false;
      this.connectMsg = '已连接。学习记录由能考服务保存。';
      this.msg = '';
    } catch (e) {
      // 连接失败：清本机实例/身份与缓存，明确报错
      AppStore.failConnect();
      this.connected = false;
      this.identity = '访客';
      this.connectFailed = true;
      this.connectMsg = (e as Error).message + '（未保留该地址的登录态；请检查地址与网络后重试）';
    } finally {
      this.busy = false;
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
    this.busy = true;
    try {
      const a: Auth = register
        ? await api.register(this.username, this.password, this.migrateGuest)
        : await api.login(this.username, this.password, this.migrateGuest);
      // 登录成功/账号切换：markLoggedIn 推进代次，所有页面清缓存并按新身份重载
      AppStore.markLoggedIn(a.username ? a.username : '访客');
      this.password = '';
      this.identity = AppStore.identity;
      this.connected = true;
      this.msg = register ? '注册成功，已登录。' : '登录成功。';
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
      this.identity = '访客';
      this.connected = AppStore.api !== undefined;
      this.msg = '已退出登录，当前为访客。';
    } catch (e) {
      // 撤销失败：本机凭据已清除，但明确告知服务端会话可能仍有效
      this.identity = '访客';
      this.connected = AppStore.api !== undefined;
      this.msg = (e as Error).message;
    } finally {
      this.busy = false;
    }
  }

  @Builder
  entry(label: string, dest: string) {
    Row() {
      Text(label).fontSize(15).layoutWeight(1);
      Text('›').fontSize(20).fontColor('#99A');
    }
    .width('100%')
    .padding(14)
    .backgroundColor(Color.White)
    .borderRadius(12)
    .onClick(() => { this.stack.pushPathByName(dest, makeEmpty('account')); })
  }

  build() {
    Scroll() {
      Column({ space: 14 }) {
        Text('我的学习空间').fontSize(26).fontWeight(FontWeight.Bold).fontColor('#173F31').width('100%');
        Text('当前身份：' + this.identity).fontSize(14).fontColor('#3E5A4B').width('100%');

        if (this.connected && this.identity !== '访客') {
          Column({ space: 6 }) {
            Text('个人中心').fontSize(17).fontWeight(FontWeight.Bold).width('100%');
            Text('学习记录、专注统计与考试设置只属于这个账号；换设备登录同一账号即可恢复。').fontSize(12).fontColor('#748B7A').lineHeight(18).width('100%');
          }.padding(14).width('100%').backgroundColor(Color.White).borderRadius(12).alignItems(HorizontalAlign.Start)
          this.entry('学习记录 / 专注统计', 'records')
          this.entry('小考设置与纪念', 'companion')
          Button('创建个人考试').height(44).width('100%').onClick(() => { this.stack.pushPathByName('createExam', makeEmpty('account')); });
          Row({ space: 10 }) {
            Button(this.showConn ? '收起连接设置' : '连接与账号设置').height(44).layoutWeight(1).backgroundColor('#EEF4FF').fontColor('#2F416B').onClick(() => { this.showConn = !this.showConn; });
            Button('退出登录').height(44).layoutWeight(1).enabled(!this.busy).onClick(() => { this.logout(); });
          }.width('100%')
          if (this.showConn) {
            TextInput({ placeholder: '能考服务地址，例如 http://192.168.1.10:18080', text: this.server }).onChange((v: string) => { this.server = v; }).width('100%');
            Button(this.busy ? '连接中…' : '连接服务').height(44).enabled(!this.busy).onClick(() => { this.connect(); }).width('100%');
            if (this.connectMsg) {
              Text(this.connectMsg).fontSize(12).lineHeight(20).width('100%').fontColor(this.connectFailed ? '#AF5B4A' : '#3E5A4B');
            }
          }
        } else {
          TextInput({ placeholder: '能考服务地址，例如 http://192.168.1.10:18080', text: this.server }).onChange((v: string) => { this.server = v; }).width('100%');
          Button(this.busy ? '连接中…' : '连接服务').height(44).enabled(!this.busy).onClick(() => { this.connect(); }).width('100%');
          if (this.connectMsg) {
            Text(this.connectMsg).fontSize(12).lineHeight(20).width('100%').fontColor(this.connectFailed ? '#AF5B4A' : '#3E5A4B');
          }
          TextInput({ placeholder: '用户名', text: this.username }).onChange((v: string) => { this.username = v; }).width('100%');
          TextInput({ placeholder: '密码', text: this.password }).type(InputType.Password).onChange((v: string) => { this.password = v; }).width('100%');
          Row({ space: 8 }) {
            Toggle({ type: ToggleType.Checkbox, isOn: this.migrateGuest }).onChange((v: boolean) => { this.migrateGuest = v; });
            Text('将本次访客资料迁移到空账号').fontSize(12).fontColor('#556');
          }.width('100%')
          Row({ space: 10 }) {
            Button('登录并同步').height(44).layoutWeight(1).enabled(!this.busy).onClick(() => { this.doAuth(false); })
            Button('注册新账号').height(44).layoutWeight(1).enabled(!this.busy).onClick(() => { this.doAuth(true); })
          }.width('100%')
          Text('密码不会保存在手机上；关闭或重启应用后需要重新登录。只记住上次使用的服务地址。').fontSize(12).fontColor('#7A8E7C').lineHeight(18).width('100%');
        }
        if (this.msg) {
          Text(this.msg).fontSize(12).fontColor('#607C65').lineHeight(20).width('100%');
        }
      }.width('100%').padding({ left: 18, right: 18, top: 18, bottom: 28 })
    }.width('100%').height('100%').backgroundColor('#F3F6F4').scrollBar(BarState.Off).align(Alignment.Top)
  }
}