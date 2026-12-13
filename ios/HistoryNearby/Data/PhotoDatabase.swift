import Foundation
import ImageIO
import SQLite3
import UIKit

/// A story's picture from Wikimedia Commons, with the credit its license asks for.
struct StoryPhoto: Hashable {
    /// File page on Commons.
    let page: URL?
    /// 960 px picture on Wikimedia's servers.
    let url: URL?
    let author: String
    let license: String
    let licenseURL: URL?
    /// Offline copy, for the best-scored stories of the city.
    let thumb: Data?

    var displayAuthor: String {
        author.isEmpty || author.lowercased().hasPrefix("unknown") ? String(localized: "作者不详") : author
    }
}

/// <city>.photos, built by pipeline/hn/photos.py. Keyed by story key and
/// separate from the city pack, so either can be updated alone.
final class PhotoDatabase {
    private var db: OpaquePointer?
    private let lock = NSLock()
    let city: String
    let version: String

    init?(url: URL) {
        guard sqlite3_open_v2(url.path, &db, SQLITE_OPEN_READONLY | SQLITE_OPEN_NOMUTEX, nil) == SQLITE_OK else {
            sqlite3_close(db)
            return nil
        }
        var m: [String: String] = [:]
        var stmt: OpaquePointer?
        if sqlite3_prepare_v2(db, "SELECT key, value FROM meta", -1, &stmt, nil) == SQLITE_OK {
            while sqlite3_step(stmt) == SQLITE_ROW { m[Self.text(stmt, 0)] = Self.text(stmt, 1) }
        }
        sqlite3_finalize(stmt)
        guard let c = m["city"] else {
            sqlite3_close(db)
            return nil
        }
        city = c
        version = m["version"] ?? ""
    }

    deinit { sqlite3_close(db) }

    func photo(_ key: String) -> StoryPhoto? {
        lock.lock()
        defer { lock.unlock() }
        var s: OpaquePointer?
        guard sqlite3_prepare_v2(db, "SELECT page, url, author, license, license_url, thumb FROM photos WHERE key = ?1",
                                 -1, &s, nil) == SQLITE_OK else { return nil }
        defer { sqlite3_finalize(s) }
        sqlite3_bind_text(s, 1, key, -1, unsafeBitCast(-1, to: sqlite3_destructor_type.self))  // SQLITE_TRANSIENT
        guard sqlite3_step(s) == SQLITE_ROW else { return nil }
        let thumb = sqlite3_column_blob(s, 5).map { Data(bytes: $0, count: Int(sqlite3_column_bytes(s, 5))) }
        return StoryPhoto(page: URL(string: Self.text(s, 0)), url: URL(string: Self.text(s, 1)), author: Self.text(s, 2),
                          license: Self.text(s, 3), licenseURL: URL(string: Self.text(s, 4)), thumb: thumb)
    }

    private static func text(_ s: OpaquePointer?, _ i: Int32) -> String {
        sqlite3_column_text(s, i).map { String(cString: $0) } ?? ""
    }
}

/// Full pictures from Wikimedia, kept on disk once seen.
enum PhotoLoader {
    private static let session: URLSession = {
        let c = URLSessionConfiguration.default
        c.urlCache = URLCache(memoryCapacity: 10 << 20, diskCapacity: 200 << 20, directory: FileManager.default
            .urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("Photos", isDirectory: true))
        c.requestCachePolicy = .returnCacheDataElseLoad
        c.timeoutIntervalForRequest = 20
        c.httpCookieStorage = nil
        // Wikimedia asks apps to name themselves.
        c.httpAdditionalHeaders = ["User-Agent": "Storied/0.1 (iOS app; personal non-commercial project)"]
        return URLSession(configuration: c)
    }()

    static func load(_ url: URL) async -> UIImage? {
        guard let (data, resp) = try? await session.data(from: url),
              (resp as? HTTPURLResponse)?.statusCode == 200 else { return nil }
        return await UIImage(data: data)?.byPreparingForDisplay()
    }
}
