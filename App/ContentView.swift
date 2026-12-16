import SwiftUI

struct ContentView: View {
    @ObservedObject var viewModel: SpamShieldViewModel

    var body: some View {
        TabView {
            RulesView(viewModel: viewModel)
                .tabItem {
                    Label("Đầu số chặn", systemImage: "shield.lefthalf.filled")
                }

            WhitelistAndTestView(viewModel: viewModel)
                .tabItem {
                    Label("Kiểm tra & Ngoại lệ", systemImage: "checkmark.shield")
                }

            SettingsView(viewModel: viewModel)
                .tabItem {
                    Label("Kênh & Cài đặt", systemImage: "gearshape.2")
                }
        }
    }
}
