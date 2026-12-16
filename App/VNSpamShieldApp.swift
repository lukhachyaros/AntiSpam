import SwiftUI

@main
struct VNSpamShieldApp: App {
    @StateObject private var viewModel = SpamShieldViewModel()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            ContentView(viewModel: viewModel)
                .onChange(of: scenePhase) { newPhase in
                    if newPhase == .active {
                        viewModel.refreshExtensionStatuses()
                    }
                }
        }
    }
}
