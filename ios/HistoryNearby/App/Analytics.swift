import Foundation
import TelemetryDeck

/// Anonymous usage statistics (TelemetryDeck). Only event names, city names and
/// coarse buckets are sent: never coordinates, and no user id beyond the SDK's
/// own hashed, anonymous one. The user can turn it off in the packs tab.
@MainActor
enum Analytics {
    /// Marshall: replace this with the App ID from dashboard.telemetrydeck.com.
    /// While it is the placeholder, nothing is initialized and nothing is sent.
    static let appID = "YOUR-TELEMETRYDECK-APP-ID"
    static let enabledKey = "analyticsEnabled"

    private static let placeholder = "YOUR-TELEMETRYDECK-APP-ID"
    private static var config: TelemetryDeck.Config?
    private static var shutdown: Task<Void, Never>?

    /// On unless the user turned it off.
    static var isEnabled: Bool {
        get { UserDefaults.standard.object(forKey: enabledKey) as? Bool ?? true }
        set {
            UserDefaults.standard.set(newValue, forKey: enabledKey)
            if newValue { start() } else { stop() }
        }
    }

    /// Starts the SDK, once, if statistics are on. Debug builds are in the SDK's test mode.
    static func start() {
        guard config == nil, isEnabled, appID != placeholder else { return }
        shutdown?.cancel()
        let c = TelemetryDeck.Config(appID: appID)
        config = c
        TelemetryDeck.initialize(config: c)
    }

    /// Nothing new is recorded from here on, the SDK's own session signals
    /// included. Shutting it down drops signals still waiting in memory; that
    /// comes a second later because the SDK calls itself 0.5 s after it starts.
    private static func stop() {
        config?.analyticsDisabled = true
        config = nil
        shutdown?.cancel()
        shutdown = Task {
            do { try await Task.sleep(for: .seconds(1)) } catch { return }
            TelemetryDeck.terminate()
        }
    }

    static func send(_ name: String, _ params: [String: String] = [:]) {
        start()
        guard config != nil, isEnabled else { return }
        TelemetryDeck.signal(name, parameters: params)
    }
}
