import CryptoKit
import Foundation
import Observation

/// One entry of manifest.json, published next to the packs by the pipeline.
struct RemotePack: Decodable, Identifiable, Hashable {
    let city: String
    let name_zh: String
    let name_en: String?
    let version: String
    let count: Int
    let file: String
    let bytes: Int
    let sha256: String
    var id: String { city }
    var displayName: String { AppLanguage.isEnglish ? name_en ?? name_zh : name_zh }
}

private struct Manifest: Decodable {
    let packs: [RemotePack]
}

/// Installed city packs: bundled into the app, downloaded from the pack
/// server, or imported from Files. Downloaded/imported packs live in
/// Application Support/Packs and win over a bundled pack with an older version.
@MainActor
@Observable
final class PackStore {
    struct Installed: Identifiable {
        let db: PackDatabase
        let bundled: Bool
        var id: String { db.meta.city }
    }

    private(set) var installed: [Installed] = []
    /// Pictures by city. They come with the app; a city without them just has no pictures.
    @ObservationIgnored private lazy var photos: [String: PhotoDatabase] = {
        let urls = (Bundle.main.urls(forResourcesWithExtension: "photos", subdirectory: nil) ?? [])
            + (Bundle.main.urls(forResourcesWithExtension: "photos", subdirectory: "BundledPacks") ?? [])
        return Dictionary(urls.compactMap(PhotoDatabase.init(url:)).map { ($0.city, $0) }, uniquingKeysWith: { a, _ in a })
    }()
    private(set) var remote: [RemotePack] = []
    private(set) var downloading: Set<String> = []
    var lastError: String?

    static let defaultsKey = "packBaseURL"

    /// Folder URL that holds manifest.json and the *.sqlite.deflate files.
    var baseURL: String {
        get { UserDefaults.standard.string(forKey: Self.defaultsKey) ?? "" }
        set { UserDefaults.standard.set(newValue.trimmingCharacters(in: .whitespaces), forKey: Self.defaultsKey) }
    }

    private let dir: URL = {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        let d = base.appendingPathComponent("Packs", isDirectory: true)
        try? FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
        var v = d
        var rv = URLResourceValues()
        rv.isExcludedFromBackup = true  // rebuildable data; keep it out of iCloud backup
        try? v.setResourceValues(rv)
        return d
    }()

    init() { reload() }

    func reload() {
        var best: [String: Installed] = [:]
        func consider(_ url: URL, bundled: Bool) {
            guard let db = try? PackDatabase(url: url) else { return }
            if let cur = best[db.meta.city], cur.db.meta.version >= db.meta.version { return }
            best[db.meta.city] = Installed(db: db, bundled: bundled)
        }
        let bundleURLs = (Bundle.main.urls(forResourcesWithExtension: "sqlite", subdirectory: nil) ?? [])
            + (Bundle.main.urls(forResourcesWithExtension: "sqlite", subdirectory: "BundledPacks") ?? [])
        bundleURLs.forEach { consider($0, bundled: true) }
        let local = (try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)) ?? []
        local.filter { $0.pathExtension == "sqlite" }.forEach { consider($0, bundled: false) }
        installed = best.values.sorted { $0.db.meta.city < $1.db.meta.city }
    }

    func installedVersion(_ city: String) -> String? {
        installed.first { $0.db.meta.city == city }?.db.meta.version
    }

    // MARK: Queries

    func stories(minLat: Double, maxLat: Double, minLon: Double, maxLon: Double, limit: Int = 5000) -> [Story] {
        installed
            .filter { $0.db.intersects(minLat: minLat, maxLat: maxLat, minLon: minLon, maxLon: maxLon) }
            .flatMap { $0.db.stories(minLat: minLat, maxLat: maxLat, minLon: minLon, maxLon: maxLon, limit: limit) }
    }

    func covers(latitude: Double, longitude: Double) -> Bool {
        installed.contains { $0.db.contains(latitude: latitude, longitude: longitude) }
    }

    func photo(for story: Story) -> StoryPhoto? { photos[story.city]?.photo(story.key) }

    // MARK: Network (only when the user asks, or on launch to check for updates)

    func checkForUpdates() async {
        guard let base = URL(string: baseURL), !baseURL.isEmpty else { return }
        do {
            let (data, resp) = try await URLSession.shared.data(from: base.appendingPathComponent("manifest.json"))
            try Self.ensureOK(resp)
            remote = try JSONDecoder().decode(Manifest.self, from: data).packs
            lastError = nil
        } catch {
            lastError = String(localized: "检查更新失败：\(error.localizedDescription)")
        }
    }

    func hasUpdate(_ p: RemotePack) -> Bool {
        guard let v = installedVersion(p.city) else { return true }
        return p.version > v
    }

    func download(_ p: RemotePack) async {
        guard let base = URL(string: baseURL) else { return }
        downloading.insert(p.city)
        defer { downloading.remove(p.city) }
        do {
            let (tmp, resp) = try await URLSession.shared.download(from: base.appendingPathComponent(p.file))
            try Self.ensureOK(resp)
            let data = try Data(contentsOf: tmp)
            let digest = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
            guard digest == p.sha256 else { throw URLError(.cannotDecodeContentData) }
            let isUpdate = installedVersion(p.city) != nil
            try install(deflated: data, city: p.city)
            lastError = nil
            Analytics.send(isUpdate ? "Pack.updated" : "Pack.downloaded", ["city": p.city])
        } catch {
            lastError = String(localized: "下载\(p.displayName)失败：\(error.localizedDescription)")
        }
    }

    /// Import a pack the user picked in Files / AirDrop: .sqlite or .sqlite.deflate.
    func importFile(_ url: URL) {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        do {
            let data = try Data(contentsOf: url)
            if url.pathExtension == "deflate" {
                try install(deflated: data, city: nil)
            } else {
                try install(raw: data, city: nil)
            }
            lastError = nil
        } catch {
            lastError = String(localized: "导入失败：\(error.localizedDescription)")
        }
    }

    func delete(_ city: String) {
        let target = dir.appendingPathComponent("\(city).sqlite")
        try? FileManager.default.removeItem(at: target)
        reload()
    }

    private func install(deflated: Data, city: String?) throws {
        let raw = try (deflated as NSData).decompressed(using: .zlib) as Data
        try install(raw: raw, city: city)
    }

    private func install(raw: Data, city: String?) throws {
        let tmp = dir.appendingPathComponent("incoming-\(UUID().uuidString).sqlite")
        try raw.write(to: tmp)
        let meta: PackDatabase.Meta
        do {
            meta = try PackDatabase(url: tmp).meta
        } catch {
            try? FileManager.default.removeItem(at: tmp)
            throw error
        }
        if let city, city != meta.city {
            try? FileManager.default.removeItem(at: tmp)
            throw PackDatabase.PackError.notAPack(String(localized: "城市不符"))
        }
        let target = dir.appendingPathComponent("\(meta.city).sqlite")
        // Drop the open handle on the old file before replacing it.
        installed.removeAll { $0.db.url == target }
        if FileManager.default.fileExists(atPath: target.path) {
            _ = try FileManager.default.replaceItemAt(target, withItemAt: tmp)
        } else {
            try FileManager.default.moveItem(at: tmp, to: target)
        }
        reload()
    }

    private static func ensureOK(_ resp: URLResponse) throws {
        if let h = resp as? HTTPURLResponse, !(200..<300).contains(h.statusCode) {
            throw URLError(.badServerResponse)
        }
    }
}
