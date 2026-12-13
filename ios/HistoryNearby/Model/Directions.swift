import CoreLocation
import MapKit
import UIKit

/// GCJ-02, the shifted coordinates every map sold in mainland China uses (300–700 m off WGS-84).
/// The packs store WGS-84. Same formula as pipeline/hn/gcj.py.
enum ChinaCoordinates {
    static func toGCJ(_ c: CLLocationCoordinate2D) -> CLLocationCoordinate2D {
        let x = c.longitude - 105, y = c.latitude - 35, pi = Double.pi
        let wave = (20 * sin(6 * x * pi) + 20 * sin(2 * x * pi)) * 2 / 3
        var dLat = -100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * sqrt(abs(x)) + wave
        dLat += (20 * sin(y * pi) + 40 * sin(y / 3 * pi)) * 2 / 3
        dLat += (160 * sin(y / 12 * pi) + 320 * sin(y * pi / 30)) * 2 / 3
        var dLon = 300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * sqrt(abs(x)) + wave
        dLon += (20 * sin(x * pi) + 40 * sin(x / 3 * pi)) * 2 / 3
        dLon += (150 * sin(x / 12 * pi) + 300 * sin(x / 30 * pi)) * 2 / 3
        let a = 6378245.0, ee = 0.00669342162296594323, rad = c.latitude * pi / 180
        let m = 1 - ee * sin(rad) * sin(rad)
        return .init(latitude: c.latitude + dLat * 180 / (a * (1 - ee) / (m * sqrt(m)) * pi),
                     longitude: c.longitude + dLon * 180 / (a / sqrt(m) * cos(rad) * pi))
    }

    /// Rough box of the mainland, only for “is this phone in China right now”.
    static func maybeMainland(_ c: CLLocationCoordinate2D) -> Bool {
        (18...54).contains(c.latitude) && (73...135).contains(c.longitude)
    }
}

extension Story {
    /// Hong Kong, Macau and Taiwan have country codes of their own and no shift.
    var isMainlandChina: Bool {
        country.isEmpty ? ["xiamen", "shanghai", "nanjing", "beijing"].contains(city) : country == "CN"
    }
}

/// 导航前往：苹果地图，内地城市另有高德和百度（装了才显示）。
@MainActor
enum Directions {
    enum OtherApp: String, CaseIterable, Identifiable {
        case amap, baidu
        var id: String { rawValue }
        var title: String {
            switch self {
            case .amap: String(localized: "高德地图")
            case .baidu: String(localized: "百度地图")
            }
        }
        var scheme: String { self == .amap ? "iosamap" : "baidumap" }
        @MainActor var isInstalled: Bool { URL(string: "\(scheme)://").map { UIApplication.shared.canOpenURL($0) } ?? false }

        func url(to story: Story, walking: Bool) -> URL? {
            let c = ChinaCoordinates.toGCJ(story.coordinate)
            let lat = String(format: "%.6f", c.latitude), lon = String(format: "%.6f", c.longitude)
            // Chinese apps: the Chinese name. “|” and “,” separate fields in Baidu's destination.
            let name = story.titleZh.replacingOccurrences(of: "|", with: " ").replacingOccurrences(of: ",", with: "，")
            var u = URLComponents()
            u.scheme = scheme
            switch self {
            case .amap:
                u.host = "path"
                // dev=0: the coordinates are GCJ-02 already.
                u.queryItems = [.init(name: "sourceApplication", value: "Storied"), .init(name: "dlat", value: lat),
                                .init(name: "dlon", value: lon), .init(name: "dname", value: name),
                                .init(name: "dev", value: "0"), .init(name: "t", value: walking ? "2" : "0")]
            case .baidu:
                u.host = "map"
                u.path = "/direction"
                u.queryItems = [.init(name: "destination", value: "latlng:\(lat),\(lon)|name:\(name)"),
                                .init(name: "coord_type", value: "gcj02"),
                                .init(name: "mode", value: walking ? "walking" : "driving"),
                                .init(name: "src", value: "ios.historynearby.storied")]
            }
            return u.url
        }
    }

    static func available(for story: Story) -> [OtherApp] {
        story.isMainlandChina ? OtherApp.allCases.filter(\.isInstalled) : []
    }

    static func open(_ app: OtherApp, to story: Story, distance: CLLocationDistance?) {
        guard let url = app.url(to: story, walking: isWalk(distance)) else { return }
        UIApplication.shared.open(url)
    }

    static func openAppleMaps(to story: Story, distance: CLLocationDistance?, user: CLLocationCoordinate2D?) async {
        var c = story.coordinate
        if story.isMainlandChina, await appleUsesGCJ(user: user) { c = ChinaCoordinates.toGCJ(c) }
        let item = MKMapItem(location: CLLocation(latitude: c.latitude, longitude: c.longitude), address: nil)
        item.name = story.displayTitle
        item.openInMaps(launchOptions: [MKLaunchOptionsDirectionsModeKey:
            isWalk(distance) ? MKLaunchOptionsDirectionsModeWalking : MKLaunchOptionsDirectionsModeDefault])
    }

    private static func isWalk(_ d: CLLocationDistance?) -> Bool { d.map { $0 <= 3000 } ?? false }

    /// What Apple's maps of the mainland are in depends on where the phone is: searched from the US they
    /// come back in WGS-84 (checked Dec 2026), inside China they are reported to be GCJ-02. Apple documents neither, so ask: look up a
    /// landmark whose WGS-84 position is known and see which of the two it comes back as.
    private static var probed: (usesGCJ: Bool, inChina: Bool)?

    private static func appleUsesGCJ(user: CLLocationCoordinate2D?) async -> Bool {
        let inChina = user.map(ChinaCoordinates.maybeMainland) ?? (Locale.current.region?.identifier == "CN")
        if let probed, probed.inChina == inChina { return probed.usesGCJ }
        let found = await withTaskGroup(of: Bool?.self) { group in
            group.addTask { await probe() }
            group.addTask { try? await Task.sleep(for: .seconds(2)); return nil }
            let first = await group.next() ?? nil
            group.cancelAll()
            return first
        }
        guard let found else { return inChina }
        probed = (found, inChina)
        return found
    }

    /// nil when the search fails or finds something else.
    nonisolated static func probe() async -> Bool? {
        let wgs = CLLocationCoordinate2D(latitude: 39.903179, longitude: 116.391528)  // 人民英雄纪念碑
        let gcj = ChinaCoordinates.toGCJ(wgs)
        let request = MKLocalSearch.Request()
        request.naturalLanguageQuery = "人民英雄纪念碑"
        request.region = MKCoordinateRegion(center: wgs, latitudinalMeters: 3000, longitudinalMeters: 3000)
        guard let items = try? await MKLocalSearch(request: request).start().mapItems else { return nil }
        for item in items.prefix(3) {
            let toWGS = item.location.distance(from: CLLocation(latitude: wgs.latitude, longitude: wgs.longitude))
            let toGCJ = item.location.distance(from: CLLocation(latitude: gcj.latitude, longitude: gcj.longitude))
            if min(toWGS, toGCJ) < 150 { return toGCJ < toWGS }
        }
        return nil
    }
}
