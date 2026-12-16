import SwiftUI
import UIKit

struct SettingsView: View {
    @ObservedObject var viewModel: SpamShieldViewModel

    @State private var showImportSheet: Bool = false
    @State private var importText: String = ""
    @State private var importError: String?
    @State private var importSuccessMessage: String?

    @State private var copiedJSONToast: Bool = false
    @State private var copyFeedbackTask: Task<Void, Never>?

    @State private var copiedLogsToast: Bool = false
    @State private var copyLogsTask: Task<Void, Never>?

    private static let standardShardLimits: [Int] = [250_000, 460_000, 685_000, 1_000_000]

    private var maxEntriesBinding: Binding<Int> {
        Binding(
            get: { viewModel.snapshot.maxEntriesPerShard },
            set: { newValue in
                if newValue != viewModel.snapshot.maxEntriesPerShard {
                    viewModel.updateMaxEntriesPerShard(newValue)
                }
            }
        )
    }

    var body: some View {
        NavigationStack {
            List {
                channelsSection
                safeModeSection
                backupSection
                diagnosticsSection
                quickGuideSection
            }
            .listStyle(.insetGrouped)
            .navigationTitle("Kênh & Cài đặt")
            .sheet(isPresented: $showImportSheet) {
                ImportJSONSheet(
                    jsonText: $importText,
                    errorMessage: $importError,
                    onImport: {
                        if let error = viewModel.importJSONString(importText) {
                            importError = error
                            return false
                        }
                        importSuccessMessage = "Đã nhập cấu hình JSON (phiên bản #\(viewModel.snapshot.revision)). Hãy bấm \"Đồng bộ vào iPhone ngay\" ở tab Đầu số chặn."
                        return true
                    }
                )
            }
        }
    }

    // MARK: - Section 1: 6 CallKit Channels

    private var channelsSection: some View {
        let summary = viewModel.partitionSummary
        let plansByShard = Dictionary(uniqueKeysWithValues: summary.shards.map { ($0.shardIndex, $0) })

        return Section {
            Button {
                viewModel.openSystemCallBlockingSettings()
            } label: {
                Label("Mở Cài đặt Chặn cuộc gọi & ID", systemImage: "gearshape")
            }

            Button {
                viewModel.refreshExtensionStatuses()
            } label: {
                Label("Làm mới trạng thái", systemImage: "arrow.clockwise")
            }

            if viewModel.shardStatuses.isEmpty {
                Text("Không tìm thấy Kênh CallKit nào trong gói ứng dụng.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            } else {
                ForEach(viewModel.shardStatuses) { shard in
                    channelRow(shard: shard, plan: plansByShard[shard.shardIndex])
                }
            }
        } header: {
            HStack {
                Text("Trạng thái \(viewModel.totalShards) Kênh CallKit trên iPhone")
                Spacer()
                Text("\(viewModel.enabledChannelsCount)/\(viewModel.totalShards) bật")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(viewModel.enabledChannelsCount == viewModel.totalShards ? Color.green : Color.orange)
            }
        } footer: {
            Text("Tổng dung lượng đang cấp phát: \(formatVNNumber(summary.totalAssignedEntries)) / \(formatVNNumber(summary.totalCapacity)) số.")
        }
    }

    private func channelRow(shard: ShardSyncStatus, plan: ShardPlan?) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .center) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Kênh \(shard.shardIndex + 1)")
                        .font(.headline)

                    let countText = formatVNNumber(plan?.entryCount ?? 0)
                    let rangeCount = plan?.ranges.count ?? 0
                    Text("\(countText) số · \(rangeCount) dãy")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }

                Spacer()

                if shard.isReloading {
                    HStack(spacing: 6) {
                        ProgressView()
                            .controlSize(.small)
                        Text("Đang nạp")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                } else {
                    channelStateBadge(shard.enabledState)
                }
            }

            if case .error(let stateError) = shard.enabledState, !stateError.isEmpty {
                Text("Trạng thái lỗi: \(stateError)")
                    .font(.caption2)
                    .foregroundStyle(.red)
            }

            if let reloadError = shard.lastReloadError, !reloadError.isEmpty {
                Text("Lỗi nạp CallKit: \(reloadError)")
                    .font(.caption2)
                    .foregroundStyle(.red)
            }
        }
        .padding(.vertical, 3)
    }

    @ViewBuilder
    private func channelStateBadge(_ state: ExtensionEnabledState) -> some View {
        switch state {
        case .enabled:
            badgePill(title: "Đã bật", color: .green)
        case .disabled:
            badgePill(title: "Đang tắt", color: .orange)
        case .unknown:
            badgePill(title: "Chưa rõ", color: .gray)
        case .error:
            badgePill(title: "Lỗi", color: .red)
        }
    }

    private func badgePill(title: String, color: Color) -> some View {
        Text(title)
            .font(.caption.weight(.semibold))
            .padding(.horizontal, 10)
            .padding(.vertical, 4)
            .background(color.opacity(0.15))
            .foregroundStyle(color)
            .clipShape(Capsule())
    }

    // MARK: - Section 2: Safe Mode Cap

    private var safeModeSection: some View {
        Section {
            Picker("Giới hạn tối đa mỗi kênh", selection: maxEntriesBinding) {
                Text("250.000 / kênh (Siêu nhẹ RAM)").tag(250_000)
                Text("460.000 / kênh (Mặc định iOS 27 — đủ 4,1M / 9 kênh)").tag(460_000)
                Text("685.000 / kênh (Đủ 4,1M / 6 kênh)").tag(685_000)
                Text("1.000.000 / kênh (Mở rộng)").tag(1_000_000)

                if !Self.standardShardLimits.contains(viewModel.snapshot.maxEntriesPerShard) {
                    Text("Tùy chỉnh (\(formatVNNumber(viewModel.snapshot.maxEntriesPerShard)) / kênh)")
                        .tag(viewModel.snapshot.maxEntriesPerShard)
                }
            }
            .pickerStyle(.inline)
            .labelsHidden()

            if viewModel.partitionSummary.overflowEntries > 0 {
                Label(
                    "Đang tràn \(formatVNNumber(viewModel.partitionSummary.overflowEntries)) số so với giới hạn hiện tại.",
                    systemImage: "exclamationmark.triangle.fill"
                )
                .font(.caption)
                .foregroundStyle(.orange)
            }
        } header: {
            Text("Giới hạn an toàn mỗi Kênh (Safe Mode)")
        } footer: {
            Text("Extension CallKit của iOS bị giới hạn RAM nghiêm ngặt (~15–24 MB). Mức 460.000/kênh (tổng 4.140.000 trên 9 kênh) giữ RAM mỗi kênh < 10 MB; giảm xuống 250.000 nếu muốn nhẹ hơn nữa.")
        }
    }

    // MARK: - Section 3: JSON Backup / Export / Import

    private var backupSection: some View {
        Section {
            ShareLink(
                item: viewModel.exportJSONString(),
                preview: SharePreview("default_rules.json")
            ) {
                Label("Xuất file JSON (default_rules.json)", systemImage: "square.and.arrow.up")
            }

            Button {
                copyConfigurationJSON()
            } label: {
                HStack {
                    Label(
                        copiedJSONToast ? "Đã sao chép!" : "Sao chép JSON cấu hình",
                        systemImage: copiedJSONToast ? "checkmark.circle.fill" : "doc.on.doc"
                    )
                    .foregroundStyle(copiedJSONToast ? Color.green : Color.accentColor)

                    Spacer()

                    if copiedJSONToast {
                        Text("Sẵn sàng dán")
                            .font(.caption)
                            .foregroundStyle(Color.green)
                    }
                }
            }

            Button {
                importText = ""
                importError = nil
                importSuccessMessage = nil
                showImportSheet = true
            } label: {
                Label("Nhập cấu hình từ JSON", systemImage: "square.and.arrow.down")
            }

            if let importSuccessMessage {
                Label(importSuccessMessage, systemImage: "checkmark.seal.fill")
                    .font(.caption)
                    .foregroundStyle(.green)
            }
        } header: {
            Text("Sao lưu, Xuất & Nhập cấu hình JSON")
        } footer: {
            Text("Dùng để sao lưu danh sách đầu số/ngoại lệ hoặc dán vào Config/default_rules.json (hoặc GitHub Actions) khi build lại .ipa.")
        }
    }

    // MARK: - Section 4: Sync Diagnostics

    private var diagnosticsSection: some View {
        Section {
            if viewModel.diagnosticLogs.isEmpty {
                Text("Chưa có nhật ký đồng bộ nào.")
                    .font(.system(.caption, design: .monospaced))
                    .foregroundStyle(.secondary)
                    .padding(.vertical, 4)
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 6) {
                        ForEach(Array(viewModel.diagnosticLogs.enumerated()), id: \.offset) { _, line in
                            Text(line)
                                .font(.system(.caption2, design: .monospaced))
                                .foregroundStyle(.primary)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .textSelection(.enabled)
                        }
                    }
                    .padding(.vertical, 4)
                }
                .frame(minHeight: 110, maxHeight: 220)

                Button {
                    copyDiagnosticsLogs()
                } label: {
                    Label(
                        copiedLogsToast ? "Đã sao chép nhật ký!" : "Sao chép nhật ký đồng bộ",
                        systemImage: copiedLogsToast ? "checkmark.circle.fill" : "doc.on.clipboard"
                    )
                    .font(.footnote)
                    .foregroundStyle(copiedLogsToast ? Color.green : Color.accentColor)
                }
            }
        } header: {
            HStack {
                Text("Nhật ký đồng bộ")
                Spacer()
                if let lastDate = viewModel.lastSyncDate {
                    Text(Self.shortTimeFormatter.string(from: lastDate))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }
        }
    }

    // MARK: - Section 5: Quick Guide & 7-Day Refresh

    private var quickGuideSection: some View {
        Section {
            guideRow(
                number: "1",
                title: "Bật đủ Kênh 1–\(viewModel.totalShards) trên iPhone",
                detail: "Vào Cài đặt → Ứng dụng → Điện thoại → Chặn cuộc gọi & ID và gạt bật đủ tất cả Kênh 1 đến Kênh \(viewModel.totalShards) dưới mục VNSpamShield."
            )
            guideRow(
                number: "2",
                title: "Cài Sideloadly Free Apple ID không tách Extension",
                detail: "Trong Sideloadly Advanced Options, tuyệt đối KHÔNG tích \"Remove App Extensions / PlugIns\" để giữ nguyên \(viewModel.totalShards) kênh (tổng \(viewModel.totalShards + 1) App IDs trong giới hạn 10 App IDs/tuần)."
            )
            guideRow(
                number: "3",
                title: "Gia hạn mỗi 7 ngày để không mất tác dụng chặn",
                detail: "Bật Sideloadly Wi-Fi Auto-Refresh trên Windows hoặc cài lại mỗi 7 ngày. Nếu Free Apple ID chặn đồng bộ trực tiếp trong app, hãy sao chép JSON cấu hình để build lại .ipa qua GitHub Actions."
            )
        } header: {
            Text("Hướng dẫn nhanh & Gia hạn 7 ngày (Free Apple ID)")
        }
    }

    private func guideRow(number: String, title: String, detail: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Text(number)
                .font(.caption.weight(.bold))
                .frame(width: 22, height: 22)
                .background(Color.accentColor.opacity(0.14))
                .foregroundStyle(Color.accentColor)
                .clipShape(Circle())

            VStack(alignment: .leading, spacing: 3) {
                Text(title)
                    .font(.subheadline.weight(.semibold))
                Text(detail)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 3)
    }

    // MARK: - Actions & Formatters

    private func copyConfigurationJSON() {
        UIPasteboard.general.string = viewModel.exportJSONString()
        copiedJSONToast = true
        copyFeedbackTask?.cancel()
        copyFeedbackTask = Task { @MainActor in
            try? await Task.sleep(nanoseconds: 2_500_000_000)
            if !Task.isCancelled {
                copiedJSONToast = false
            }
        }
    }

    private func copyDiagnosticsLogs() {
        UIPasteboard.general.string = viewModel.diagnosticLogs.joined(separator: "\n")
        copiedLogsToast = true
        copyLogsTask?.cancel()
        copyLogsTask = Task { @MainActor in
            try? await Task.sleep(nanoseconds: 2_500_000_000)
            if !Task.isCancelled {
                copiedLogsToast = false
            }
        }
    }

    private func formatVNNumber(_ value: Int) -> String {
        Self.numberFormatter.string(from: NSNumber(value: value)) ?? "\(value)"
    }

    private func formatVNNumber(_ value: Int64) -> String {
        Self.numberFormatter.string(from: NSNumber(value: value)) ?? "\(value)"
    }

    private static let numberFormatter: NumberFormatter = {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.locale = Locale(identifier: "vi_VN")
        formatter.groupingSeparator = "."
        formatter.usesGroupingSeparator = true
        return formatter
    }()

    private static let shortTimeFormatter: DateFormatter = {
        let formatter = DateFormatter()
        formatter.dateStyle = .none
        formatter.timeStyle = .medium
        return formatter
    }()
}

private struct ImportJSONSheet: View {
    @Environment(\.dismiss) private var dismiss

    @Binding var jsonText: String
    @Binding var errorMessage: String?

    let onImport: () -> Bool

    private var trimmedJSON: String {
        jsonText.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 12) {
                HStack {
                    Text("Dán nội dung file JSON cấu hình (schemaVersion, rules, whitelist...)")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Button {
                        if let pasted = UIPasteboard.general.string {
                            jsonText = pasted
                        }
                    } label: {
                        Label("Dán", systemImage: "doc.on.clipboard")
                            .font(.caption.weight(.semibold))
                    }
                    .buttonStyle(.bordered)
                }

                TextEditor(text: $jsonText)
                    .font(.system(.caption, design: .monospaced))
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .padding(8)
                    .background(Color(uiColor: .secondarySystemGroupedBackground))
                    .overlay(
                        RoundedRectangle(cornerRadius: 10, style: .continuous)
                            .stroke(Color.secondary.opacity(0.25), lineWidth: 1)
                    )
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))

                if let errorMessage {
                    HStack(alignment: .top, spacing: 8) {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .foregroundStyle(.red)
                        Text(errorMessage)
                            .font(.footnote)
                            .foregroundStyle(.red)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .padding(10)
                    .background(Color.red.opacity(0.10))
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                }
            }
            .padding()
            .background(Color(uiColor: .systemGroupedBackground))
            .navigationTitle("Nhập cấu hình từ JSON")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Hủy") {
                        dismiss()
                    }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Áp dụng") {
                        if onImport() {
                            dismiss()
                        }
                    }
                    .disabled(trimmedJSON.isEmpty)
                }
            }
            .onChange(of: jsonText) { _ in
                errorMessage = nil
            }
        }
    }
}
