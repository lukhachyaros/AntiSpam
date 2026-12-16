import SwiftUI
import UIKit

struct WhitelistAndTestView: View {
    @ObservedObject var viewModel: SpamShieldViewModel

    @State private var testInput: String = ""
    @State private var isShowingAddSheet: Bool = false
    @State private var draftNumber: String = ""
    @State private var draftNote: String = ""
    @State private var addErrorMessage: String?

    private var trimmedTestInput: String {
        testInput.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        NavigationStack {
            List {
                liveTesterSection
                whitelistSection
            }
            .listStyle(.insetGrouped)
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle("Kiểm tra & Ngoại lệ")
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    if !viewModel.snapshot.whitelist.isEmpty {
                        EditButton()
                    }
                }
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button {
                        openAddSheet(prefillNumber: "")
                    } label: {
                        Label("Thêm ngoại lệ", systemImage: "plus")
                    }
                }
            }
            .sheet(isPresented: $isShowingAddSheet) {
                AddWhitelistSheet(
                    rawNumber: $draftNumber,
                    note: $draftNote,
                    errorMessage: $addErrorMessage,
                    onSave: {
                        if let error = viewModel.addWhitelist(rawNumber: draftNumber, note: draftNote) {
                            addErrorMessage = error
                            return false
                        }
                        return true
                    }
                )
            }
        }
    }

    // MARK: - Section 1: Live Number Tester

    private var liveTesterSection: some View {
        Section {
            HStack(spacing: 10) {
                Image(systemName: "phone.and.waveform")
                    .foregroundStyle(.secondary)

                TextField(
                    "Nhập số cần thử (vd: 02489123456 hoặc +842489123456)",
                    text: $testInput
                )
                .keyboardType(.phonePad)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()

                if !testInput.isEmpty {
                    Button {
                        testInput = ""
                    } label: {
                        Image(systemName: "xmark.circle.fill")
                            .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Xóa số đang thử")
                }

                Button {
                    if let pasted = UIPasteboard.general.string {
                        testInput = pasted.trimmingCharacters(in: .whitespacesAndNewlines)
                    }
                } label: {
                    Text("Dán")
                        .font(.caption.weight(.semibold))
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(Color.accentColor.opacity(0.12))
                        .foregroundStyle(Color.accentColor)
                        .clipShape(Capsule())
                }
                .buttonStyle(.plain)
            }
            .padding(.vertical, 2)

            if trimmedTestInput.isEmpty {
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: "info.circle")
                        .foregroundStyle(.secondary)
                        .padding(.top, 2)
                    Text("Nhập hoặc dán số điện thoại bất kỳ để kiểm tra ngay xem số đó sẽ bị chặn ở kênh nào hay được bảo vệ trong danh sách Ngoại lệ.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                .padding(.vertical, 4)
            } else {
                liveResultCard(for: viewModel.evaluatePhoneNumber(testInput))
                    .listRowInsets(EdgeInsets(top: 8, leading: 12, bottom: 10, trailing: 12))
            }
        } header: {
            Text("Kiểm tra số tức thì")
        }
    }

    @ViewBuilder
    private func liveResultCard(for result: NumberCheckResult) -> some View {
        switch result {
        case .invalid(let message):
            VStack(alignment: .leading, spacing: 6) {
                HStack(spacing: 8) {
                    Image(systemName: "exclamationmark.triangle.fill")
                        .foregroundStyle(.orange)
                    Text("Chưa nhận dạng được số")
                        .font(.subheadline.weight(.semibold))
                }
                Text(message)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.orange.opacity(0.10))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(Color.orange.opacity(0.30), lineWidth: 1)
            )
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))

        case .whitelisted(let entry, let e164):
            let displayLabel = entry.note.isEmpty ? entry.rawNumber : entry.note
            VStack(alignment: .leading, spacing: 8) {
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: "checkmark.shield.fill")
                        .font(.title3)
                        .foregroundStyle(.green)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("Được phép gọi (Ngoại lệ: \(displayLabel))")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(.green)
                        Text("Chuẩn E.164: \(VNPhoneParser.formatE164Display(e164))")
                            .font(.system(.caption, design: .monospaced))
                            .foregroundStyle(.secondary)
                    }
                }
                Text("Số này đã được loại trừ khỏi dãy số chặn nên CallKit sẽ không chặn.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.green.opacity(0.12))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(Color.green.opacity(0.35), lineWidth: 1)
            )
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))

        case .blocked(let rules, let shardIndex, let e164):
            let channelStatus = viewModel.shardStatuses.first(where: { $0.shardIndex == shardIndex })
            VStack(alignment: .leading, spacing: 8) {
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: "exclamationmark.shield.fill")
                        .font(.title3)
                        .foregroundStyle(.red)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("SẼ BỊ CHẶN TỰ ĐỘNG tại Kênh \(shardIndex + 1)")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(.red)
                        Text("Chuẩn E.164: \(VNPhoneParser.formatE164Display(e164))")
                            .font(.system(.caption, design: .monospaced))
                            .foregroundStyle(.secondary)
                    }
                }

                if !rules.isEmpty {
                    Text("Đầu số khớp: \(rules.map(formatMatchingRule).joined(separator: ", "))")
                        .font(.caption)
                        .foregroundStyle(.primary)
                }

                if let status = channelStatus, status.enabledState != .enabled {
                    Text("Lưu ý: Kênh \(shardIndex + 1) hiện chưa bật trong Cài đặt iPhone.")
                        .font(.caption)
                        .foregroundStyle(.orange)
                }

                Button {
                    openAddSheet(prefillNumber: trimmedTestInput)
                } label: {
                    Label("Thêm số này vào Ngoại lệ", systemImage: "plus.circle")
                        .font(.caption.weight(.semibold))
                }
                .buttonStyle(.bordered)
                .tint(.green)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.red.opacity(0.11))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(Color.red.opacity(0.35), lineWidth: 1)
            )
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))

        case .overflowNotBlocked(let rules, let e164):
            VStack(alignment: .leading, spacing: 8) {
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: "exclamationmark.triangle.fill")
                        .font(.title3)
                        .foregroundStyle(.orange)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("Khớp đầu số nhưng vượt giới hạn 12 triệu số")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(.orange)
                        Text("Chuẩn E.164: \(VNPhoneParser.formatE164Display(e164))")
                            .font(.system(.caption, design: .monospaced))
                            .foregroundStyle(.secondary)
                    }
                }

                if !rules.isEmpty {
                    Text("Đầu số khớp: \(rules.map(formatMatchingRule).joined(separator: ", "))")
                        .font(.caption)
                        .foregroundStyle(.primary)
                }

                Text("Dung lượng hiện tại là \(formatVNNumber(viewModel.partitionSummary.totalCapacity)) số. Hãy tắt bớt đầu số quá rộng để số này được nạp vào 6 kênh.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.orange.opacity(0.12))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(Color.orange.opacity(0.35), lineWidth: 1)
            )
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))

        case .allowed(let e164):
            VStack(alignment: .leading, spacing: 6) {
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: "info.circle.fill")
                        .font(.title3)
                        .foregroundStyle(.blue)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("Không nằm trong danh sách chặn")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(.primary)
                        Text("Chuẩn E.164: \(VNPhoneParser.formatE164Display(e164))")
                            .font(.system(.caption, design: .monospaced))
                            .foregroundStyle(.secondary)
                    }
                }
                Text("Cuộc gọi từ số này sẽ đổ chuông bình thường.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.blue.opacity(0.08))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(Color.blue.opacity(0.25), lineWidth: 1)
            )
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        }
    }

    // MARK: - Section 2: Whitelist

    private var whitelistSection: some View {
        Section {
            Text("Các số ở đây sẽ tự động được loại trừ khi đóng gói dãy chặn, không bao giờ bị chặn nhầm.")
                .font(.footnote)
                .foregroundStyle(.secondary)

            Button {
                openAddSheet(prefillNumber: "")
            } label: {
                Label("Thêm số ngoại lệ", systemImage: "plus.circle.fill")
                    .font(.subheadline.weight(.medium))
            }

            if viewModel.snapshot.whitelist.isEmpty {
                VStack(spacing: 8) {
                    Image(systemName: "checkmark.shield")
                        .font(.title2)
                        .foregroundStyle(.secondary)
                    Text("Chưa có số ngoại lệ nào")
                        .font(.subheadline.weight(.medium))
                    Text("Thêm số ngân hàng, người thân hoặc shipper nằm trong đầu số đang chặn để giữ liên lạc.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 16)
            } else {
                ForEach(viewModel.snapshot.whitelist) { entry in
                    whitelistRow(entry)
                }
                .onDelete { offsets in
                    viewModel.deleteWhitelist(at: offsets)
                }
            }
        } header: {
            HStack {
                Text("Danh sách Ngoại lệ")
                Spacer()
                if !viewModel.snapshot.whitelist.isEmpty {
                    Text("\(viewModel.snapshot.whitelist.count) số")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
        }
    }

    private func whitelistRow(_ entry: WhitelistEntry) -> some View {
        let normalized = VNPhoneParser.normalizeSingleNumber(entry.rawNumber)
        return VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                Text(entry.rawNumber)
                    .font(.headline)
                Spacer()
                if let e164 = normalized {
                    Text(VNPhoneParser.formatE164Display(e164))
                        .font(.system(.caption, design: .monospaced))
                        .foregroundStyle(.secondary)
                }
            }

            if !entry.note.isEmpty {
                Text(entry.note)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            } else if normalized == nil {
                Text("Số chưa đúng định dạng Việt Nam")
                    .font(.caption)
                    .foregroundStyle(Color.orange)
            }
        }
        .padding(.vertical, 2)
    }

    // MARK: - Helpers

    private func openAddSheet(prefillNumber: String) {
        draftNumber = prefillNumber
        draftNote = ""
        addErrorMessage = nil
        isShowingAddSheet = true
    }

    private func formatMatchingRule(_ rule: PrefixRule) -> String {
        if rule.note.isEmpty {
            return rule.rawInput
        }
        return "\(rule.rawInput) (\(rule.note))"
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
}

private struct AddWhitelistSheet: View {
    @Environment(\.dismiss) private var dismiss

    @Binding var rawNumber: String
    @Binding var note: String
    @Binding var errorMessage: String?

    let onSave: () -> Bool

    private var trimmedNumber: String {
        rawNumber.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Số điện thoại cần bảo vệ") {
                    HStack {
                        TextField("Ví dụ: 02489123456 hoặc +842489123456", text: $rawNumber)
                            .keyboardType(.phonePad)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()

                        Button("Dán") {
                            if let pasted = UIPasteboard.general.string {
                                rawNumber = pasted.trimmingCharacters(in: .whitespacesAndNewlines)
                            }
                        }
                        .font(.caption.weight(.semibold))
                    }

                    if !trimmedNumber.isEmpty {
                        if let e164 = VNPhoneParser.normalizeSingleNumber(trimmedNumber) {
                            Label {
                                Text("Chuẩn hóa: \(VNPhoneParser.formatE164Display(e164))")
                                    .font(.system(.caption, design: .monospaced))
                            } icon: {
                                Image(systemName: "checkmark.circle.fill")
                                    .foregroundStyle(.green)
                            }
                        } else {
                            Label("Số điện thoại Việt Nam chưa đúng định dạng (10–11 số).", systemImage: "exclamationmark.circle")
                                .font(.caption)
                                .foregroundStyle(.orange)
                        }
                    }
                }

                Section("Ghi chú (tùy chọn)") {
                    TextField("Ví dụ: Shipper quen, Ngân hàng, Người thân", text: $note)
                }

                if let errorMessage {
                    Section {
                        Label(errorMessage, systemImage: "exclamationmark.triangle.fill")
                            .font(.footnote)
                            .foregroundStyle(.red)
                    }
                }
            }
            .navigationTitle("Thêm số ngoại lệ")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Hủy") {
                        dismiss()
                    }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Lưu") {
                        if onSave() {
                            dismiss()
                        }
                    }
                    .disabled(trimmedNumber.isEmpty)
                }
            }
            .onChange(of: rawNumber) { _ in
                errorMessage = nil
            }
        }
    }
}
