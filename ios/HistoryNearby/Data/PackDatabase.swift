import Foundation
import SQLite3

/// Read-only access to one city pack (SQLite + R*Tree), built by
/// pipeline/hn/pack.py. All queries run on the local file; no network.
final class PackDatabase {
    struct Meta {
        let city: String
        let nameZh: String
        let nameEn: String
        /// "CN", "US", "JP"; empty in packs built before the key existed.
        let country: String
        let version: String
        let count: Int
        /// south, west, north, east
        let bbox: [Double]
        var displayName: String { AppLanguage.isEnglish && !nameEn.isEmpty ? nameEn : nameZh }
    }

    enum PackError: LocalizedError {
        case open(String), notAPack(String)
        var errorDescription: String? {
            switch self {
            case .open(let m): String(localized: "打不开城市包：\(m)")
            case .notAPack(let m): String(localized: "这个文件不是有效的城市包：\(m)")
            }
        }
    }

    let url: URL
    let meta: Meta
    private var db: OpaquePointer?
    private var hasRTree = true
    /// why_en and en_ai; packs built before the English version lack them.
    private let hasEnglishColumns: Bool
    private let lock = NSLock()

    init(url: URL) throws {
        self.url = url
        var handle: OpaquePointer?
        let flags = SQLITE_OPEN_READONLY | SQLITE_OPEN_NOMUTEX
        guard sqlite3_open_v2(url.path, &handle, flags, nil) == SQLITE_OK, let handle else {
            let msg = handle.map { String(cString: sqlite3_errmsg($0)) } ?? "unknown"
            sqlite3_close(handle)
            throw PackError.open(msg)
        }
        db = handle
        var probe: OpaquePointer?
        hasEnglishColumns = sqlite3_prepare_v2(handle, "SELECT why_en, en_ai FROM stories LIMIT 0", -1, &probe, nil) == SQLITE_OK
        sqlite3_finalize(probe)
        do {
            meta = try Self.readMeta(handle)
        } catch {
            sqlite3_close(handle)
            db = nil
            throw error
        }
    }

    deinit { sqlite3_close(db) }

    private static func readMeta(_ db: OpaquePointer) throws -> Meta {
        var stmt: OpaquePointer?
        guard sqlite3_prepare_v2(db, "SELECT key, value FROM meta", -1, &stmt, nil) == SQLITE_OK else {
            throw PackError.notAPack(String(cString: sqlite3_errmsg(db)))
        }
        defer { sqlite3_finalize(stmt) }
        var m: [String: String] = [:]
        while sqlite3_step(stmt) == SQLITE_ROW {
            m[text(stmt, 0)] = text(stmt, 1)
        }
        guard let city = m["city"], let version = m["version"] else { throw PackError.notAPack(String(localized: "缺少 meta")) }
        var bbox: [Double] = []
        if let b = m["bbox"], let data = b.data(using: .utf8),
           let arr = try? JSONSerialization.jsonObject(with: data) as? [Double] {
            bbox = arr
        }
        return Meta(city: city, nameZh: m["name_zh"] ?? city, nameEn: m["name_en"] ?? "", country: m["country"] ?? "", version: version,
                    count: Int(m["count"] ?? "") ?? 0, bbox: bbox)
    }

    func intersects(minLat: Double, maxLat: Double, minLon: Double, maxLon: Double) -> Bool {
        guard meta.bbox.count == 4 else { return true }
        let (s, w, n, e) = (meta.bbox[0], meta.bbox[1], meta.bbox[2], meta.bbox[3])
        return !(maxLat < s || minLat > n || maxLon < w || minLon > e)
    }

    func contains(latitude: Double, longitude: Double) -> Bool {
        guard meta.bbox.count == 4 else { return false }
        return latitude >= meta.bbox[0] && latitude <= meta.bbox[2]
            && longitude >= meta.bbox[1] && longitude <= meta.bbox[3]
    }

    private var columns: String { Self.baseColumns + (hasEnglishColumns ? ", s.why_en, s.en_ai" : ", '', 0") }

    private static let baseColumns = """
        s.key, s.title_zh, s.title_en, s.summary_zh, s.summary_en, s.why_zh, s.year, s.year_label, s.era,
        s.categories, s.score, s.lat, s.lon, s.coord_kind, s.source, s.url, s.url_alt, s.license,
        s.attribution, s.ai
        """

    /// Stories whose point lies inside the box, best score first.
    func stories(minLat: Double, maxLat: Double, minLon: Double, maxLon: Double, limit: Int = 5000) -> [Story] {
        lock.lock()
        defer { lock.unlock() }
        guard let db else { return [] }
        let rtreeSQL = """
            SELECT \(columns) FROM stories_rtree r JOIN stories s ON s.id = r.id
            WHERE r.min_lat >= ?1 AND r.max_lat <= ?2 AND r.min_lon >= ?3 AND r.max_lon <= ?4
            ORDER BY s.score DESC LIMIT ?5
            """
        let plainSQL = """
            SELECT \(columns) FROM stories s
            WHERE s.lat BETWEEN ?1 AND ?2 AND s.lon BETWEEN ?3 AND ?4
            ORDER BY s.score DESC LIMIT ?5
            """
        var stmt: OpaquePointer?
        if hasRTree, sqlite3_prepare_v2(db, rtreeSQL, -1, &stmt, nil) != SQLITE_OK {
            // System SQLite without the R*Tree module: fall back to a plain range scan.
            hasRTree = false
            sqlite3_finalize(stmt)
            stmt = nil
        }
        if stmt == nil, sqlite3_prepare_v2(db, plainSQL, -1, &stmt, nil) != SQLITE_OK { return [] }
        defer { sqlite3_finalize(stmt) }
        sqlite3_bind_double(stmt, 1, minLat)
        sqlite3_bind_double(stmt, 2, maxLat)
        sqlite3_bind_double(stmt, 3, minLon)
        sqlite3_bind_double(stmt, 4, maxLon)
        sqlite3_bind_int(stmt, 5, Int32(limit))
        var out: [Story] = []
        while sqlite3_step(stmt) == SQLITE_ROW {
            out.append(row(stmt))
        }
        return out
    }

    private func row(_ s: OpaquePointer?) -> Story {
        let t = { (i: Int32) in Self.text(s, i) }
        let cats = t(9).split(separator: ",").compactMap { StoryCategory(rawValue: String($0)) }
        return Story(
            key: t(0), city: meta.city, country: meta.country, titleZh: t(1), titleEn: t(2), summaryZh: t(3), summaryEn: t(4),
            whyZh: t(5),
            year: sqlite3_column_type(s, 6) == SQLITE_NULL ? nil : Int(sqlite3_column_int64(s, 6)),
            yearLabel: t(7), era: Era(rawValue: t(8)), categories: cats.isEmpty ? [.architecture] : cats,
            score: sqlite3_column_double(s, 10), latitude: sqlite3_column_double(s, 11),
            longitude: sqlite3_column_double(s, 12), coordKind: t(13), source: t(14),
            url: URL(string: t(15)), urlAlt: URL(string: t(16)), license: t(17), attribution: t(18),
            isAI: sqlite3_column_int(s, 19) != 0, whyEn: t(20), isEnglishAI: sqlite3_column_int(s, 21) != 0)
    }

    private static func text(_ s: OpaquePointer?, _ i: Int32) -> String {
        guard let c = sqlite3_column_text(s, i) else { return "" }
        return String(cString: c)
    }
}
