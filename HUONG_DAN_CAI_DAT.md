# Hướng dẫn Build & Cài đặt VNSpamShield (Windows + Free Apple ID + iPhone 12 Pro Max iOS 27)

Tài liệu này hướng dẫn từng bước từ lúc đóng gói file `.ipa` miễn phí trên đám mây (không cần máy Mac), cài lên **iPhone 12 Pro Max (iOS 27)** từ máy tính **Windows**, bật đủ 6 kênh chặn cuộc gọi và thiết lập tự gia hạn 7 ngày.

---

## Phần 1: Đưa project lên GitHub & Build `VNSpamShield-Unsigned.ipa`

Vì Windows không chạy được Xcode, ta sử dụng **GitHub Actions (`macos-latest`)** để biên dịch hoàn toàn miễn phí.

### Bước 1.1: Repository GitHub & Công cụ push nhanh

Mã nguồn dự án đã kết nối với repository GitHub: `https://github.com/lukhachyaros/AntiSpam`

Khi bạn chỉnh sửa mã nguồn hoặc đầu số trên Windows và muốn đẩy bản cập nhật lên GitHub để build lại `.ipa`, có thể dùng script chuẩn hóa sẵn:

```powershell
cd D:\gitlab\AntiSpam
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\push_to_github.ps1 `
  -RemoteUrl "https://github.com/lukhachyaros/AntiSpam.git" `
  -CommitMessage "Update VNSpamShield rules"
```

> **Mẹo:** Nếu repo gốc của bạn đặt trên GitLab (`origin`), script hỗ trợ tham số `-RemoteName github` để giữ nguyên `origin` trỏ GitLab (chạy `.gitlab-ci.yml` stage `validate`) và push song song sang remote `github` để build `.ipa` miễn phí trên GitHub Actions.

### Bước 1.2: Tải file `VNSpamShield-Unsigned.ipa`

- **Cách nhanh nhất (tải trực tiếp từ GitHub Releases):**
  - **Bản khuyên dùng (9 kênh × 460.000 số, tối ưu RAM cho iOS 27):** `https://github.com/lukhachyaros/AntiSpam/releases/latest/download/VNSpamShield-Unsigned.ipa`
  - **Bản dự phòng (6 kênh × 685.000 số — dùng khi Free Apple ID không còn đủ 3 slot App ID mới trong tuần):** `https://github.com/lukhachyaros/AntiSpam/releases/latest/download/VNSpamShield-6Kenh-Unsigned.ipa`
- **Hoặc tải từ GitHub Actions:**
  1. Vào tab **Actions** tại `https://github.com/lukhachyaros/AntiSpam/actions`.
  2. Mở lần chạy của workflow **Build VNSpamShield Unsigned IPA** (tự động chạy khi push lên `main`/`master`).
  3. Đợi khoảng 2–4 phút cho đến khi trạng thái chuyển xanh (`✓`), kéo xuống mục **Artifacts** và tải **`VNSpamShield-Unsigned`**, sau đó giải nén để lấy file `VNSpamShield-Unsigned.ipa`.

Trước khi nạp qua Sideloadly, bạn có thể kiểm tra nhanh tính toàn vẹn của file `.ipa` (đủ 6 extension và `default_rules.json`) ngay trong bộ nhớ bằng lệnh:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\sideload_preflight.ps1
```

### Bước 1.3: Build kèm danh sách đầu số tùy chỉnh ngay từ GitHub (`workflow_dispatch`)

Nếu muốn nhúng sẵn các đầu số mới hoặc whitelist trực tiếp vào file `.ipa` mà không cần sửa code thủ công:

1. Vào GitHub → tab **Actions** → chọn **Build VNSpamShield Unsigned IPA** ở cột bên trái.
2. Bấm nút **Run workflow**.
3. Điền các ô tùy chọn:
   - **`custom_prefixes`**: Nhập toàn bộ danh sách đầu số muốn chặn, cách nhau bằng dấu phẩy (ví dụ: `02489,02889,025889,02883,02499,0598` — tổng 5.100.000 số, 0 tràn kênh).
   - **`custom_whitelist`**: Nhập các số ngoại lệ không bao giờ bị chặn (nếu có).
4. Bấm **Run workflow**, đợi build xong và tải `VNSpamShield-Unsigned.ipa` mới từ GitHub Releases hoặc Artifacts.

---

## Phần 2: Cài `.ipa` lên iPhone 12 Pro Max từ Windows (Sideloadly / SideStore)

### Chuẩn bị trên Windows

1. Cài **Sideloadly** bản mới nhất cho Windows (từ trang chủ `sideloadly.io`).
2. Cài **iTunes** (khuyên dùng bản tải trực tiếp từ Apple, tránh bản Microsoft Store) và **iCloud** (bản tải trực tiếp từ Apple) để Windows có đủ driver kết nối iPhone và dịch vụ Anisette.
3. Cắm **iPhone 12 Pro Max** vào máy tính Windows bằng cáp Lightning và bấm **Tin cậy (Trust)** trên màn hình iPhone.

### Các bước cài bằng Sideloadly (Quan trọng!)

1. Mở **Sideloadly**, kiểm tra ô **iDevice** đã nhận đúng chiếc iPhone 12 Pro Max.
2. Kéo thả file **`VNSpamShield-Unsigned.ipa`** vào biểu tượng IPA.
3. Nhập **Free Apple ID** của bạn vào ô **Apple ID**.
4. Nhấn **`Advanced options`** và kiểm tra thật kỹ các thiết lập sau:
   - **TUYỆT ĐỐI KHÔNG tích** ô **`Remove App Extensions`** / **`Remove PlugIns`** (nếu tích chọn hoặc bật chế độ xóa extension, 6 kênh chặn `VNSpamShieldExt1..6.appex` sẽ bị xóa sạch và iPhone sẽ không hiện kênh chặn nào!).
   - Giữ nguyên **Signing Mode: Normal** và chế độ Anisette mặc định.
   - Không cần đổi Bundle ID thủ công (Sideloadly tự gắn hậu tố Team ID cho Free Apple ID; app đã tự động quét extension theo `builtInPlugInsURL` nên hoàn toàn tương thích).
5. Bấm **Start**, nhập mật khẩu Apple ID và mã xác thực 2FA nếu được hỏi, đợi báo **`Done`** trên Sideloadly.

> ⚠️ **Cảnh báo giới hạn 10 App IDs / 7 ngày của Free Apple ID:**
> - Bản mặc định (`VNSpamShield-Unsigned.ipa`) dùng **10 App IDs** (1 App chính + 9 CallKit Extensions, tối ưu `460.000` số/kênh để không vượt giới hạn RAM ~15–24 MB trên iOS 27). Nếu bạn đã cài app khác tuần này và hết slot App ID mới, hãy dùng bản dự phòng `VNSpamShield-6Kenh-Unsigned.ipa` (`7 App IDs`, `685.000` số/kênh).
> - Apple giới hạn mỗi tài khoản Free Apple ID chỉ được đăng ký tối đa **10 App IDs mới trong vòng 7 ngày** (kể cả khi bạn xóa app khỏi iPhone, App ID đó vẫn tính slot cho đến hết 7 ngày) và tối đa **3 app sideload hoạt động cùng lúc**.
> - Trong tuần cài `VNSpamShield`, **không cài thêm app sideload khác** để tránh lỗi hết hạn mức App ID. Khi cập nhật phiên bản `.ipa` mới của `VNSpamShield`, hãy cài đè bằng **cùng một Apple ID** để tái sử dụng các App IDs cũ, không tốn thêm slot.

### Lưu ý nếu bạn dùng SideStore thay cho Sideloadly

Nếu cài bằng **SideStore** trực tiếp trên iPhone:
- Khi SideStore hỏi tùy chọn App Extensions lúc cài `.ipa`, **bắt buộc chọn giữ lại toàn bộ App Extensions** (không chọn bỏ extensions).
- SideStore + app cần refresh dùng VPN nội bộ (WireGuard/StosVPN), đồng thời vẫn chịu chung giới hạn **3 app hoạt động** và **10 App IDs / 7 ngày** của Free Apple ID (bản thân SideStore đã chiếm 1–2 App IDs, nên cần cân đối tổng App IDs không vượt 10).

---

## Phần 3: Kích hoạt trên iPhone 12 Pro Max (iOS 27)

Sau khi Sideloadly báo `Done`, thực hiện lần lượt 3 bước trên iPhone 12 Pro Max:

### Bước 3.1: Tin cậy chứng chỉ nhà phát triển

1. Vào **Cài đặt (Settings)** → **Cài đặt chung (General)** → **Quản lý VPN & Thiết bị (VPN & Device Management)**.
2. Chạm vào **Apple ID** của bạn → bấm **Tin cậy (Trust)** → xác nhận **Tin cậy**.

### Bước 3.2: Bật Chế độ Nhà phát triển (Developer Mode) nếu iOS yêu cầu

1. Vào **Cài đặt** → **Quyền riêng tư & Bảo mật (Privacy & Security)** → kéo xuống cuối chọn **Chế độ Nhà phát triển (Developer Mode)**.
2. Gạt **BẬT** → iPhone yêu cầu khởi động lại → sau khi máy lên nguồn, bấm **Bật (Turn On)** và nhập mật mã khóa màn hình.

### Bước 3.3: Bật đủ các kênh chặn cuộc gọi CallKit

1. Mở **Cài đặt (Settings)** → **Ứng dụng (Apps)** → **Điện thoại (Phone)** → **Chặn cuộc gọi & ID (Call Blocking & Identification)**.
   *(Nếu iOS 27 đổi vị trí menu, bạn có thể kéo xuống trên màn hình Cài đặt và gõ **`Chặn cuộc gọi`** vào ô tìm kiếm để vào thẳng).*
2. Gạt **BẬT (màu xanh)** đủ các kênh dưới mục `VNSpamShield`:
   - `Kênh 1` đến `Kênh 9` (với bản mặc định 9 kênh × 460.000 số) hoặc `Kênh 1` đến `Kênh 6` (nếu dùng bản dự phòng 6 kênh × 685.000 số).
3. Mở ứng dụng **VNSpamShield** trên màn hình chính:
   - Tab **Đầu số chặn** sẽ hiển thị **`Kênh bật: 9 / 9`** (hoặc `6 / 6`) và **4.100.000 số** đang bảo vệ.
   - Mở tab **Kiểm tra & Ngoại lệ**, nhập thử `02489123456` để thấy thông báo **`SẼ BỊ CHẶN TỰ ĐỘNG tại Kênh 1`**.

---

## Phần 4: Cách thêm / sửa đầu số mới sau khi đã cài

Sau khi cài app lên iPhone, bạn có 2 cách cập nhật đầu số mới hoặc số ngoại lệ:

### Cách 1: Thử đồng bộ trực tiếp ngay trong app

1. Trong tab **Đầu số chặn**, bấm **`+ Thêm đầu số`**, **`Nhập hàng loạt`**, hoặc **`Gợi ý đầu số VN`** (hoặc thêm số vào Whitelist ở tab **Kiểm tra & Ngoại lệ**).
2. Bấm nút **`Đồng bộ vào iPhone ngay`**.
3. Nếu thiết bị/phiên bản iOS cho phép kết nối Local Sync Bridge (`127.0.0.1:48921`) giữa app và extension, app sẽ hiện badge xanh **`Đã đồng bộ trực tiếp (X/6 kênh)`** — mọi thay đổi có hiệu lực ngay lập tức!

### Cách 2: Khi iOS chặn sandbox IPC trên Free Apple ID (2 phút qua GitHub Actions)

Trên một số bản iOS với chứng chỉ Free Apple ID không có App Group, iOS sandbox có thể chặn CallKit Extension mở socket loopback tới app khi reload. Khi đó app sẽ báo rõ: **`iOS Free Apple ID chặn đồng bộ trực tiếp`**. Để cập nhật chắc chắn 100%:

1. Ngay trên thẻ thông báo trong app (hoặc vào tab **Kênh & Cài đặt**), bấm **`Sao chép cấu hình JSON`** (hoặc **`Xuất file JSON (default_rules.json)`**).
2. Bạn có thể chọn một trong hai thao tác nhanh sau trên GitHub:
   - **Nhanh nhất (~2 phút, không cần sửa file):** Vào GitHub → **Actions** → **Build VNSpamShield Unsigned IPA** → **Run workflow** → dán danh sách đầu số mới vào `custom_prefixes` (ví dụ `02489,02889,025889,02883,02499,0598`) → tải `.ipa` mới về.
   - **Hoặc giữ đầy đủ ghi chú & Whitelist từ JSON đã sao chép:** Mở file `Config/default_rules.json` trên GitHub, dán đè nội dung JSON vừa sao chép rồi **Commit changes** → GitHub Actions tự động build ra `.ipa` mới.
3. Cài đè file `VNSpamShield-Unsigned.ipa` mới lên iPhone bằng **Sideloadly với cùng Apple ID** (không cần xóa app cũ, không mất slot App ID). Extension tự nhận bản `default_rules.json` có `updatedAt`/`revision` mới hơn ngay lập tức.

---

## Phần 5: Thiết lập tự động gia hạn 7 ngày (Sideloadly Wi-Fi Auto-Refresh)

App cài bằng Free Apple ID có thời hạn chứng chỉ **7 ngày**. Nếu quá 7 ngày không gia hạn, app sẽ không mở được và CallKit có thể ngừng hoạt động. Hãy bật tự động gia hạn trên Windows:

1. **Bật đồng bộ Wi-Fi cho iPhone trên Windows:**
   - Cắm iPhone vào Windows một lần qua cáp, mở **iTunes** (hoặc **Apple Devices**), vào trang thiết bị iPhone 12 Pro Max → tích chọn **`Sync with this iPhone over Wi-Fi`** (Đồng bộ hóa iPhone qua Wi-Fi) → bấm **Apply**.
2. **Bật Sideloadly Daemon Auto-Refresh:**
   - Mở **Sideloadly** trên Windows (hoặc nhấp chuột phải vào biểu tượng Sideloadly ở khay hệ thống / System Tray góc phải thanh Taskbar).
   - Đảm bảo tùy chọn **Automatic Refresh / Wi-Fi Auto-Refresh** đang bật cho iPhone 12 Pro Max.
3. **Cách hoạt động hàng ngày:**
   - Chỉ cần máy tính Windows đang mở (chạy nền Sideloadly Daemon) và iPhone 12 Pro Max kết nối chung mạng Wi-Fi (đặc biệt khi đang cắm sạc), Sideloadly sẽ tự động ký gia hạn lại 7 ngày trong nền trước khi chứng chỉ hết hạn — bạn gần như không bao giờ phải cắm dây lại.

> **Lưu ý:** Nếu đi công tác dài ngày không mang theo máy tính Windows, bạn có thể cân nhắc chuyển sang dùng **SideStore** trên iPhone (refresh qua VPN nội bộ khi có Wi-Fi) hoặc gia hạn thủ công khi về nhà bằng cách chạy lại Sideloadly với cùng Apple ID.
