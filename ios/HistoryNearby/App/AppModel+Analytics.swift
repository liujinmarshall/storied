import CoreLocation
import Foundation

/// What the anonymous statistics may know about the user's whereabouts: the
/// city id of the installed pack they are in, worked out on the device.
extension AppModel {
    static let uncovered = "未覆盖"
    static let unknown = "未知"

    /// City id (“xiamen”) of the installed pack around a point.
    func packCity(at c: CLLocationCoordinate2D) -> String {
        packs.installed.first { $0.db.contains(latitude: c.latitude, longitude: c.longitude) }?.db.meta.city ?? Self.uncovered
    }

    /// The city the user is in (not the point picked on the map).
    var analyticsCity: String {
        location.location.map { packCity(at: $0.coordinate) } ?? Self.unknown
    }

    var locationAuth: String {
        switch location.authorization {
        case .notDetermined: "notDetermined"
        case .authorizedWhenInUse, .authorizedAlways: location.isPrecise ? "precise" : "approximate"
        default: "denied"
        }
    }

    func distanceBucket(to story: Story) -> String {
        guard let d = nearby(story)?.distance else { return "无定位" }
        switch d {
        case ..<300: return "<300m"
        case ..<1000: return "300m-1km"
        case ..<5000: return "1-5km"
        default: return ">5km"
        }
    }

    /// Sends App.opened once per foreground, when a current fix arrives or after 8 seconds.
    func appBecameActive() {
        guard !openedCounted, openedTask == nil else { return }
        let start = Date.now
        openedTask = Task {
            // A fix from before the app went to the background may be in another city.
            while Date.now.timeIntervalSince(start) < 8, !location.isDenied,
                  (location.location?.timestamp ?? .distantPast) < start.addingTimeInterval(-60) {
                do { try await Task.sleep(for: .milliseconds(250)) } catch { return }
            }
            sendOpened()
        }
    }

    /// Leaving before the wait is over still counts as one opening.
    func appWentToBackground() {
        if openedTask != nil, !openedCounted { sendOpened() }
        openedCounted = false
    }

    private func sendOpened() {
        openedTask?.cancel()
        openedTask = nil
        openedCounted = true
        Analytics.send("App.opened", ["city": analyticsCity, "locationAuth": locationAuth,
                                      "browsing": browseCenter != nil ? "true" : "false"])
    }
}
