# Hướng dẫn bật nút cài trực tiếp bằng Safari (OTA) như App Store

Mặc định, kho mã nguồn **VNSpamShield** cho phép mọi người dùng iPhone cài trực tiếp qua **SideStore / AltStore / Feather / TrollStore** mà không cần cắm Sideloadly mỗi lần cập nhật.

Nếu bạn là **chủ kho / nhà phát triển** và muốn người dùng cuối **chỉ cần nhấn 1 link trong Safari → iPhone hiện ngay popup `Cài đặt` giống hệt App Store** (không cần cài SideStore hay bất kỳ app trung gian nào), bạn có 2 cách kích hoạt hoàn toàn tự động dưới đây:

---

## Cách 1: Ký sẵn tự động trên GitHub Actions (Safari OTA `itms-services://`)

Cách này dùng chứng chỉ phân phối iOS (Ad-Hoc hoặc Apple Enterprise / chứng chỉ cá nhân đăng ký UDID / P12 mua dịch vụ) để ký file `VNSpamShield-Signed.ipa` trực tiếp trên máy chủ GitHub khi có bản build mới.

### Chuẩn bị
- File chứng chỉ `.p12` và mật khẩu của chứng chỉ.
- File hồ sơ cấp phép `.mobileprovision` tương ứng (nên dùng **Wildcard App ID** dạng `com.vnspamshield.*` để khớp cả app chính và 9 CallKit Extension).

### 3 bước kích hoạt
1. Trên Windows, mở PowerShell (tránh đặt file `.p12` hoặc `.mobileprovision` bên trong thư mục dự án) và chạy:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\encode_ota_secrets.ps1 `
     -P12Path "C:\DuongDan\chung-chi.p12" `
     -MobileProvisionPath "C:\DuongDan\ho-so.mobileprovision"
   ```
2. Mở mục **Settings → Secrets and variables → Actions → Repository secrets** trên GitHub:
   - Thêm secret `IOS_P12_BASE64`: dán chuỗi Base64 của file `.p12`.
   - Thêm secret `IOS_MOBILEPROVISION_BASE64`: dán chuỗi Base64 của file `.mobileprovision`.
   - Thêm secret `IOS_P12_PASSWORD`: nhập mật khẩu mở khóa `.p12`.
3. Chạy lại workflow **Build VNSpamShield Unsigned IPA** trong tab **Actions**. Workflow sẽ tự ký ra `VNSpamShield-Signed.ipa`, cập nhật `manifest.plist` và bật nút **"Cài trực tiếp bằng Safari"** trên trang web storefront.

---

## Cách 2: Phát hành qua TestFlight công khai (Giống App Store 100%)

Nếu bạn có tài khoản **Apple Developer (\$99/năm)**:

1. Đẩy bản build lên App Store Connect và bật **Public Link** cho nhóm External Testing trên **TestFlight** (dạng `https://testflight.apple.com/join/...`).
2. Vào **Settings → Secrets and variables → Actions → Variables** trên GitHub và thêm biến công khai:
   - Tên biến: `TESTFLIGHT_PUBLIC_URL`
   - Giá trị: `https://testflight.apple.com/join/MA_CUA_BAN`
3. Chạy lại workflow Build trên GitHub Actions. Cửa hàng web tự động hiển thị nút **Mở TestFlight** ngay ở nút chính đầu trang.

---

## Tùy chọn: Bật tên miền ngắn `github.io`

Workflow đã tự đẩy trang web cửa hàng lên nhánh `gh-pages`. Cửa hàng đã chạy ngay lập tức qua đường dẫn:
- `https://raw.githack.com/lukhachyaros/AntiSpam/gh-pages/index.html`

Nếu bạn muốn thêm đường dẫn ngắn `https://lukhachyaros.github.io/AntiSpam/`, vào **Settings → Pages** trên GitHub, chọn **Source = Deploy from a branch**, **Branch = `gh-pages`** và lưu lại.
