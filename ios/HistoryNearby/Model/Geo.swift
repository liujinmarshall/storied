import CoreLocation
import Foundation

enum Geo {
    /// Bounding box around a point, in degrees: (minLat, maxLat, minLon, maxLon).
    static func box(around c: CLLocationCoordinate2D, radius: CLLocationDistance) -> (Double, Double, Double, Double) {
        let dLat = radius / 111_320.0
        let dLon = radius / (111_320.0 * max(0.01, cos(c.latitude * .pi / 180)))
        return (c.latitude - dLat, c.latitude + dLat, c.longitude - dLon, c.longitude + dLon)
    }

    /// Initial bearing from a to b, degrees clockwise from north.
    static func bearing(from a: CLLocationCoordinate2D, to b: CLLocationCoordinate2D) -> Double {
        let p1 = a.latitude * .pi / 180, p2 = b.latitude * .pi / 180
        let dl = (b.longitude - a.longitude) * .pi / 180
        let y = sin(dl) * cos(p2)
        let x = cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dl)
        let deg = atan2(y, x) * 180 / .pi
        return (deg + 360).truncatingRemainder(dividingBy: 360)
    }

    static func compassName(_ bearing: Double) -> String {
        let names = [String(localized: "北"), String(localized: "东北"), String(localized: "东"), String(localized: "东南"), String(localized: "南"), String(localized: "西南"), String(localized: "西"), String(localized: "西北")]
        return names[Int((bearing + 22.5) / 45) % 8]
    }

    static func distanceText(_ d: CLLocationDistance) -> String {
        if d < 1000 { return String(localized: "\(Int((d / 10).rounded()) * 10) 米") }
        let km = String(format: "%.1f", d / 1000)
        return String(localized: "\(km) 公里")
    }
}

enum Ranking {
    /// 排序 = 有趣程度 × 距离衰减. The decay length scales with the chosen
    /// radius so a 5 km search still surfaces far-but-famous places, while at
    /// 300 m the closest things win.
    static func rank(score: Double, distance: CLLocationDistance, radius: CLLocationDistance) -> Double {
        let tau = max(radius / 2, 150)
        return score * exp(-distance / tau)
    }
}
