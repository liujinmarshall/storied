import SwiftUI

struct NearbyListView: View {
    @Environment(AppModel.self) private var model
    /// Beside the detail column (iPad): tapping a row selects it instead of pushing.
    var split = false
    @State private var showFilters = false
    #if DEBUG
    @State private var debugStory: Story?
    #endif

    var body: some View {
        @Bindable var model = model
        List(selection: split ? $model.selectedStory : .constant(nil)) {
            header
            if model.packs.installed.isEmpty {
                ContentUnavailableView {
                    Label("还没有城市包", systemImage: "arrow.down.circle")
                } description: {
                    Text("先下载城市包，之后不联网也能看。")
                } actions: {
                    Button("去下载") { model.tab = .packs }
                }
            } else if model.center == nil {
                locationState
            } else if !model.centerIsCovered {
                ContentUnavailableView("这里不在已下载的城市范围内", systemImage: "map",
                                       description: Text("已安装：\(cityNames)。可以在地图上拖到这些城市看看。"))
            } else if model.results.isEmpty {
                ContentUnavailableView("\(Geo.distanceText(model.radius))内没有找到故事", systemImage: "magnifyingglass",
                                       description: Text(model.filter.isActive ? "试试放宽筛选或扩大范围。" : "试试扩大范围。"))
            } else {
                ForEach(model.results) { item in
                    NavigationLink(value: item.story) {
                        StoryRow(item: item)
                    }
                }
            }
        }
        .listStyle(.plain)
        .navigationTitle(model.browseCenter == nil ? String(localized: "附近的历史")
                         : (model.browseName ?? String(localized: "地图选点附近")))
        .navigationDestination(for: Story.self) { StoryDetailView(story: $0) }
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { showFilters = true } label: {
                    Image(systemName: model.filter.isActive
                          ? "line.3.horizontal.decrease.circle.fill" : "line.3.horizontal.decrease.circle")
                }
                .accessibilityLabel("筛选")
            }
        }
        .sheet(isPresented: $showFilters) { FilterSheet().presentationDetents([.medium, .large]) }
        .refreshable { model.refresh() }
        #if DEBUG
        // Screenshot hooks: -showFilters, -openFirstStory
        .navigationDestination(item: $debugStory) { StoryDetailView(story: $0) }
        .onAppear {
            if ProcessInfo.processInfo.arguments.contains("-showFilters") { showFilters = true }
        }
        .onChange(of: model.results.count) {
            if !split, debugStory == nil, ProcessInfo.processInfo.arguments.contains("-openFirstStory") {
                debugStory = model.results.first?.story
            }
        }
        #endif
    }

    private var cityNames: String {
        model.packs.installed.map(\.db.meta.displayName).joined(separator: AppLanguage.isEnglish ? ", " : "、")
    }

    @ViewBuilder private var header: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text("\(Geo.distanceText(model.radius))内 · \(model.results.count) 条")
                    .font(.subheadline).foregroundStyle(.secondary)
                Spacer()
                if model.browseCenter != nil {
                    Button("回到我的位置", systemImage: "location.fill") { model.useMyLocation() }
                        .font(.subheadline)
                        .buttonStyle(.borderless)
                }
            }
            if model.browseCenter == nil && !model.location.isPrecise {
                Label("已关闭精确位置，列表按大致位置排序。", systemImage: "location.slash")
                    .font(.footnote).foregroundStyle(.orange)
            }
        }
        .listRowSeparator(.hidden)
    }

    @ViewBuilder private var locationState: some View {
        if model.location.isDenied {
            ContentUnavailableView {
                Label("没有定位权限", systemImage: "location.slash")
            } description: {
                Text("打开定位后会列出你附近的故事；也可以在地图上拖到任意地方看那里的故事。")
            } actions: {
                Button("打开设置") {
                    if let url = URL(string: UIApplication.openSettingsURLString) { UIApplication.shared.open(url) }
                }
                Button("去地图看看") { model.tab = .map }
            }
        } else {
            HStack { Spacer(); ProgressView("正在定位…"); Spacer() }
                .padding(.vertical, 40)
                .listRowSeparator(.hidden)
        }
    }
}
