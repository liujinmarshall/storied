import SwiftUI

@main
struct HistoryNearbyApp: App {
    @State private var model = AppModel()
    @Environment(\.scenePhase) private var phase

    init() { Analytics.start() }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .task {
                    model.location.start()
                    model.refresh()
                    await model.packs.checkForUpdates()
                }
                .onChange(of: model.location.location) { _, _ in
                    if model.browseCenter == nil { model.refresh() }
                }
                .onChange(of: phase, initial: true) { _, p in
                    if p == .active {
                        model.location.start()
                        model.appBecameActive()
                    } else if p == .background {
                        model.location.stop()
                        model.appWentToBackground()
                    }
                }
        }
    }
}
