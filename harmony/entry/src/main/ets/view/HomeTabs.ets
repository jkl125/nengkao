import { TodayPage } from './TodayPage';
import { LibraryPage } from './LibraryPage';
import { ReviewPage } from './ReviewPage';
import { AccountPage } from './AccountPage';
import { OceanCompanion } from './OceanCompanion';
import { makeEmpty } from '../common/AppStore';

@Component
export struct HomeTabs {
  stack: NavPathStack = new NavPathStack();
  @State currentIndex: number = 0;
  @StorageLink('oceanDragActive') oceanDragActive: boolean = false;


  @Builder
  tabItem(label: string, index: number) {
    Column({ space: 5 }) {
      Image($rawfile('navigation/tab-' + index.toString() + (this.currentIndex === index ? '-active.svg' : '.svg'))).width(24).height(24).objectFit(ImageFit.Contain);
      Text(label).fontSize(12).fontColor(this.currentIndex === index ? '#365FC1' : '#68768B').fontWeight(this.currentIndex === index ? FontWeight.Medium : FontWeight.Normal);
    }.width('100%').height(58).justifyContent(FlexAlign.Center).backgroundColor(Color.White)
      .onClick(() => { this.currentIndex = index; AppStorage.setOrCreate('oceanPageActive', index === 3); })
  }

  build() {
    Tabs({ barPosition: BarPosition.End, index: this.currentIndex }) {
      TabContent() { TodayPage({ stack: this.stack }) }.tabBar(this.tabItem('今日', 0))
      TabContent() { LibraryPage({ stack: this.stack }) }.tabBar(this.tabItem('资料', 1))
      TabContent() { ReviewPage({ stack: this.stack }) }.tabBar(this.tabItem('复习', 2))
      TabContent() { OceanCompanion({stack:this.stack,active:this.currentIndex === 3}) }.tabBar(this.tabItem('小考', 3))
      TabContent() { AccountPage({ stack: this.stack }) }.tabBar(this.tabItem('我的', 4))
    }
    .scrollable(!this.oceanDragActive)
    .onChange((index: number) => { this.currentIndex = index; AppStorage.setOrCreate('oceanPageActive', index === 3); })
    .barHeight(62).width('100%').height('100%').backgroundColor('#F6F7FB')
  }
}
