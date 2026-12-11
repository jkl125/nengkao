import {UIAbility} from '@kit.AbilityKit';
import {window} from '@kit.ArkUI';
import {AppStore} from '../common/AppStore';

// 启动时先渲染页面，再在后台加载服务地址并尝试用系统安全存储恢复登录；
// 恢复结果通过 authGen / sessionRestore 广播，不阻塞首屏，也不仅凭本地记录假装已登录。
export default class EntryAbility extends UIAbility {
  onForeground(): void { AppStorage.setOrCreate('appForeground', true); }
  onBackground(): void { AppStorage.setOrCreate('appForeground', false); }
  onWindowStageCreate(stage: window.WindowStage): void {
    stage.loadContent('pages/Index');
    AppStore.loadServer(this.context).then((): void => {
      AppStore.restoreSession(this.context).catch((): void => {});
    });
  }
}
