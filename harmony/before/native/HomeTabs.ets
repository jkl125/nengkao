import { TodayPage } from './TodayPage';
import { LibraryPage } from './LibraryPage';
import { ReviewPage } from './ReviewPage';
import { AccountPage } from './AccountPage';
import { CompanionView } from './CompanionView';

@Component
export struct HomeTabs {
  stack: NavPathStack = new NavPathStack();
  @State currentIndex: number = 0;

  build() {
    Stack({ alignContent: Alignment.BottomEnd }) {
      Tabs({ barPosition: BarPosition.End, index: this.currentIndex }) {
        TabContent() {
          TodayPage({ stack: this.stack })
        }.tabBar('今日')

        TabContent() {
          LibraryPage({ stack: this.stack })
        }.tabBar('资料/课程')

        TabContent() {
          ReviewPage({ stack: this.stack })
        }.tabBar('复习/模拟')

        TabContent() {
          AccountPage({ stack: this.stack })
        }.tabBar('我的')
      }
      .onChange((index: number) => { this.currentIndex = index; })
      .barHeight(62)
      .width('100%')
      .height('100%')
      .backgroundColor('#F3F6F4')

      // 原创小考浮层：触摸/投喂/休息/安静/收起/唤回，动效受偏好控制；模拟中安静。
      CompanionView()
    }
    .width('100%')
    .height('100%')
    .backgroundColor('#F3F6F4')
  }
}