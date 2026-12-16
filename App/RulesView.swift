import SwiftUI
import UIKit

private let vnCountFormatter: NumberFormatter = {
    let formatter = NumberFormatter()
    formatter.numberStyle = .decimal
    formatter.locale = Locale(identifier: "vi_VN")
    formatter.groupingSeparator = "."
    formatter.usesGroupingSeparator = true
    return formatter
}()

private let vnShortDateFormatter: DateFormatter = {
    let formatter = DateFormatter()
    formatter.locale = Locale(identifier: "vi_VN")
    formatter.dateFormat = "HH:mm:ss dd/MM"
    return formatter
}()

private func formatVNNumber(_ value: Int64) -> String {
    vnCountFormatter.string(from: NSNumber(value: value)) ?? "\(value)"
}

private func formatVNNumber(_ value: Int) -> String {
    formatVNNumber(Int64(value))
}

struct RulesView: View {
    @ObservedObject var viewModel: SpamShieldViewModel

    @State private var showingAddSheet = false
    @State private var showingBulkSheet = false
    @State private var showingPresetsSheet = false

    var body: some View {
        let summary = viewModel.partitionSummary

        NavigationStack {
            List {
                Section {
                    HeroStatusCard(
                        viewModel: viewModel,
                        summary: summary
                    )
                    .listRowInsets(EdgeInsets(top: 8, leading: 0, bottom: 6, trailing: 0))
                    .listRowBackground(Color.clear)
                    .listRowSeparator(.hidden)
                }

                Section {
                    QuickActionBar(
                        onAdd: { showingAddSheet = true },
                        onBulkAdd: { showingBulkSheet = true },
                        onPresets: { showingPresetsSheet = true }
                    )
                    .listRowInsets(EdgeInsets(top: 2, leading: 0, bottom: 4, trailing: 0))
                    .listRowBackground(Color.clear)
                    .listRowSeparator(.hidden)
                }

                Section {
                    if viewModel.snapshot.rules.isEmpty {
                        EmptyRulesCard(
                            onAdd: { showingAddSheet = true },
                            onPresets: { showingPresetsSheet = true }
                        )
                    } else {
                        ForEach(viewModel.snapshot.rules) { rule in
                            PrefixRuleRow(
                                rule: rule,
                                onToggle: { viewModel.toggleRule(rule.id) }
                            )
                            .swipeActions(edge: .trailing, allowsFullSwipe: true) {
                                Button(role: .destructive) {
                                    viewModel.deleteRule(rule.id)
                                } label: {
                                    Label("Xóa", systemImage: "trash")
                                }
                            }
                        }
                    }
                } header: {
                    HStack {
                        Text("Danh sách đầu số chặn (\(viewModel.snapshot.rules.count))")
                        Spacer()
                        if viewModel.hasUnsyncedChanges {
                            Text("Chưa đồng bộ")
                                .font(.caption2.weight(.semibold))
                                .foregroundStyle(.orange)
                                .textCase(nil)
                        }
                    }
                } footer: {
                    if !viewModel.snapshot.rules.isEmpty {
                        Text("Vuốt sang trái trên đầu số để xóa. Nhấn \"Đồng bộ vào iPhone ngay\" sau khi chỉnh sửa.")
                    }
                }
            }
            .listStyle(.insetGrouped)
            .navigationTitle("VNSpamShield")
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button {
                        viewModel.refreshExtensionStatuses()
                    } label: {
                        Image(systemName: "arrow.clockwise")
                    }
                    .accessibilityLabel("Làm mới trạng thái kênh")
                }
            }
            .sheet(isPresented: $showingAddSheet) {
                AddRuleSheet(viewModel: viewModel)
            }
            .sheet(isPresented: $showingBulkSheet) {
                BulkAddSheet(viewModel: viewModel)
            }
            .sheet(isPresented: $showingPresetsSheet) {
                PresetsSheet(viewModel: viewModel)
            }
        }
    }
}

// MARK: - Hero Status Card

private struct HeroStatusCard: View {
    @ObservedObject var viewModel: SpamShieldViewModel
    let summary: PartitionSummary

    @State private var copiedJSON = false

    private var capacityProgress: Double {
        let total = Double(max(summary.totalCapacity, 1))
        return min(Double(summary.totalAssignedEntries), total)
    }

    private var capacityTotal: Double {
        Double(max(summary.totalCapacity, 1))
    }

    private var capacityTint: Color {
        if summary.overflowEntries > 0 {
            return .red
        }
        let ratio = capacityProgress / capacityTotal
        if ratio >= 0.85 {
            return .orange
        }
        return .accentColor
    }

    private var channelStatusColor: Color {
        if viewModel.enabledChannelsCount == 0 {
            return .red
        }
        if viewModel.enabledChannelsCount < viewModel.totalShards {
            return .orange
        }
        return .green
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .top, spacing: 12) {
                ZStack {
                    RoundedRectangle(cornerRadius: 12, style: .continuous)
                        .fill(
                            LinearGradient(
                                colors: [Color.accentColor, Color.indigo],
                                startPoint: .topLeading,
                                endPoint: .bottomTrailing
                            )
                        )
                    Image(systemName: "shield.lefthalf.filled")
                        .font(.title3.weight(.semibold))
                        .foregroundStyle(.white)
                }
                .frame(width: 44, height: 44)

                VStack(alignment: .leading, spacing: 2) {
                    Text("Tổng số đang chặn")
                        .font(.caption.weight(.medium))
                        .foregroundStyle(.secondary)
                    Text("\(formatVNNumber(summary.totalAssignedEntries)) số")
                        .font(.title2.weight(.bold))
                        .monospacedDigit()
                }

                Spacer(minLength: 8)

                HStack(spacing: 6) {
                    Circle()
                        .fill(channelStatusColor)
                        .frame(width: 8, height: 8)
                    Text("Kênh bật: \(viewModel.enabledChannelsCount) / \(viewModel.totalShards)")
                        .font(.caption.weight(.semibold))
                        .monospacedDigit()
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
                .background(channelStatusColor.opacity(0.12), in: Capsule())
                .foregroundStyle(channelStatusColor)
            }

            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text("Dung lượng \(viewModel.totalShards) kênh CallKit")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Text("\(formatVNNumber(summary.totalAssignedEntries)) / \(formatVNNumber(summary.totalCapacity))")
                        .font(.caption.weight(.semibold))
                        .monospacedDigit()
                        .foregroundStyle(summary.overflowEntries > 0 ? Color.red : Color.primary)
                }

                ProgressView(value: capacityProgress, total: capacityTotal)
                    .tint(capacityTint)
                    .scaleEffect(x: 1, y: 1.4, anchor: .center)

                if summary.appliedWhitelistCount > 0 {
                    Text("Đã tự động trừ \(formatVNNumber(summary.appliedWhitelistCount)) số ngoại lệ khỏi dãy chặn.")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }

            if summary.overflowEntries > 0 {
                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: "exclamationmark.triangle.fill")
                        .foregroundStyle(.red)
                    Text("Vượt giới hạn! Còn \(formatVNNumber(summary.overflowEntries)) số bị tràn chưa được gán vào \(viewModel.totalShards) kênh.")
                        .font(.caption.weight(.medium))
                        .foregroundStyle(.red)
                }
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.red.opacity(0.1), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
            }

            if viewModel.enabledChannelsCount == 0 {
                Button {
                    viewModel.openSystemCallBlockingSettings()
                } label: {
                    HStack(spacing: 10) {
                        Image(systemName: "exclamationmark.shield.fill")
                            .font(.body.weight(.semibold))
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Mở Cài đặt iPhone để bật Kênh chặn")
                                .font(.subheadline.weight(.semibold))
                            Text("Điện thoại → Chặn cuộc gọi & ID → bật \(viewModel.totalShards) kênh VNSpamShield")
                                .font(.caption2)
                                .opacity(0.92)
                        }
                        Spacer()
                        Image(systemName: "chevron.right")
                            .font(.caption.weight(.bold))
                    }
                    .foregroundStyle(.white)
                    .padding(12)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(
                        LinearGradient(
                            colors: [Color.orange, Color(red: 0.90, green: 0.42, blue: 0.05)],
                            startPoint: .leading,
                            endPoint: .trailing
                        ),
                        in: RoundedRectangle(cornerRadius: 12, style: .continuous)
                    )
                    .contentShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                }
                .buttonStyle(.plain)
            }

            Button {
                viewModel.syncAllExtensions()
            } label: {
                HStack(spacing: 10) {
                    if viewModel.isSyncing {
                        ProgressView()
                            .tint(.white)
                        Text(viewModel.syncProgressText.isEmpty ? "Đang đồng bộ..." : viewModel.syncProgressText)
                            .font(.subheadline.weight(.semibold))
                            .lineLimit(1)
                    } else {
                        Image(systemName: "arrow.triangle.2.circlepath.circle.fill")
                            .font(.body.weight(.semibold))
                        Text("Đồng bộ vào iPhone ngay")
                            .font(.subheadline.weight(.semibold))
                    }
                }
                .foregroundStyle(.white)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 13)
                .background(
                    viewModel.isSyncing ? Color.accentColor.opacity(0.65) : Color.accentColor,
                    in: RoundedRectangle(cornerRadius: 12, style: .continuous)
                )
                .contentShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
            .buttonStyle(.plain)
            .disabled(viewModel.isSyncing)

            syncChannelStatusView
        }
        .padding(16)
        .background(Color(uiColor: .secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .strokeBorder(Color.primary.opacity(0.06), lineWidth: 1)
        )
    }

    @ViewBuilder
    private var syncChannelStatusView: some View {
        switch viewModel.lastSyncChannel {
        case .none:
            if viewModel.hasUnsyncedChanges {
                HStack(spacing: 6) {
                    Image(systemName: "clock.badge.exclamationmark")
                        .foregroundStyle(.orange)
                    Text("Danh sách có thay đổi mới chưa đồng bộ.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            } else {
                EmptyView()
            }

        case .appGroup:
            syncSuccessBadge(text: "Đã đồng bộ qua App Group")

        case .localBridge(let acked, let enabled):
            syncSuccessBadge(text: "Đã đồng bộ trực tiếp (\(acked)/\(enabled) kênh)")

        case .bundledFallbackOnly:
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: "exclamationmark.triangle.fill")
                        .foregroundStyle(.orange)
                    VStack(alignment: .leading, spacing: 4) {
                        Text("iOS Free Apple ID chặn đồng bộ trực tiếp")
                            .font(.caption.weight(.bold))
                            .foregroundStyle(.primary)
                        Text("Sandbox của Free Apple ID ngăn app gửi cấu hình trực tiếp sang Extension. Các kênh đang dùng cấu hình nhúng sẵn trong file .ipa. Để áp dụng danh sách mới ngay, hãy sao chép JSON bên dưới và dán vào GitHub Config/default_rules.json hoặc chạy GitHub Actions workflow_dispatch.")
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }

                Button {
                    UIPasteboard.general.string = viewModel.exportJSONString()
                    copiedJSON = true
                    DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) {
                        copiedJSON = false
                    }
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: copiedJSON ? "checkmark.circle.fill" : "doc.on.doc")
                        Text(copiedJSON ? "Đã sao chép cấu hình JSON!" : "Sao chép cấu hình JSON")
                            .font(.caption.weight(.semibold))
                    }
                    .foregroundStyle(copiedJSON ? Color.green : Color.orange)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 8)
                    .frame(maxWidth: .infinity)
                    .background(
                        (copiedJSON ? Color.green : Color.orange).opacity(0.14),
                        in: RoundedRectangle(cornerRadius: 10, style: .continuous)
                    )
                    .contentShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                }
                .buttonStyle(.plain)
            }
            .padding(12)
            .background(Color.orange.opacity(0.1), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .strokeBorder(Color.orange.opacity(0.28), lineWidth: 1)
            )
        }
    }

    private func syncSuccessBadge(text: String) -> some View {
        HStack(spacing: 8) {
            Image(systemName: "checkmark.circle.fill")
                .foregroundStyle(.green)
            Text(text)
                .font(.caption.weight(.semibold))
                .foregroundStyle(.green)
            Spacer()
            if let syncDate = viewModel.lastSyncDate {
                Text(vnShortDateFormatter.string(from: syncDate))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .monospacedDigit()
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(Color.green.opacity(0.12), in: Capsule())
    }
}

// MARK: - Quick Action Bar

private struct QuickActionBar: View {
    let onAdd: () -> Void
    let onBulkAdd: () -> Void
    let onPresets: () -> Void

    var body: some View {
        HStack(spacing: 10) {
            QuickActionButton(
                title: "+ Thêm đầu số",
                systemImage: "plus.circle.fill",
                tint: .accentColor,
                action: onAdd
            )

            QuickActionButton(
                title: "Nhập hàng loạt",
                systemImage: "text.badge.plus",
                tint: .indigo,
                action: onBulkAdd
            )

            QuickActionButton(
                title: "Gợi ý đầu số VN",
                systemImage: "sparkles",
                tint: .orange,
                action: onPresets
            )
        }
    }
}

private struct QuickActionButton: View {
    let title: String
    let systemImage: String
    let tint: Color
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            VStack(spacing: 6) {
                Image(systemName: systemImage)
                    .font(.title3)
                    .foregroundStyle(tint)
                Text(title)
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.primary)
                    .multilineTextAlignment(.center)
                    .lineLimit(2)
                    .minimumScaleFactor(0.85)
            }
            .frame(maxWidth: .infinity, minHeight: 68)
            .padding(.horizontal, 6)
            .padding(.vertical, 8)
            .background(Color(uiColor: .secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .strokeBorder(Color.primary.opacity(0.06), lineWidth: 1)
            )
            .contentShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        }
        .buttonStyle(.plain)
    }
}

// MARK: - Rules List Rows

private struct PrefixRuleRow: View {
    let rule: PrefixRule
    let onToggle: () -> Void

    var body: some View {
        let parsed = VNPhoneParser.parseRule(rule)
        let badgeText = parsed.isValid && !parsed.normalizedPrefix.isEmpty ? parsed.normalizedPrefix : rule.rawInput

        HStack(alignment: .center, spacing: 12) {
            VStack(alignment: .leading, spacing: 5) {
                HStack(spacing: 8) {
                    Text(badgeText)
                        .font(.system(.subheadline, design: .monospaced).weight(.bold))
                        .padding(.horizontal, 9)
                        .padding(.vertical, 4)
                        .background(
                            (rule.isEnabled ? Color.accentColor : Color.secondary).opacity(0.14),
                            in: RoundedRectangle(cornerRadius: 8, style: .continuous)
                        )
                        .foregroundStyle(rule.isEnabled ? Color.accentColor : Color.secondary)

                    if parsed.isValid {
                        Text(parsed.e164Preview)
                            .font(.system(.caption, design: .monospaced))
                            .foregroundStyle(.secondary)
                            .lineLimit(1)
                    }
                }

                if parsed.isValid {
                    let countText = formatVNNumber(parsed.range?.count ?? 0)
                    Text("\(parsed.regionLabel) (\(parsed.totalDomesticDigits) số) · \(countText) số")
                        .font(.caption.weight(.medium))
                        .foregroundStyle(.primary)
                } else {
                    Text(parsed.errorMessage ?? "Đầu số không hợp lệ")
                        .font(.caption)
                        .foregroundStyle(.red)
                }

                if !rule.note.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    Text(rule.note)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .lineLimit(2)
                }
            }
            .opacity(rule.isEnabled ? 1.0 : 0.55)

            Spacer(minLength: 8)

            Toggle(
                "",
                isOn: Binding(
                    get: { rule.isEnabled },
                    set: { _ in onToggle() }
                )
            )
            .labelsHidden()
        }
        .padding(.vertical, 4)
    }
}

private struct EmptyRulesCard: View {
    let onAdd: () -> Void
    let onPresets: () -> Void

    var body: some View {
        VStack(spacing: 12) {
            Image(systemName: "shield.slash")
                .font(.largeTitle)
                .foregroundStyle(.secondary)

            Text("Chưa có đầu số chặn nào")
                .font(.headline)

            Text("Thêm đầu số mới hoặc chọn từ danh sách đầu số spam phổ biến tại Việt Nam.")
                .font(.caption)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)

            HStack(spacing: 10) {
                Button("+ Thêm đầu số", action: onAdd)
                    .buttonStyle(.borderedProminent)
                Button("Gợi ý đầu số VN", action: onPresets)
                    .buttonStyle(.bordered)
            }
            .font(.caption.weight(.semibold))
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 20)
    }
}

// MARK: - Sheet 1: Add Rule

private struct AddRuleSheet: View {
    @ObservedObject var viewModel: SpamShieldViewModel
    @Environment(\.dismiss) private var dismiss

    @State private var prefixInput: String = ""
    @State private var noteInput: String = ""
    @State private var useCustomLength: Bool = false
    @State private var customLength: Int = 11
    @State private var submitError: String? = nil

    private var trimmedPrefix: String {
        prefixInput.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private var parsedPreview: ParsedPrefixResult {
        VNPhoneParser.parsePrefix(
            prefixInput,
            customDomesticLength: useCustomLength ? customLength : nil
        )
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Thông tin đầu số") {
                    TextField("Đầu số (vd: 02489, 059, 02473xxxxxx)", text: $prefixInput)
                        .keyboardType(.asciiCapable)
                        .autocorrectionDisabled()
                        .textInputAutocapitalization(.never)
                        .font(.system(.body, design: .monospaced))

                    TextField("Ghi chú (vd: Telesale BĐS, Spam Hà Nội)", text: $noteInput)

                    Toggle("Tùy chỉnh độ dài số (8–13 chữ số)", isOn: $useCustomLength)

                    if useCustomLength {
                        Stepper("Tổng độ dài nội địa: \(customLength) số", value: $customLength, in: 8...13)
                    }
                }

                Section("Xem trước dải số") {
                    if trimmedPrefix.isEmpty {
                        Text("Nhập đầu số để xem trước khu vực, dải E.164 và tổng số lượng thuê bao sẽ chặn.")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    } else if parsedPreview.isValid {
                        LabeledContent("Khu vực / Loại", value: parsedPreview.regionLabel)
                        LabeledContent("Mẫu nội địa") {
                            Text("\(parsedPreview.domesticPattern) (\(parsedPreview.totalDomesticDigits) số)")
                                .font(.system(.subheadline, design: .monospaced))
                        }
                        LabeledContent("Dải E.164") {
                            Text(parsedPreview.e164Preview)
                                .font(.system(.subheadline, design: .monospaced))
                        }
                        if let range = parsedPreview.range {
                            LabeledContent("Khoảng CallKit") {
                                Text("+\(range.start) → +\(range.end)")
                                    .font(.system(.caption, design: .monospaced))
                                    .foregroundStyle(.secondary)
                            }
                            LabeledContent("Số lượng chặn") {
                                Text("\(formatVNNumber(range.count)) số")
                                    .font(.subheadline.weight(.bold))
                                    .foregroundStyle(Color.accentColor)
                                    .monospacedDigit()
                            }

                            if range.count > Int64(viewModel.snapshot.maxEntriesPerShard) {
                                Text("Lưu ý: Dải số lớn hơn giới hạn 1 kênh (\(formatVNNumber(viewModel.snapshot.maxEntriesPerShard)) số) nên sẽ tự động chia sang nhiều kênh.")
                                    .font(.caption)
                                    .foregroundStyle(.orange)
                            }
                        }
                    } else {
                        HStack(alignment: .top, spacing: 8) {
                            Image(systemName: "exclamationmark.triangle.fill")
                                .foregroundStyle(.orange)
                            Text(parsedPreview.errorMessage ?? "Đầu số không hợp lệ.")
                                .font(.caption)
                                .foregroundStyle(.red)
                        }
                    }
                }

                if let submitError {
                    Section {
                        HStack(alignment: .top, spacing: 8) {
                            Image(systemName: "xmark.octagon.fill")
                                .foregroundStyle(.red)
                            Text(submitError)
                                .font(.subheadline)
                                .foregroundStyle(.red)
                        }
                    }
                }
            }
            .navigationTitle("Thêm đầu số chặn")
            .navigationBarTitleDisplayMode(.inline)
            .onChange(of: prefixInput) { _ in
                submitError = nil
            }
            .onChange(of: useCustomLength) { _ in
                submitError = nil
            }
            .onChange(of: customLength) { _ in
                submitError = nil
            }
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    Button("Hủy") {
                        dismiss()
                    }
                }
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("Thêm") {
                        let error = viewModel.addRule(
                            rawInput: prefixInput,
                            note: noteInput,
                            customDomesticLength: useCustomLength ? customLength : nil
                        )
                        if let error {
                            submitError = error
                        } else {
                            dismiss()
                        }
                    }
                    .fontWeight(.semibold)
                    .disabled(trimmedPrefix.isEmpty)
                }
            }
        }
    }
}

// MARK: - Sheet 2: Bulk Add

private struct BulkAddSheet: View {
    @ObservedObject var viewModel: SpamShieldViewModel
    @Environment(\.dismiss) private var dismiss

    @State private var bulkText: String = ""
    @State private var resultSummary: (added: Int, skipped: Int, invalid: [String])? = nil

    private var parsedTokens: [String] {
        VNPhoneParser.parseBulkPrefixes(bulkText)
    }

    private var validPreviewCount: Int {
        parsedTokens.filter { VNPhoneParser.parsePrefix($0).isValid }.count
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Danh sách đầu số") {
                    Text("Nhập nhiều đầu số phân tách bằng dấu phẩy, chấm phẩy, khoảng trắng hoặc xuống dòng.")
                        .font(.caption)
                        .foregroundStyle(.secondary)

                    ZStack(alignment: .topLeading) {
                        TextEditor(text: $bulkText)
                            .font(.system(.body, design: .monospaced))
                            .autocorrectionDisabled()
                            .textInputAutocapitalization(.never)
                            .frame(minHeight: 160)

                        if bulkText.isEmpty {
                            Text("02489, 02889, 025889\n024730\n0598")
                                .font(.system(.body, design: .monospaced))
                                .foregroundStyle(Color.secondary.opacity(0.6))
                                .padding(.top, 8)
                                .padding(.leading, 5)
                                .allowsHitTesting(false)
                        }
                    }

                    HStack {
                        Text("Phát hiện: \(parsedTokens.count) đầu số")
                            .font(.caption.weight(.medium))
                            .foregroundStyle(.secondary)
                        Spacer()
                        Text("Hợp lệ: \(validPreviewCount)")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(validPreviewCount > 0 ? Color.green : Color.secondary)
                    }
                }

                if let summary = resultSummary {
                    Section("Kết quả nhập") {
                        VStack(alignment: .leading, spacing: 8) {
                            HStack(spacing: 8) {
                                Image(systemName: summary.added > 0 ? "checkmark.circle.fill" : "info.circle.fill")
                                    .foregroundStyle(summary.added > 0 ? Color.green : Color.orange)
                                Text("Đã thêm \(summary.added), bỏ qua \(summary.skipped) trùng, \(summary.invalid.count) không hợp lệ")
                                    .font(.subheadline.weight(.semibold))
                            }

                            if !summary.invalid.isEmpty {
                                Text("Đầu số không hợp lệ: \(summary.invalid.joined(separator: ", "))")
                                    .font(.caption)
                                    .foregroundStyle(.red)
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }

                Section {
                    Button {
                        resultSummary = viewModel.addBulkRules(text: bulkText)
                    } label: {
                        Text("Thêm \(parsedTokens.count) đầu số vào danh sách")
                            .font(.subheadline.weight(.semibold))
                            .frame(maxWidth: .infinity)
                    }
                    .disabled(parsedTokens.isEmpty)
                }
            }
            .navigationTitle("Nhập hàng loạt")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("Đóng") {
                        dismiss()
                    }
                }
            }
        }
    }
}

// MARK: - Sheet 3: Presets

private struct PresetsSheet: View {
    @ObservedObject var viewModel: SpamShieldViewModel
    @Environment(\.dismiss) private var dismiss

    private func isPresetAdded(_ preset: VNSpamPreset) -> Bool {
        let targetNormalized = VNPhoneParser.parsePrefix(preset.prefix).normalizedPrefix
        return viewModel.snapshot.rules.contains { rule in
            let parsed = VNPhoneParser.parseRule(rule)
            if !targetNormalized.isEmpty && parsed.normalizedPrefix == targetNormalized {
                return true
            }
            return rule.rawInput.trimmingCharacters(in: .whitespacesAndNewlines) == preset.prefix
        }
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ForEach(VNSpamPreset.catalog) { preset in
                        let parsed = VNPhoneParser.parsePrefix(preset.prefix)
                        let added = isPresetAdded(preset)

                        HStack(alignment: .center, spacing: 12) {
                            VStack(alignment: .leading, spacing: 4) {
                                HStack(spacing: 8) {
                                    Text(preset.prefix)
                                        .font(.system(.subheadline, design: .monospaced).weight(.bold))
                                        .padding(.horizontal, 8)
                                        .padding(.vertical, 3)
                                        .background(Color.accentColor.opacity(0.14), in: RoundedRectangle(cornerRadius: 7, style: .continuous))
                                        .foregroundStyle(Color.accentColor)

                                    Text(preset.title)
                                        .font(.subheadline.weight(.semibold))
                                        .lineLimit(2)
                                }

                                Text(preset.description)
                                    .font(.caption)
                                    .foregroundStyle(.secondary)

                                if parsed.isValid {
                                    Text("\(parsed.regionLabel) · \(formatVNNumber(parsed.range?.count ?? 0)) số")
                                        .font(.caption2.weight(.medium))
                                        .foregroundStyle(.secondary)
                                }
                            }

                            Spacer(minLength: 8)

                            if added {
                                Label("Đã có", systemImage: "checkmark.circle.fill")
                                    .font(.caption.weight(.semibold))
                                    .foregroundStyle(.green)
                            } else {
                                Button("+ Thêm") {
                                    viewModel.addPreset(preset)
                                }
                                .buttonStyle(.borderedProminent)
                                .controlSize(.small)
                            }
                        }
                        .padding(.vertical, 4)
                    }
                } header: {
                    Text("Đầu số tổng đài / telesale phổ biến tại Việt Nam")
                } footer: {
                    Text("Lưu ý: Một số đầu số ngắn như 059 có tới 10.000.000 số, vượt quá giới hạn thông thường của bộ kênh hiện tại.")
                }
            }
            .listStyle(.insetGrouped)
            .navigationTitle("Gợi ý đầu số VN")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("Đóng") {
                        dismiss()
                    }
                }
            }
        }
    }
}
