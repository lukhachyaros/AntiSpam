# PROJECT_CONTEXT — VNSpamShield

Tài liệu này tổng hợp toàn bộ bối cảnh trao đổi, ràng buộc thiết bị và các quyết định kiến trúc đã chốt để bất kỳ ai (hoặc Antigravity IDE khi mở workspace `D:\gitlab\AntiSpam`) nắm bắt ngay toàn bộ dự án.

---

## 1. Bối cảnh người dùng & Ràng buộc môi trường

| Hạng mục | Thông tin đã chốt |
| :--- | :--- |
| **Workspace** | `D:\gitlab\AntiSpam` (trên Windows) |
| **Hệ điều hành máy tính** | **Windows** (không có máy Mac cục bộ để chạy Xcode) |
| **Tài khoản Apple** | **Free Apple ID** (không dùng Paid Apple Developer $99/năm) |
| **Thiết bị đích** | **iPhone 12 Pro Max**, đang chạy **iOS 27** |
| **Công cụ cài đặt dự kiến** | **Sideloadly** từ Windows (có ghi chú dự phòng cho SideStore) |
| **Build `.ipa` trên Cloud** | **GitHub Actions** (`macos-latest`, miễn phí) — kèm `.gitlab-ci.yml` để validate và hỗ trợ Mac runner tùy chọn |

### Hệ quả kỹ thuật từ các ràng buộc trên
1. **Không dùng App Groups entitlement (`com.apple.security.application-groups`)**: Free Apple ID không hỗ trợ cấp App Groups ổn định qua Sideloadly/SideStore. (Mã nguồn vẫn hỗ trợ đọc `VNAppGroupID` an toàn nếu sau này chuyển sang Paid Developer).
2. **Không hardcode Extension Bundle ID**: Sideloadly tự thêm tiền tố/hậu tố Team ID vào Bundle ID khi ký bằng Free Apple ID, vì vậy `ExtensionDiscovery` quét động `*.appex` trong `Bundle.main.builtInPlugInsURL`.
3. **Tương thích Swift 5.9 / iOS 16.0+**: Tránh hoàn toàn API chỉ có từ iOS 17+ (`@Observable`, `onChange` 2 tham số, `ContentUnavailableView`) để build ổn định trên các phiên bản Xcode runner khác nhau và chạy mượt trên iPhone 12 Pro Max iOS 27.

---

## 2. Quyết định kiến trúc: Phương án 1A tối ưu RAM iOS 27

- **Bản mặc định: 1 App chính + 9 CallKit Extensions (`460.000` số/kênh = `4.140.000` sức chứa)**:
  - App chính: `VNSpamShield` (`com.vnspamshield.app`)
  - 9 Extensions: `VNSpamShieldExt1` .. `VNSpamShieldExt9` (`com.vnspamshield.app.ext1` .. `ext9`), hiển thị trong Cài đặt iOS là `VNSpamShield — Kênh 1` .. `Kênh 9`.
  - Thực nghiệm trên iPhone 12 Pro Max iOS 27 cho thấy mức `2.000.000` số/kênh vượt ngưỡng RAM/XPC của Call Directory Extension (~15–24 MB), trong khi `100.000`–`460.000` số/kênh (`< 4 MiB` data buffer) hoạt động ổn định.
  - Kèm bản build dự phòng `VNSpamShield-6Kenh-Unsigned.ipa` (`6` kênh × `685.000` số = `4.110.000`, `7/10` App IDs) khi tài khoản Free Apple ID cần giữ thêm slot App ID.
- **Quản lý giới hạn Free Apple ID**:
  - Bản mặc định dùng **10 App IDs** (`1 + 9`), vừa khít giới hạn **10 App IDs / 7 ngày** của Free Apple ID (khi cài đè bằng cùng Apple ID sẽ tái sử dụng `Ext1..6` và chỉ đăng ký thêm `Ext7..9`).
  - Bản dự phòng 6 kênh dùng **7 App IDs** (`1 + 6`).

---

## 3. Đầu số nạp sẵn (`Config/default_rules.json`)

5 đầu số cố định spam được nạp sẵn ở trạng thái bật (`isEnabled: true`, `revision: 1`, `updatedAt: "2026-12-17T00:00:00Z"`):

1. `02489` — Đầu số spam cố định Hà Nội (1.000.000 số: `842489000000`..`842489999999`)
2. `02889` — Đầu số spam cố định TP.HCM (1.000.000 số: `842889000000`..`842889999999`)
3. `025889` — Đầu số spam cố định Khánh Hòa (100.000 số: `842588900000`..`842588999999`)
4. `02883` — Đầu số spam cố định TP.HCM (1.000.000 số: `842883000000`..`842883999999`)
5. `02499` — Đầu số spam cố định Hà Nội (1.000.000 số: `842499000000`..`842499999999`)

- **Tổng số chặn mặc định**: **4.100.000 số** (`Kênh 1..8`: `460.000` số/kênh, `Kênh 9`: `420.000` số; hoặc `6` kênh × `685.000` trên bản dự phòng 6 kênh).
- **Quy ước timestamp JSON**: Tất cả trường `updatedAt` và `createdAt` bắt buộc dùng định dạng RFC3339 UTC **không có phần thập phân giây** (`YYYY-MM-DDTHH:MM:SSZ`) để khớp 100% với `JSONDecoder.DateDecodingStrategy.iso8601` của Swift.

---

## 4. Kiến trúc đồng bộ 4 tầng (4-Tier Sync Waterfall)

Khi iOS gọi `VNCallDirectoryHandler.beginRequest(with:)`, mỗi Extension tự giải quyết snapshot cấu hình theo thứ tự ưu tiên mà không chặn `beginRequest` bằng semaphore:

1. **Tier 1 — App Group (Paid Developer tùy chọn)**: Kiểm tra `VNAppGroupID` trong `Info.plist`; nếu có và đọc được file chung, so sánh `pickNewest` với bản đóng gói sẵn. Trên Free Apple ID mặc định bỏ qua an toàn (`nil`).
2. **Tier 2 — Local HTTP Sync Bridge (`127.0.0.1:48921`)**: Khi người dùng bấm **Đồng bộ vào iPhone ngay** trong app, `LocalSyncServer` (`NWListener` thuần TCP trên loopback) mở cổng `48921` phục vụ `/snapshot.json?shard=N`. Extension gọi bằng `URLSessionConfiguration.ephemeral` (timeout 1.5s/2.5s), nếu HTTP 200 sẽ ghi cache vào Tier 3.
3. **Tier 3 — Cache cục bộ của Extension**: Lưu tại `Application Support/cached_snapshot.json` bên trong sandbox từng Extension để dùng lại cho các lần reload nền sau này.
4. **Tier 4 — Bản `default_rules.json` đóng gói trong `.appex`**: Luôn được đem so sánh `SnapshotStore.pickNewest(cached, bundledDefault)` theo `updatedAt` rồi tới `revision`, đảm bảo khi người dùng cài `.ipa` mới build từ GitHub Actions, dữ liệu mới tự động thắng cache cũ.

---

## 5. Xử lý dải số & Bảo vệ bộ nhớ (OOM Prevention)

- **`VNPhoneParser`**: Chuẩn hóa `0...`, `+84...`, `84...`, hỗ trợ wildcard cuối (`x`, `X`, `*`, `#`), nhận diện cố định `02x` (11 chữ số nội địa / 12 chữ số E.164), di động `03/05/07/08/09` (10 chữ số nội địa / 11 chữ số E.164) và độ dài tùy chỉnh `8..13`.
- **`RangePartitioner`**: Sắp xếp và gộp các dãy giao nhau/liền kề → loại trừ các số trong `whitelist` (tách khoảng `[start..<w]`, `[w+1...end]`) → phân bổ tuần tự vào 6 `ShardPlan` theo `maxEntriesPerShard`.
- **`CallDirectoryHandler`**: Thực thi trên serial queue riêng, bọc vòng lặp `addBlockingEntry(withNextSequentialPhoneNumber:)` bằng `autoreleasepool` theo từng lô `10.000` số để giữ RAM đỉnh cực thấp trong Call Directory Extension.

---

## 6. Quy trình CI/CD & CLI đã thiết lập

- **GitHub Repository**: `https://github.com/lukhachyaros/AntiSpam` (Releases URL: `https://github.com/lukhachyaros/AntiSpam/releases/latest/download/VNSpamShield-Unsigned.ipa`).
- **GitHub Actions (`.github/workflows/build-ipa.yml`)**:
  - Tự chọn iPhone Simulator mới nhất khả dụng (`>= iOS 16.0`) bằng `xcrun simctl list devices available -j` (không hardcode tên máy Simulator).
  - Chạy `scripts/benchmark_sharding.py` và `xcodebuild test` trên target `VNSpamShieldTests`.
  - Build Release unsigned (`CODE_SIGNING_ALLOWED=NO`), kiểm tra đủ `VNSpamShield.app/default_rules.json` và 6 bundle `PlugIns/VNSpamShieldExt1..6.appex/default_rules.json`, đóng gói `VNSpamShield-Unsigned.ipa`, upload artifact và tự động phát hành lên GitHub Release tag `latest-ipa`.
  - Hỗ trợ `workflow_dispatch` (`custom_prefixes`, `custom_whitelist`) gọi `scripts/update_default_rules.py` an toàn qua biến môi trường.
- **GitLab CI (`.gitlab-ci.yml`)**:
  - Stage `validate` chạy kiểm tra Python/JSON, `scripts/verify_project.py` và `scripts/benchmark_sharding.py` trên Linux runner; kèm job `build_ios_ipa` thủ công (`when: manual`, tag `macos`).
- **Bộ công cụ Windows, Preset & Kiểm định bổ sung**:
  - `scripts/verify_project.py` & `scripts/benchmark_sharding.py`: Kiểm định tĩnh 6 mảng và benchmark stress sharding 6 kênh.
  - `scripts/import_preset_pack.py` & `Config/vn_spam_presets.json`: Tra cứu/gộp 19 preset đầu số spam VN.
  - `scripts/push_to_github.ps1` (`-RemoteName`) & `scripts/sideload_preflight.ps1`: Tự động kiểm tra bảo mật khi push và soi `.ipa` trong bộ nhớ trước khi Sideload.
  - `scripts/enable_paid_dev_mode.py` & `Config/PaidDev/README_PAID_DEV.md`: Gói nâng cấp tùy chọn cho Paid Apple Developer ($99/năm).
  - `docs/SWARM_AUDIT_REPORT.md`: Báo cáo kiểm định Swarm và xác nhận khắc phục đủ 12 hạng mục P2.

---

## 7. Trạng thái phát hành & Sử dụng

1. Mã nguồn đã hoàn thiện kiểm định và đồng bộ với GitHub `https://github.com/lukhachyaros/AntiSpam` để build tự động `VNSpamShield-Unsigned.ipa`.
2. Tải `VNSpamShield-Unsigned.ipa` (hoặc lấy trực tiếp tại `releases/VNSpamShield-Unsigned.ipa` sau khi build) và cài lên **iPhone 12 Pro Max** bằng **Sideloadly** (nhớ **không** tích xóa App Extensions) theo hướng dẫn chi tiết trong `HUONG_DAN_CAI_DAT.md`.
3. Bật đủ **6 kênh `VNSpamShield - Kênh 1..6`** trong **Cài đặt → Ứng dụng → Điện thoại → Chặn cuộc gọi & ID**.
4. Bật **Sideloadly Wi-Fi Auto-Refresh** trên Windows để tự động gia hạn chứng chỉ 7 ngày.
