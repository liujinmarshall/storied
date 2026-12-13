import Foundation

/// The language the app is showing: Chinese or English, following iOS
/// (Settings → the app → Language).
enum AppLanguage {
    static let isEnglish = Bundle.main.preferredLocalizations.first?.hasPrefix("en") ?? false
}
