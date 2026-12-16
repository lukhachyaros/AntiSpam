# Hướng dẫn nâng cấp lên Paid Apple Developer ($99/năm) — VNSpamShield

> **Tài liệu tùy chọn (Opt-in):** Ở trạng thái mặc định, `VNSpamShield` được tối ưu cho **Free Apple ID** (6 kênh = 12 triệu số, không dùng App Groups). Khi bạn quyết định nâng cấp lên tài khoản **Apple Developer Program ($99/năm)**, bộ kit trong thư mục này giúp chuyển đổi dự án chỉ bằng **1 lệnh CLI** mà không cần viết lại mã Swift.

---

## 1. Những gì tự động nâng cấp khi dùng Paid Apple Developer ($99/năm)

| Hạng mục | Free Apple ID (Mặc định) | Paid Apple Developer ($99/năm) |
| :--- | :--- | :--- |
| **Thời hạn chứng chỉ** | **7 ngày** (cần Sideloadly Wi-Fi Auto-Refresh / SideStore) | **1 năm** (Provisioning Profile 12 tháng) + hỗ trợ **TestFlight** (tối đa 90 ngày/bản build, cài không cần cáp/Windows) |
| **Giới hạn App IDs** | Tối đa **10 App IDs / 7 ngày** & **3 app sideload** | **Không giới hạn App IDs** thực tế cho các extension |
| **Đồng bộ App → Extension** | Tier 2 (`127.0.0.1:48921` Local Sync Bridge — có thể bị sandbox Free Apple ID chặn trên một số bản iOS) hoặc build lại `.ipa` | **Tier 1 — Native App Groups** (`com.apple.security.application-groups`), ghi/đọc trực tiếp file dùng chung, bấm **Đồng bộ vào iPhone ngay** là ăn ngay tức thì |
| **Số lượng kênh CallKit** | **6 kênh** (`VNSpamShieldExt1..6`) | **15 – 25+ kênh** (`VNSpamShieldExt1..25`) |
| **Tổng sức chứa tối đa** | **12.000.000 số** (6 × 2 triệu) | **30.000.000 – 50.000.000+ số** (15 kênh = 30M, 25 kênh = 50M) |

### Vì sao mã nguồn đã sẵn sàng tự nâng cấp?

1. **Tier 1 App Group tự kích hoạt trong `Shared/SnapshotStore.swift`:**
   - Ở chế độ Free, `Info.plist` cố tình không khai báo `VNAppGroupID` để tránh lỗi sandbox khi sideload bằng Free Apple ID.
   - Ngay khi `App/Info.plist` và `Extensions/Ext1..N/Info.plist` có `VNAppGroupID` (khớp `.entitlements`), `SnapshotStore.saveAppGroupSnapshot` và `SnapshotStore.loadAppGroupSnapshot` tự động đọc/ghi `rules_snapshot.json` trong App Group container (`FileManager.default.containerURL(forSecurityApplicationGroupIdentifier:)`).
   - Trong app iPhone, badge trạng thái sau khi bấm **Đồng bộ vào iPhone ngay** sẽ tự chuyển thành **`Đã đồng bộ qua App Group`** thay vì phải dùng đường vòng `127.0.0.1:48921` hay rebuild `.ipa`.
2. **Tự động mở rộng số kênh trong `ExtensionDiscovery`, `RangePartitioner` & `VNCallDirectoryHandler`:**
   - `ExtensionDiscovery` quét động toàn bộ `*.appex` nằm trong `Bundle.main.builtInPlugInsURL` và sắp xếp theo `VNShardIndex` (`0 .. N-1`).
   - `SpamShieldViewModel` đọc `VNTotalShards` từ `Info.plist` để chia dải số qua `RangePartitioner.buildPlan(snapshot:totalShards:)`.
   - Khi nâng từ 6 lên 15–25 kênh, bộ đếm kênh (`Kênh bật: X / N`), thanh dung lượng (`30.000.000` / `50.000.000` số) và bộ kiểm tra số trong app **tự động mở rộng theo `VNTotalShards` mà không cần sửa code Swift**.

---

## 2. Chuẩn bị trên Apple Developer Portal

### Bước 2.1: Lấy Apple Team ID (10 ký tự)

1. Đăng nhập [developer.apple.com/account](https://developer.apple.com/account) bằng tài khoản Paid Apple Developer ($99/năm).
2. Vào mục **Membership details**.
3. Sao chép **Team ID** (chuỗi 10 ký tự chữ và số, ví dụ: `AB12CD34EF`).

### Bước 2.2: Tạo App Group ID (`group.com.vnspamshield.shared`)

1. Vào **Certificates, Identifiers & Profiles** → chọn **Identifiers** ở cột trái.
2. Bấm nút **`+`** (Register a New Identifier).
3. Chọn **App Groups** → bấm **Continue**.
4. Nhập thông tin:
   - **Description:** `VNSpamShield Shared Group`
   - **Identifier:** `group.com.vnspamshield.shared`
5. Bấm **Continue** → **Register**.

> **Lưu ý về tính duy nhất toàn cầu (Global Uniqueness):**
> Apple yêu cầu mọi **App Group ID** và **Bundle ID** phải là duy nhất trên toàn hệ thống Apple Developer. Nếu `group.com.vnspamshield.shared` hoặc `com.vnspamshield.app` báo đã có người khác đăng ký trước, hãy đổi thành tên miền/handle riêng của bạn — ví dụ:
> - App Group: `group.com.<ten-cua-ban>.vnspamshield.shared`
> - Bundle ID: `com.<ten-cua-ban>.vnspamshield`
> Sau đó truyền tương ứng vào `--app-group` và `--bundle-id` khi chạy script ở Bước 3.

### Bước 2.3: Đăng ký App IDs & gắn capability App Groups

Bạn có 2 lựa chọn tùy theo cách build:

- **Cách A (Khuyên dùng nếu build bằng Xcode trên Mac / Cloud Mac):**
  - Không cần tạo thủ công 16–26 App IDs trên web nếu bạn mở `VNSpamShield.xcodeproj` bằng Xcode đã đăng nhập Paid Apple ID với **Automatic Signing** (`CODE_SIGN_STYLE: Automatic`): Xcode sẽ tự đăng ký App IDs và cấp quyền App Group khi gặp `DEVELOPMENT_TEAM` + `.entitlements`.
  - Nếu muốn chắc chắn không lỗi khi build lần đầu, bạn chỉ cần tạo trước App Group ID ở Bước 2.2.

- **Cách B (Nếu build & ký hoàn toàn trên GitHub Actions / CI bằng Provisioning Profiles thủ công):**
  - Trong **Identifiers**, đăng ký từng **App ID** (loại **App**):
    - App chính: `com.vnspamshield.app` (hoặc `--bundle-id` bạn chọn)
    - `N` Extensions: `com.vnspamshield.app.ext1` .. `com.vnspamshield.app.ext15` (tối đa `.ext25`)
  - Ở mỗi App ID (cả App chính lẫn từng Extension), tích bật capability **App Groups** → bấm **Configure** → chọn **`group.com.vnspamshield.shared`** → **Save**.
  - Tạo Distribution / Development Provisioning Profiles tương ứng nếu dùng Manual Signing trong CI.

---

## 3. Chạy CLI `scripts/enable_paid_dev_mode.py`

Mở Terminal / PowerShell tại thư mục gốc dự án (`D:\gitlab\AntiSpam`), chạy lệnh sau (thay `AB12CD34EF` bằng Team ID thật của bạn):

### Ví dụ chuẩn (15 kênh = 30.000.000 số, có sao lưu cấu hình Free cũ)

```powershell
python scripts/enable_paid_dev_mode.py `
  --team-id AB12CD34EF `
  --app-group group.com.vnspamshield.shared `
  --shards 15 `
  --backup
```

### Ví dụ mở rộng tối đa 25 kênh (= 50.000.000 số) & đổi Bundle ID riêng

```powershell
python scripts/enable_paid_dev_mode.py `
  --project-root . `
  --team-id AB12CD34EF `
  --app-group group.com.tenban.vnspamshield.shared `
  --bundle-id com.tenban.vnspamshield `
  --shards 25 `
  --backup
```

### Xem trước không ghi file (`--dry-run`)

```powershell
python scripts/enable_paid_dev_mode.py --team-id AB12CD34EF --shards 15 --dry-run
```

### Bảng tham số của `scripts/enable_paid_dev_mode.py`

| Tham số | Bắt buộc | Mặc định | Mô tả |
| :--- | :---: | :--- | :--- |
| `--project-root` | Không | `.` | Đường dẫn thư mục gốc dự án VNSpamShield |
| `--team-id` | **Có** | — | Apple Developer Team ID (10 ký tự chữ/số) |
| `--app-group` | Không | `group.com.vnspamshield.shared` | App Group Identifier đã tạo trên Apple Developer Portal |
| `--shards` | Không | `15` | Số lượng CallKit Extensions (`6`..`25`, tương ứng `12M`..`50M` số) |
| `--bundle-id` | Không | `com.vnspamshield.app` | Bundle ID của app chính (extensions sẽ là `<bundle-id>.ext1..N`) |
| `--backup` | Không | Tắt | Sao lưu `project.yml`, `App/Info.plist`, `Extensions/` vào `Config/PaidDev/backup-*` |
| `--dry-run` | Không | Tắt | Kiểm tra hợp lệ và in kế hoạch thay đổi mà không sửa file |

---

## 4. Các thay đổi được script tạo ra

Khi chạy thành công (không có `--dry-run`), script thực hiện đồng bộ và idempotent:

1. **Tạo file `.entitlements` cho App và từng Extension:**
   - `App/VNSpamShield.entitlements`
   - `Extensions/Ext1/VNSpamShieldExt1.entitlements` .. `Extensions/ExtN/VNSpamShieldExtN.entitlements`
   - Mỗi file chứa `com.apple.security.application-groups` = `[<app-group>]`.
2. **Cập nhật `App/Info.plist`:**
   - Gán `VNAppGroupID` = `<app-group>`
   - Cập nhật `VNTotalShards` = `<N>`
3. **Cập nhật / tạo mới `Extensions/Ext1..N/Info.plist`:**
   - Giữ/chuẩn hóa `CFBundleDisplayName` = `VNSpamShield - Kênh 1` .. `VNSpamShield - Kênh N`
   - Gán `VNAppGroupID` = `<app-group>`
   - Gán `VNShardIndex` = `0 .. N-1`
   - Gán `VNTotalShards` = `<N>`
4. **Cập nhật `project.yml` sang cấu hình Paid Dev:**
   - Gắn `DEVELOPMENT_TEAM` và `CODE_SIGN_STYLE: Automatic` (gỡ bỏ `CODE_SIGNING_ALLOWED: "NO"`).
   - Gắn `CODE_SIGN_ENTITLEMENTS` cho `VNSpamShield` và cả `N` targets `VNSpamShieldExt1..N`.
   - Loại trừ `*.entitlements` khỏi Copy Bundle Resources của `VNSpamShield`.
   - Nhúng và ký (`embed: true`, `codeSign: true`) đủ `N` extensions vào app chính.

---

## 5. Build, Cài đặt & Xác minh sau khi nâng cấp

1. **Sinh lại Xcode project (trên macOS hoặc CI runner):**
   ```bash
   xcodegen generate --spec project.yml
   ```
2. **Build & Ký thật:**
   - **Qua Xcode (trên Mac / Mac cloud):** Mở `VNSpamShield.xcodeproj` → chọn scheme `VNSpamShield` → **Product → Archive** → **Distribute App** → chọn **TestFlight & App Store** (để phát hành riêng/nội bộ qua TestFlight) hoặc **Release Testing / Ad-Hoc** (để cài trực tiếp vào iPhone đã đăng ký UDID).
   - **Lưu ý nếu dùng `.github/workflows/build-ipa.yml`:** Workflow mặc định hiện kiểm tra `for i in 1 2 3 4 5 6` và build **unsigned** (`CODE_SIGNING_ALLOWED=NO`). Khi chuyển repo sang Paid Dev, bạn cần cập nhật vòng lặp kiểm tra `1..N` trong workflow và thêm bước nạp chứng chỉ `.p12` / App Store Connect API Key (hoặc bỏ cờ `CODE_SIGNING_ALLOWED=NO` kèm provisioning profile) nếu muốn xuất `.ipa` đã ký tự động từ GitHub Actions.
3. **Bật đủ `N` kênh trên iPhone:**
   - Vào **Cài đặt → Ứng dụng → Điện thoại → Chặn cuộc gọi & ID** và gạt bật đủ **`VNSpamShield - Kênh 1`** đến **`VNSpamShield - Kênh N`**.
   - Lưu ý: Với 15–25 kênh, bạn nên bật tuần tự từng kênh (iOS chỉ tải lại những kênh chứa số khi có dữ liệu; các kênh còn trống tải trong tích tắc).
4. **Kiểm tra Tier 1 App Group Sync:**
   - Mở **VNSpamShield** → thêm một đầu số thử hoặc giữ mặc định → bấm **Đồng bộ vào iPhone ngay**.
   - Kết quả thành công phải hiện badge xanh: **`Đã đồng bộ qua App Group`**.
   - *(Ghi chú nhỏ: Hai tiêu đề tĩnh `"Dung lượng 6 kênh CallKit"` và `"Trạng thái 6 Kênh CallKit trên iPhone"` trong UI SwiftUI vẫn giữ chữ "6" nếu bạn không sửa text trong `App/`, nhưng toàn bộ bộ đếm kênh `X / N`, thanh dung lượng `30.000.000` / `50.000.000` và quá trình nạp CallKit đều hoạt động đúng đủ `N` kênh).*

---

## 6. Quay lại chế độ Free Apple ID (nếu cần)

Nếu bạn chỉ thử nghiệm và chưa commit thay đổi Paid Dev lên Git, có thể khôi phục nguyên trạng bằng:

```powershell
# Khôi phục từ Git (nếu chưa commit)
git checkout -- project.yml App/Info.plist Extensions/
```

Hoặc khôi phục thủ công từ thư mục sao lưu `Config/PaidDev/backup-<timestamp>/` được tạo bởi cờ `--backup` (và xóa các file `.entitlements` + `Extensions/Ext7..N` mới tạo thêm).
