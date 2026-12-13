import SwiftUI

/// 附近：iPhone 上是列表推到详情；宽屏（iPad）上左边列表、右边详情。
struct NearbyScreen: View {
    @Environment(AppModel.self) private var model
    @Environment(\.horizontalSizeClass) private var width

    var body: some View {
        if width == .regular {
            NavigationSplitView(columnVisibility: .constant(.all)) {
                NearbyListView(split: true)
                    .navigationSplitViewColumnWidth(min: 320, ideal: 380, max: 420)
                    .toolbar(removing: .sidebarToggle)
            } detail: {
                if let s = model.selectedStory {
                    StoryDetailView(story: s).id(s.id)
                } else {
                    ContentUnavailableView("选一条故事", systemImage: "book")
                }
            }
            .navigationSplitViewStyle(.balanced)
            .onChange(of: model.results.map(\.id), initial: true) { model.keepSelection() }
        } else {
            NavigationStack { NearbyListView() }
        }
    }
}

struct RootView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        TabView(selection: $model.tab) {
            NearbyScreen()
                .tabItem { Label("附近", systemImage: "list.bullet") }
                .tag(AppTab.nearby)
            NavigationStack { MapScreen() }
                .tabItem { Label("地图", systemImage: "map") }
                .tag(AppTab.map)
            NavigationStack { PacksView() }
                .tabItem { Label("城市包", systemImage: "arrow.down.circle") }
                .tag(AppTab.packs)
        }
        #if DEBUG
        // Screenshot hooks: -tab map|packs
        .task {
            let a = ProcessInfo.processInfo.arguments
            if let i = a.firstIndex(of: "-tab"), i + 1 < a.count {
                model.tab = a[i + 1] == "map" ? .map : a[i + 1] == "packs" ? .packs : .nearby
            }
        }
        #endif
    }
}
