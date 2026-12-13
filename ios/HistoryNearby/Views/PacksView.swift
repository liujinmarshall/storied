import SwiftUI
import UniformTypeIdentifiers

/// 城市包：按城市下载，下载后列表、详情和筛选都不需要网络。
struct PacksView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.openURL) private var openURL
    @State private var importing = false
    @State private var urlText = ""
    @AppStorage(Analytics.enabledKey) private var analyticsOn = true

    var body: some View {
        let packs = model.packs
        List {
            Section {
                if packs.installed.isEmpty {
                    Text("还没有城市包。").foregroundStyle(.secondary)
                }
                ForEach(packs.installed) { p in
                    VStack(alignment: .leading, spacing: 2) {
                        Text(p.db.meta.displayName).font(.headline)
                        Text("\(p.db.meta.count) 条 · 版本 \(p.db.meta.version)\(p.bundled ? String(localized: " · 随 App 附带") : "")")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    .swipeActions {
                        if !p.bundled {
                            Button("删除", role: .destructive) {
                                packs.delete(p.db.meta.city)
                                model.refresh()
                            }
                        }
                    }
                }
            } header: { Text("已安装") }

            Section {
                if packs.remote.isEmpty {
                    Text(packs.baseURL.isEmpty ? "填写下方的城市包地址后可以在线下载和更新。" : "没有可下载的城市包，下拉刷新。")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                ForEach(packs.remote) { r in
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(r.displayName)
                            Text("\(r.count) 条 · \(ByteCountFormatter.string(fromByteCount: Int64(r.bytes), countStyle: .file)) · 版本 \(r.version)")
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        if packs.downloading.contains(r.city) {
                            ProgressView()
                        } else if packs.hasUpdate(r) {
                            Button(packs.installedVersion(r.city) == nil ? "下载" : "更新") {
                                Task {
                                    await packs.download(r)
                                    model.refresh()
                                }
                            }
                            .buttonStyle(.bordered)
                        } else {
                            Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                        }
                    }
                }
            } header: { Text("在线下载") }

            Section {
                TextField("https://…/packs/", text: $urlText)
                    .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                    .onSubmit { saveURL() }
                Button("保存并检查更新") { saveURL() }
                Button("从“文件”导入城市包…") { importing = true }
            } header: {
                Text("城市包地址")
            } footer: {
                Text("填放 manifest.json 的文件夹地址（HTTPS）。也可以把 .sqlite 或 .sqlite.deflate 文件用隔空投送或“文件”导入。")
            }

            if let err = packs.lastError {
                Section { Text(err).foregroundStyle(.red).font(.footnote) }
            }

            Section {
                Button {
                    if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
                } label: {
                    LabeledContent {
                        Text(AppLanguage.isEnglish ? "English" as String : "简体中文")
                    } label: {
                        Label("语言 / Language", systemImage: "globe")
                    }
                }
            } footer: {
                Text("在系统设置里切换中文或英文。")
            }

            Section {
                Toggle("匿名使用统计", isOn: $analyticsOn)
                    .onChange(of: analyticsOn) { _, on in Analytics.isEnabled = on }
            } footer: {
                Text("帮助改进 App。只发送城市名和使用情况，不发送坐标或任何个人信息。")
            }

            Section {
                Text("""
                    数据来源：维基百科（CC BY-SA 4.0，摘要为改写作品，同样按 CC BY-SA 4.0 授权）、Wikidata（CC0）、\
                    美国国家史迹名录 NRHP（美国国家公园管理局）、各级文物保护单位名录（政府公布）。\
                    地点数据 © OpenStreetMap 贡献者（ODbL）。地图 © Apple 及其数据提供方。
                    """)
                Text("你的坐标只在本机使用：附近查询全部在本机完成，App 没有账号，不上传坐标或行程。匿名使用统计只发送城市名、使用情况和设备型号等基本信息，可以随时关闭。")
                Text("图片来自维基共享资源，作者和许可见每张图下方。打开有图片的故事时，App 会向维基媒体的服务器下载大图，对方能看到你的 IP 地址和所看的图片；不会发送坐标。")
            } header: { Text("关于") }
            .font(.footnote).foregroundStyle(.secondary)
        }
        .navigationTitle("城市包")
        .onAppear { urlText = packs.baseURL }
        .refreshable { await packs.checkForUpdates() }
        .fileImporter(isPresented: $importing,
                      allowedContentTypes: [UTType(filenameExtension: "sqlite") ?? .data,
                                            UTType(filenameExtension: "deflate") ?? .data, .data]) { result in
            if case .success(let url) = result {
                packs.importFile(url)
                model.refresh()
            }
        }
    }

    private func saveURL() {
        var s = urlText.trimmingCharacters(in: .whitespaces)
        if !s.isEmpty && !s.hasSuffix("/") { s += "/" }
        model.packs.baseURL = s
        urlText = s
        Task { await model.packs.checkForUpdates() }
    }
}
