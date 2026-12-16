# VNSpamShield — Chặn cuộc gọi rác theo đầu số cho iPhone

**VNSpamShield** là ứng dụng iOS chặn cuộc gọi rác theo dải đầu số Việt Nam, hoạt động hoàn toàn offline thông qua **CallKit (`CXCallDirectoryProvider`)**, tối ưu riêng cho **Windows + Free Apple ID + Sideloadly / SideStore** (không yêu cầu tài khoản Apple Developer trả phí 99 USD/năm).

---

## Tính năng nổi bật

- **Tối ưu RAM cho iOS 27 (9 kênh × 460.000 số = 4.140.000 số)**: Bản mặc định (`VNSpamShield-Unsigned.ipa`) dùng 9 CallKit Call Directory Extensions (`VNSpamShieldExt1`..`VNSpamShieldExt9`), giữ mỗi kênh `< 4 MB` dữ liệu số (`< 10 MB` RAM) và vừa khít giới hạn **10 App IDs / 7 ngày** (`1 + 9 = 10` App IDs) của Free Apple ID. Kèm bản dự phòng 6 kênh × `685.000` số (`VNSpamShield-6Kenh-Unsigned.ipa`, `7/10` App IDs).
- **Nạp sẵn 5 đầu số spam mặc định (4.100.000 số)**: Sẵn sàng chặn ngay sau khi cài và bật các kênh.
- **Hỗ trợ nhập linh hoạt & kiểm tra tức thì**: Hỗ trợ `0...`, `+84...`, `84...`, wildcard đuôi (`02473xxxxxx`, `024 89** ****`), nhập hàng loạt, danh sách gợi ý đầu số Việt Nam, **Danh sách Ngoại lệ (Whitelist)** và công cụ **Kiểm tra & Ngoại lệ** ngay trong app.
- **Chống tràn RAM (OOM) trong CallKit Extension**: Giao tiếp loopback bằng POSIX socket thuần (không nạp `CFNetwork`/`URLSession`), nạp tuần tự kết hợp `autoreleasepool` mỗi 4.096 số và yield XPC định kỳ để tránh Jetsam trên iOS 27.
- **Build `.ipa` tự động miễn phí từ Windows**: Chỉ cần push lên GitHub để GitHub Actions (`macos-latest`) biên dịch, chạy unit test trên iOS Simulator và xuất `VNSpamShield-Unsigned.ipa`.

---

## Đầu số spam tích hợp sẵn (`Config/default_rules.json`)

| Đầu số | Vùng / Nhà mạng | Dải E.164 | Số lượng |
| :--- | :--- | :--- | ---: |
| `02489` | Cố định Hà Nội (11 số) | `+84 2489 000000` – `+84 2489 999999` | 1.000.000 |
| `02889` | Cố định TP.HCM (11 số) | `+84 2889 000000` – `+84 2889 999999` | 1.000.000 |
| `025889` | Cố định Khánh Hòa (11 số) | `+84 25889 00000` – `+84 25889 99999` | 100.000 |
| `02883` | Cố định TP.HCM (11 số) | `+84 2883 000000` – `+84 2883 999999` | 1.000.000 |
| `02499` | Cố định Hà Nội (11 số) | `+84 2499 000000` – `+84 2499 999999` | 1.000.000 |
| **Tổng** | **5 đầu số mặc định** | **Chiếm ~34,2% sức chứa 12 triệu số** | **4.100.000** |

---

## Kiến trúc hệ thống (PA 1A)

```mermaid
flowchart TD
    App["VNSpamShield App (com.vnspamshield.app)<br/>SwiftUI + LocalSyncServer (127.0.0.1:48921)"]
    Engine["Shared Engine<br/>VNPhoneParser · RangePartitioner · SnapshotStore"]
    DefaultJSON["Config/default_rules.json<br/>(nhúng sẵn trong App & 6 Extensions)"]

    App --> Engine
    DefaultJSON --> App
    DefaultJSON --> Ext1 & Ext2 & Ext3 & Ext4 & Ext5 & Ext6

    subgraph CallKit["6 CallKit Extensions — Tổng 12.000.000 số (7 App IDs tổng)"]
        Ext1["Kênh 1 (VNSpamShieldExt1)<br/>0 .. 2.000.000 số"]
        Ext2["Kênh 2 (VNSpamShieldExt2)<br/>0 .. 2.000.000 số"]
        Ext3["Kênh 3 (VNSpamShieldExt3)<br/>0 .. 2.000.000 số"]
        Ext4["Kênh 4 (VNSpamShieldExt4)<br/>0 .. 2.000.000 số"]
        Ext5["Kênh 5 (VNSpamShieldExt5)<br/>0 .. 2.000.000 số"]
        Ext6["Kênh 6 (VNSpamShieldExt6)<br/>0 .. 2.000.000 số"]
    end

    App -. "Tier 2: HTTP 127.0.0.1:48921" .-> Ext1 & Ext2 & Ext3 & Ext4 & Ext5 & Ext6
```

### Bảng thông số kiến trúc

| Thành phần | Chi tiết |
| :--- | :--- |
| **Phương án** | PA 1A (9 CallKit Extensions mặc định × 460k/kênh, không App Groups; kèm bản dự phòng 6 kênh × 685k) |
| **App chính** | `com.vnspamshield.app` (1 App ID) |
| **Extensions mặc định** | `com.vnspamshield.app.ext1` .. `ext9` (`Kênh 1` .. `Kênh 9`, 9 App IDs — tổng `10/10` App IDs Free Apple ID) |
| **Sức chứa mỗi kênh** | Mặc định `460.000` số/kênh (tổng `4.140.000`; có thể chọn Safe Mode `250.000` / `685.000` / `1.000.000` trong **Kênh & Cài đặt**) |
| **Phát hiện Extension** | Quét động `Bundle.main.builtInPlugInsURL` (tự thích ứng khi Sideloadly đổi Bundle ID) |
| **Thứ tự đồng bộ (4 tầng)** | 1. App Group (nếu Paid Dev) → 2. Local HTTP Bridge (`127.0.0.1:48921`) → 3. Cache Extension (`Application Support`) → 4. `default_rules.json` đóng gói sẵn (ưu tiên `updatedAt`/`revision` mới nhất) |
| **Deployment Target** | iOS 16.0+ · Swift 5.9 (tương thích iPhone 12 Pro Max / iOS 27) |

---

## Cấu trúc thư mục

| Đường dẫn | Vai trò |
| :--- | :--- |
| `project.yml` | Đặc tả XcodeGen sinh `VNSpamShield.xcodeproj` gồm 8 targets (App + 6 Extensions + Tests) |
| `Config/default_rules.json` | Cấu hình đầu số mặc định (`schemaVersion`, `revision`, `updatedAt` UTC chuẩn ISO8601, `rules`, `whitelist`) |
| `Shared/` | Engine thuần `Foundation` (`Models.swift`, `PhoneRangeEngine.swift`, `SnapshotStore.swift`) dùng chung cho App, Extension & Tests |
| `App/` | Giao diện SwiftUI (`VNSpamShieldApp.swift`, `ContentView.swift`, `RulesView.swift`, `WhitelistAndTestView.swift`, `SettingsView.swift`), `ExtensionDiscovery.swift`, `LocalSyncServer.swift`, `SpamShieldViewModel.swift` |
| `CallDirectoryExtension/` | `CallDirectoryHandler.swift` (`VNCallDirectoryHandler`) đọc 4-Tier Waterfall và stream số theo lô `autoreleasepool` |
| `Extensions/Ext1..Ext6/` | `Info.plist` gán `VNShardIndex` (`0..5`) và tên hiển thị `VNSpamShield - Kênh 1..6` |
| `Tests/` | Bộ unit test `XCTest` kiểm tra parser, gộp dãy, trừ whitelist, chia shard và giải mã JSON |
| `Config/vn_spam_presets.json` | Bộ dữ liệu gợi ý đầu số spam Việt Nam mở rộng (19 presets theo nhóm VoIP / di động) |
| `Config/PaidDev/README_PAID_DEV.md` | Hướng dẫn tùy chọn khi nâng cấp lên Paid Apple Developer (\$99/năm) với App Groups & mở rộng shard |
| `scripts/update_default_rules.py` | CLI Python cập nhật `Config/default_rules.json` từ danh sách đầu số / whitelist |
| `scripts/import_preset_pack.py` | CLI Python xem & gộp các preset từ `Config/vn_spam_presets.json` ra file cấu hình tùy chọn |
| `scripts/verify_project.py` | Bộ kiểm định tĩnh & mô phỏng toán học độc lập toàn dự án (YAML, Plist, Asset, Math, Swift) |
| `scripts/benchmark_sharding.py` | Stress benchmark phân mảnh CallKit 6 kênh (kiểm tra bất biến tăng dần & 0 trùng lặp) |
| `scripts/push_to_github.ps1` | Helper PowerShell trên Windows kiểm tra artifact cấm và đẩy mã nguồn lên GitHub (`-RemoteName`) |
| `scripts/sideload_preflight.ps1` | Helper PowerShell kiểm tra trực tiếp file `.ipa` trong bộ nhớ trước khi nạp qua Sideloadly |
| `scripts/enable_paid_dev_mode.py` | Script opt-in sinh cấu hình Paid Developer (App Groups + 6..50 shards), không chạy mặc định |
| `scripts/generate_icon.py` | Script Python tạo `AppIcon-1024.png` cho `Resources/Assets.xcassets` |
| `docs/SWARM_AUDIT_REPORT.md` | Báo cáo kiểm định toàn diện hệ thống & xác nhận khắc phục các hạng mục P2 |
| `.github/workflows/build-ipa.yml` | GitHub Actions tự động test trên iOS Simulator, build và phát hành `VNSpamShield-Unsigned.ipa` lên GitHub Releases |
| `.gitlab-ci.yml` | GitLab CI chạy `verify_project.py` & `benchmark_sharding.py` ở stage `validate` + job `macos` tùy chọn |

---

## Tải `.ipa` & Cập nhật nhanh đầu số qua CLI (trên Windows hoặc CI)

- **Repository GitHub:** https://github.com/lukhachyaros/AntiSpam
- **Link tải trực tiếp bản `.ipa` mới nhất (9 kênh × 460k — khuyên dùng):** https://github.com/lukhachyaros/AntiSpam/releases/latest/download/VNSpamShield-Unsigned.ipa
- **Link tải bản dự phòng (6 kênh × 685k — nếu hết slot App ID):** https://github.com/lukhachyaros/AntiSpam/releases/latest/download/VNSpamShield-6Kenh-Unsigned.ipa

```bash
python scripts/update_default_rules.py \
  --config Config/default_rules.json \
  --prefixes "02489, 02889, 025889, 02883, 02499, 0598" \
  --whitelist "02489123456"
```

---

## Tài liệu hướng dẫn

- **Cài đặt chi tiết trên Windows + Free Apple ID + iPhone 12 Pro Max**: Xem [HUONG_DAN_CAI_DAT.md](HUONG_DAN_CAI_DAT.md)
- **Tóm tắt ngữ cảnh thiết kế & lịch sử quyết định dự án**: Xem [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)
- **Báo cáo kiểm định Swarm & trạng thái P2**: Xem [docs/SWARM_AUDIT_REPORT.md](docs/SWARM_AUDIT_REPORT.md)
