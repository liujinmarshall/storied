import CoreLocation
import SwiftUI
import UIKit

/// 年代：古代、明清、近代（1840–1949）、现代
enum Era: String, CaseIterable, Identifiable, Hashable {
    case ancient, mingqing, modern, contemporary

    var id: String { rawValue }

    var title: String {
        switch self {
        case .ancient: String(localized: "古代")
        case .mingqing: String(localized: "明清")
        case .modern: String(localized: "近代")
        case .contemporary: String(localized: "现代")
        }
    }

    var range: String {
        switch self {
        case .ancient: String(localized: "1368 年以前")
        case .mingqing: "1368–1839"
        case .modern: "1840–1949"
        case .contemporary: String(localized: "1950 年以后")
        }
    }
}

/// 筛选用的年代分组：中国城市用 古代/明清/近代/现代，其他城市按世纪分。
enum Period: String, CaseIterable, Identifiable, Hashable {
    case ancient, mingqing, modern, contemporary
    case before1800, c19, c20, c21
    /// No key year.
    case unknown

    var id: String { rawValue }

    static let chinese: [Period] = [.ancient, .mingqing, .modern, .contemporary, .unknown]
    static let centuries: [Period] = [.before1800, .c19, .c20, .c21, .unknown]

    var isCentury: Bool { [Period.before1800, .c19, .c20, .c21].contains(self) }

    var title: String {
        switch self {
        case .ancient: String(localized: "古代")
        case .mingqing: String(localized: "明清")
        case .modern: String(localized: "近代")
        case .contemporary: String(localized: "现代")
        case .before1800: String(localized: "1800 年以前")
        case .c19: String(localized: "19 世纪")
        case .c20: String(localized: "20 世纪")
        case .c21: String(localized: "21 世纪")
        case .unknown: String(localized: "年代不详")
        }
    }

    var range: String {
        switch self {
        case .ancient, .mingqing, .modern, .contemporary: Era(rawValue: rawValue)?.range ?? ""
        case .before1800, .unknown: ""
        case .c19: "1800–1899"
        case .c20: "1900–1999"
        case .c21: String(localized: "2000 年以后")
        }
    }

    /// Chinese periods only fit cities in mainland China; everywhere else is
    /// grouped by century. Packs that don't name their country go by city id.
    static func usesCenturies(city: String, country: String) -> Bool {
        country.isEmpty ? !["xiamen", "shanghai", "nanjing", "beijing"].contains(city) : country != "CN"
    }
}

/// 类别：事件、人物、建筑与遗址、战争与军事、航空与交通、地质与自然
enum StoryCategory: String, CaseIterable, Identifiable, Hashable {
    case event, person, architecture, military, aviation, geology

    var id: String { rawValue }

    var title: String {
        switch self {
        case .event: String(localized: "事件")
        case .person: String(localized: "人物")
        case .architecture: String(localized: "建筑与遗址")
        case .military: String(localized: "战争与军事")
        case .aviation: String(localized: "航空与交通")
        case .geology: String(localized: "地质与自然")
        }
    }

    var symbol: String {
        switch self {
        case .event: "flag.fill"
        case .person: "person.fill"
        case .architecture: "building.columns.fill"
        case .military: "shield.fill"
        case .aviation: "airplane"
        case .geology: "mountain.2.fill"
        }
    }

    var uiColor: UIColor {
        switch self {
        case .event: .systemOrange
        case .person: .systemPurple
        case .architecture: .systemBrown
        case .military: .systemRed
        case .aviation: .systemBlue
        case .geology: .systemGreen
        }
    }

    var color: Color { Color(uiColor: uiColor) }
}

struct Story: Identifiable, Hashable {
    /// Unique across packs: "<city>/<key>".
    var id: String { "\(city)/\(key)" }
    let key: String
    let city: String
    /// "CN", "US", "JP"; empty when the pack doesn't say.
    let country: String
    let titleZh: String
    let titleEn: String
    let summaryZh: String
    let summaryEn: String
    let whyZh: String
    let year: Int?
    let yearLabel: String
    let era: Era?
    let categories: [StoryCategory]
    let score: Double
    let latitude: Double
    let longitude: Double
    let coordKind: String
    let source: String
    let url: URL?
    let urlAlt: URL?
    let license: String
    let attribution: String
    let isAI: Bool
    let whyEn: String
    /// Some of the English is an AI translation of the Chinese.
    let isEnglishAI: Bool

    var coordinate: CLLocationCoordinate2D { .init(latitude: latitude, longitude: longitude) }
    var location: CLLocation { CLLocation(latitude: latitude, longitude: longitude) }
    var primaryCategory: StoryCategory { categories.first ?? .architecture }

    /// Title, summary and “why” in the app's language; Chinese where the pack has no English.
    var displayTitle: String {
        guard AppLanguage.isEnglish, !titleEn.isEmpty else { return titleZh }
        return hasGenericEnglishTitle ? "\(titleEn) (\(titleZh))" : titleEn
    }

    /// True when the English title is only the kind of place (“Stele”, “Wayside
    /// shrine”), because the map data names it in Chinese or Japanese only.
    var hasGenericEnglishTitle: Bool {
        guard source != "wikipedia", !titleEn.isEmpty, titleEn != titleZh,
              !titleEn.dropFirst().contains(where: \.isUppercase) else { return false }
        let kind = titleEn.lowercased(), text = summaryEn.lowercased()
        return kind == "ruins" || ["a ", "an "].contains { p in
            text.hasPrefix(p + kind + ".") || text.hasPrefix(p + kind + ",")
        }
    }
    var displaySummary: String { AppLanguage.isEnglish && !summaryEn.isEmpty ? summaryEn : summaryZh }
    /// No Chinese fallback: this line is an extra, and older packs have no English for it.
    var displayWhy: String { AppLanguage.isEnglish ? whyEn : whyZh }

    /// The article to open first: in English, the English one when there is one.
    var primaryURL: URL? { AppLanguage.isEnglish ? urlAlt ?? url : url }
    var secondaryURL: URL? { AppLanguage.isEnglish ? (urlAlt == nil ? nil : url) : urlAlt }

    /// “1906 年” style label for cards.
    var whenText: String {
        if AppLanguage.isEnglish { return whenTextEn }
        if !yearLabel.isEmpty { return yearLabel }
        if let year { return year < 0 ? "公元前 \(-year) 年" : "\(year) 年" }
        return period?.title ?? ""
    }

    /// Year labels are Chinese text, so English builds its own from the year,
    /// keeping a range, a decade or “about” where the label has one.
    private var whenTextEn: String {
        if let m = yearLabel.firstMatch(of: /^(\d{4}) ?年列入名录$/) { return "Listed \(m.1)" }
        guard let year else { return period.map { $0 == .unknown ? "" : $0.title } ?? "" }
        if year < 0 { return "\(-year) BC" }
        let about = yearLabel.hasPrefix("约") ? "c. " : ""
        if let m = yearLabel.firstMatch(of: /(\d{4})(s?)[–~～-](\d{4})/), Int(m.1) == year {
            return "\(about)\(m.1)\(m.2)–\(m.3)"
        }
        if let m = yearLabel.firstMatch(of: /(\d{3}0) ?年代/), Int(m.1) == year { return "\(about)\(m.1)s" }
        return "\(about)\(year)"
    }

    /// Source credit and license; the packs store them in Chinese.
    var displayAttribution: String {
        guard AppLanguage.isEnglish else { return attribution }
        switch source {
        case "wikipedia":
            let how = attribution.hasPrefix("摘要据") ? "Summary adapted from" : "Excerpt from"
            return "\(how) Wikipedia, licensed under CC BY-SA 4.0; structured data from Wikidata (CC0)"
        case "wenbao":
            return "Government-published heritage list, compiled from Wikipedia's lists (CC BY-SA 4.0)"
        case "osm": return "© OpenStreetMap contributors"
        default: return attribution
        }
    }
    var displayLicense: String {
        guard AppLanguage.isEnglish else { return license }
        switch source {
        case "nrhp": return "U.S. federal government data (generally public domain, to be confirmed)"
        case "wenbao": return "Government-published list of protected heritage sites"
        default: return license
        }
    }

    var usesCenturies: Bool { Period.usesCenturies(city: city, country: country) }

    /// 中国城市：用中国分期；其他城市：按关键年份落到世纪。
    var period: Period? {
        guard usesCenturies else { return era.flatMap { Period(rawValue: $0.rawValue) } }
        // “ancient” ends in 1368, so it is before 1800 even without a year.
        guard let year else { return era == .ancient ? .before1800 : nil }
        switch year {
        case ..<1800: return .before1800
        case ..<1900: return .c19
        case ..<2000: return .c20
        default: return .c21
        }
    }

    var sourceName: String {
        switch source {
        case "wikipedia": String(localized: "维基百科")
        case "nrhp": String(localized: "美国国家史迹名录")
        case "wenbao": String(localized: "文物保护单位名录")
        case "osm": "OpenStreetMap"
        default: source
        }
    }
}

/// A story placed relative to where the user is (or the point they picked).
struct NearbyStory: Identifiable, Hashable {
    let story: Story
    let distance: CLLocationDistance
    let bearing: Double
    let rank: Double
    var id: String { story.id }
}

struct StoryFilter: Equatable {
    /// Empty set means “all”.
    var periods: Set<Period> = []
    var categories: Set<StoryCategory> = []

    var isActive: Bool { !periods.isEmpty || !categories.isEmpty }

    func matches(_ s: Story) -> Bool {
        // Only the periods of the story's own scheme apply (Chinese periods in
        // China, centuries elsewhere), so a choice made in one city
        // does not empty the list in another.
        // “年代不详” applies in both schemes.
        let relevant = periods.filter { $0 == .unknown || $0.isCentury == s.usesCenturies }
        if !relevant.isEmpty, !relevant.contains(s.period ?? .unknown) { return false }
        if !categories.isEmpty, categories.isDisjoint(with: s.categories) { return false }
        return true
    }
}
