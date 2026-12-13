import CoreLocation
import Foundation
import Observation

enum AppTab: Hashable { case nearby, map, packs }

/// Shared state for the list, map and filters.
@MainActor
@Observable
final class AppModel {
    let packs = PackStore()
    let location = LocationService()

    var tab: AppTab = .nearby
    var filter = StoryFilter() { didSet { refresh() } }
    /// 默认 1 公里，可调 300 米到 5 公里
    var radius: CLLocationDistance = {
        let v = UserDefaults.standard.double(forKey: "radius")
        return v == 0 ? 1000 : v
    }() {
        didSet {
            UserDefaults.standard.set(radius, forKey: "radius")
            refresh()
        }
    }
    /// A point picked on the map. nil means “where I am”.
    var browseCenter: CLLocationCoordinate2D? { didSet { refresh() } }
    var browseName: String?

    private(set) var results: [NearbyStory] = []
    /// The story beside the list on iPad.
    var selectedStory: Story?

    /// Keeps the iPad detail column filled: the first result when the
    /// selected story is no longer in the list.
    func keepSelection() {
        if !results.contains(where: { $0.story.id == selectedStory?.id }) { selectedStory = results.first?.story }
    }

    /// App.opened bookkeeping, see AppModel+Analytics.
    @ObservationIgnored var openedTask: Task<Void, Never>?
    @ObservationIgnored var openedCounted = false

    static let radiusSteps: [CLLocationDistance] = [300, 500, 1000, 2000, 3000, 5000]

    var center: CLLocationCoordinate2D? { browseCenter ?? location.location?.coordinate }

    /// True when the list center is inside a pack outside China: the era filter
    /// then shows centuries instead of Chinese periods.
    var usesCenturies: Bool {
        guard let c = center else { return false }
        return packs.installed.contains {
            Period.usesCenturies(city: $0.db.meta.city, country: $0.db.meta.country) && $0.db.contains(latitude: c.latitude, longitude: c.longitude)
        }
    }

    var centerIsCovered: Bool {
        guard let c = center else { return true }
        return packs.covers(latitude: c.latitude, longitude: c.longitude)
    }

    /// Re-run the nearby query. A 5 km box holds at most a few thousand rows,
    /// well under the 50 ms budget on a phone.
    func refresh() {
        guard let c = center else {
            results = []
            return
        }
        let (a, b, cc, d) = Geo.box(around: c, radius: radius)
        let here = CLLocation(latitude: c.latitude, longitude: c.longitude)
        results = packs.stories(minLat: a, maxLat: b, minLon: cc, maxLon: d)
            .filter(filter.matches)
            .compactMap { s -> NearbyStory? in
                let dist = here.distance(from: s.location)
                guard dist <= radius else { return nil }
                return NearbyStory(story: s, distance: dist, bearing: Geo.bearing(from: c, to: s.coordinate),
                                   rank: Ranking.rank(score: s.score, distance: dist, radius: radius))
            }
            .sorted { $0.rank > $1.rank }
    }

    /// Stories to pin on the map for the visible region: filtered, best score
    /// first, capped so the map stays responsive. Clustering does the rest.
    func mapStories(minLat: Double, maxLat: Double, minLon: Double, maxLon: Double, cap: Int = 400) -> [Story] {
        let all = packs.stories(minLat: minLat, maxLat: maxLat, minLon: minLon, maxLon: maxLon, limit: cap * 3)
            .filter(filter.matches)
            .sorted { $0.score > $1.score }
        return Array(all.prefix(cap))
    }

    func nearby(_ story: Story) -> NearbyStory? {
        guard let c = location.location?.coordinate else { return nil }
        let d = CLLocation(latitude: c.latitude, longitude: c.longitude).distance(from: story.location)
        return NearbyStory(story: story, distance: d, bearing: Geo.bearing(from: c, to: story.coordinate), rank: 0)
    }

    func useMyLocation() {
        browseName = nil
        browseCenter = nil
    }
}
