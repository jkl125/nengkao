import { AppStore, MapParam, StudyParam, MockParam, ExamEditParam } from '../common/AppStore';
import { HomeTabs } from '../view/HomeTabs';
import { MapPage } from '../view/MapPage';
import { StudyPointPage } from '../view/StudyPointPage';
import { RecordsPage } from '../view/RecordsPage';
import { CompanionPage } from '../view/CompanionPage';
import { MockPage } from '../view/MockPage';
import { CreateExamPage } from '../view/CreateExamPage';
import { FocusPage } from '../view/FocusPage';
import { GlobalCompanionLayer } from '../view/GlobalCompanionLayer';

// 根页面：Navigation + NavPathStack 页面栈。底部四个 Tab（今日/资料·课程/复习·模拟/我的）为根内容。
// 各目的页组件自身以 NavDestination 为根（官方允许的“组件内根”写法），并在 onShown/onHidden 绑定生命周期。
@Entry
@Component
struct Index {
  pageStack: NavPathStack = new NavPathStack();

  aboutToAppear(): void {
    AppStorage.setOrCreate('authGen', AppStore.authGen);
    AppStorage.setOrCreate('companionVersion', AppStore.companionGen);
    AppStorage.setOrCreate('simQuiet', false);

    AppStorage.setOrCreate('oceanPageActive', false);
  }

  @Builder
  PageMap(name: string, param: object) {
    if (name === 'map') {
      MapPage({ stack: this.pageStack, param: param as MapParam })
    } else if (name === 'study') {
      StudyPointPage({ stack: this.pageStack, param: param as StudyParam })
    } else if (name === 'records') {
      RecordsPage({ stack: this.pageStack })
    } else if (name === 'companion') {
      CompanionPage({ stack: this.pageStack })
    } else if (name === 'mock') {
      MockPage({ stack: this.pageStack, param: param as MockParam })
    } else if (name === 'createExam') {
      CreateExamPage({ stack: this.pageStack, param: param as ExamEditParam })
    } else if (name === 'focus') {
      FocusPage({ stack: this.pageStack })
    } else {
      this.NotReady()
    }
  }

  @Builder
  NotReady() {
    NavDestination() {
      Column({ space: 12 }) {
        Text('页面不可用').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#173F31');
        Text('这个入口不存在或尚未注册，请返回。').fontSize(13).fontColor('#748B7A');
        Button('返回').height(40).onClick(() => { this.pageStack.pop(); });
      }
      .width('100%')
      .height('100%')
      .justifyContent(FlexAlign.Center)
      .backgroundColor('#F3F6F4')
    }
    .hideTitleBar(true)
  }

  build() {
    Stack({ alignContent: Alignment.TopStart }) {
      Navigation(this.pageStack) {
        HomeTabs({ stack: this.pageStack })
      }
      .hideTitleBar(true)
      .mode(NavigationMode.Stack)
      .navDestination(this.PageMap)
      .width('100%')
      .height('100%')
      .backgroundColor('#F3F6F4')
      GlobalCompanionLayer({ stack: this.pageStack })
    }.width('100%').height('100%')
  }
}