# Hướng dẫn bật tải trực tiếp 1 chạm từ Web (Không cần Sideloadly / TrollStore)

Hệ thống iOS (AMFI) bắt buộc mọi ứng dụng cài từ Safari hoặc App Store phải mang **chữ ký mã do Apple cấp phát**. Kho mã nguồn **VNSpamShield** đã tự động hóa toàn bộ quy trình đóng gói, ký đa extension CallKit (`codesign --generate-entitlement-der`), sinh `manifest.xml` chuẩn `text/xml` và phục vụ `VNSpamShield-Signed.ipa` trực tiếp không qua redirect 302.

Bạn chỉ cần thêm khóa ký một lần duy nhất vào GitHub Secrets theo 1 trong 2 cách dưới đây (làm hoàn toàn trên Windows, không cần máy Mac):

---

## Cách 1: Tự động đẩy lên TestFlight / App Store Connect (Khuyên dùng cho mọi iPhone công khai)

Phù hợp nhất khi muốn **bất kỳ người dùng iPhone nào** chỉ cần bấm 1 link web trên Safari (`https://testflight.apple.com/join/...` hoặc nút chính trên cửa hàng web) là cài và dùng ngay như App Store, không giới hạn UDID.

### Chuẩn bị (Tài khoản Apple Developer Program \$99/năm)
1. Đăng nhập **App Store Connect → Users and Access → Integrations → App Store Connect API → Generate API Key** (quyền `App Manager` hoặc `Admin`), tải về file `AuthKey_XXXXXX.p8`, ghi lại **Key ID**, **Issuer ID** và **Team ID** (10 ký tự trong Membership Apple Developer).
2. Tạo app mới trong **My Apps** trên App Store Connect với một Bundle ID duy nhất thuộc bạn (ví dụ `com.yourname.vnspamshield`).

### Cấu hình GitHub Actions Secrets & Variables
Vào **GitHub Repo → Settings → Secrets and variables → Actions**:
* **Repository secrets:**
  * `APPLE_TEAM_ID`: Team ID 10 ký tự của bạn
  * `ASC_KEY_ID`: Key ID của API Key `.p8`
  * `ASC_ISSUER_ID`: Issuer ID UUID
  * `ASC_PRIVATE_KEY_BASE64`: Chuỗi Base64 của file `.p8` (trên PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\...\AuthKey.p8"))`)
* **Repository variables:**
  * `APPLE_BUNDLE_ID`: Bundle ID bạn đã tạo trên App Store Connect (vd `com.yourname.vnspamshield`)
  * `APPLE_APP_GROUP`: App Group ID (vd `group.com.yourname.vnspamshield.shared`)
  * `TESTFLIGHT_PUBLIC_URL`: Link công khai sau khi bật External Testing trên TestFlight (`https://testflight.apple.com/join/...`)

Khi bạn đẩy code hoặc bấm **Run workflow**, GitHub Actions (`macos-latest`) sẽ tự kích hoạt App Groups, archive cả app + 9 CallKit extension và upload thẳng lên App Store Connect / TestFlight.

---

## Cách 2: Ký sẵn tự động ra file OTA cài trực tiếp qua Safari (`itms-services://`)

Phù hợp khi bạn có **chứng chỉ Apple Enterprise In-House** hoặc chứng chỉ **Ad-Hoc / Wildcard** (đã đăng ký UDID thiết bị hoặc ký dịch vụ).

### Yêu cầu quan trọng cho app có 9 CallKit Extension
* Do `VNSpamShield` chứa `VNSpamShield.app` và 9 extension con (`VNSpamShieldExt1`..`9`), chứng chỉ `.mobileprovision` phải thuộc một trong hai dạng:
  1. **Wildcard Provisioning Profile** (`*` hoặc `com.company.*`) — script [scripts/sign_ipa_ota.py](sign_ipa_ota.py) sẽ tự đổi Bundle ID app + 9 extension khớp prefix wildcard và gắn `embedded.mobileprovision` + DER entitlements vào cả 10 bundle.
  2. Hoặc nén file `.zip` chứa đủ `.mobileprovision` riêng lẻ cho app chính (`...`) và từng extension (`....ext1` đến `....ext9`).

### Cấu hình 3 bước trên Windows
1. Chạy công cụ mã hóa Base64 (không để file `.p12`/`.mobileprovision` vào thư mục repo):
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\encode_ota_secrets.ps1 `
     -P12Path "C:\DuongDan\chung-chi.p12" `
     -MobileProvisionPath "C:\DuongDan\wildcard.mobileprovision"
   ```
2. Vào **GitHub Repo → Settings → Secrets and variables → Actions → Repository secrets** thêm:
   * `IOS_P12_BASE64`: Chuỗi Base64 của `.p12`
   * `IOS_MOBILEPROVISION_BASE64`: Chuỗi Base64 của `.mobileprovision` (hoặc file `.zip` nhiều profile)
   * `IOS_P12_PASSWORD`: Mật khẩu mở khóa `.p12`
   * *(Tùy chọn Repository variable)* `IOS_CUSTOM_BUNDLE_ID`: Bundle ID chính nếu muốn ghi đè theo profile.
3. Chạy lại workflow **Build VNSpamShield Unsigned IPA**. Hệ thống sẽ tự động:
   * Dùng `/usr/bin/codesign --generate-entitlement-der` của Apple ký cả 10 bundle.
   * Phát hành `VNSpamShield-Signed.ipa` trực tiếp lên `gh-pages` (tránh lỗi redirect 302 trên iOS 17–27) và cập nhật `manifest.xml` (`text/xml`) + `ota-status.json`.
   * Tự động chuyển nút cam đầu trang cửa hàng web `https://antispam.lukhachyaros.workers.dev/` sang nút **Cài trực tiếp bằng Safari (`itms-services://`)**.

### Đồng bộ tự động lên Cloudflare Workers (Tùy chọn)
Nếu muốn GitHub Actions tự đẩy bản web mới nhất lên Worker `antispam` sau mỗi lần build, thêm vào **Repository secrets**:
* `CLOUDFLARE_API_TOKEN`: API Token có quyền **Workers Scripts: Edit**
* `CLOUDFLARE_ACCOUNT_ID`: Account ID Cloudflare của bạn (`3ab67e824e9cdfd1b6b66bfbbd134dc2`)
