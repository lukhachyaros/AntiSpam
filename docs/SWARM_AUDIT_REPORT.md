# Báo Cáo Kiểm Định Hệ Thống Swarm — VNSpamShield

- **Thời điểm tổng hợp**: `2026-12-17`
- **Repository**: `D:\gitlab\AntiSpam`
- **Mục tiêu kỹ thuật**: `Swift 5.9`, `IPHONEOS_DEPLOYMENT_TARGET: 16.0`, CallKit 6 shards (`12,000,000` số), build unsigned IPA trên GitHub Actions / GitLab CI và cài đặt qua Sideloadly cho **iPhone 12 Pro Max (iOS 27, Free Apple ID)**.
- **Kết luận tổng thể**: **PASS (`5/5` hạng mục kiểm định đạt PASS — `0` P0, `0` P1, `12` P2 không chặn build/release)**.

---

## 1. Tóm tắt điều hành (Executive Summary)

| Hạng mục | Auditor | Board Ref | Kết quả | P0 | P1 | P2 | Tóm tắt trọng tâm |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Swift 5.9 & iOS 16.0 Static Compiler | `swift-typechecker` | `#12` | **PASS** | 0 | 0 | 2 | Biên dịch chuẩn Swift 5.9 / iOS 16.0; không dùng API iOS 17+; `Tests/` tồn tại; `Shared/` & `CallDirectoryExtension/` cô lập hoàn toàn. |
| CallKit, Memory Safety & Sandbox | `callkit-verifier` | `#8` | **PASS** | 0 | 0 | 1 | Thác tải 4 tầng async không khóa main thread; O(1) streaming `autoreleasepool(10_000)`; quét `.appex` động; loopback `127.0.0.1` thread-safe. |
| XcodeGen, CI/CD, Manifest & Assets | `ci-packaging-auditor` | `#9` | **PASS** | 0 | 0 | 2 | `project.yml`, 7 `Info.plist`, `default_rules.json` (5 prefix, RFC3339 không fractional seconds), CI workflows, và `AppIcon-1024.png` hợp lệ. |
| VN Numbering Math & Sharding | `vn-math-verifier` | `#10` | **PASS** | 0 | 0 | 3 | `benchmark_sharding.py` PASS cả 4 scenarios (`rc=0`); 5 prefix mặc định = `4,100,000` số trên Shard 0..2, strict ascending, 0 trùng lặp. |
| Windows Tooling & iOS 27 Docs QA | `windows-tooling-qa` | `#11` | **PASS** | 0 | 0 | 4 | Tất cả 8 file scripts/docs tồn tại; `.ps1` parser & `.py --help`/`--dry-run` PASS; Paid-Dev opt-in an toàn cho Free Apple ID. |
| **Tổng cộng** | **5/5 Auditors** | `#8–#12` | **PASS** | **0** | **0** | **12** | **Không có blocker P0/P1; sẵn sàng build IPA & sideload.** |

---

## 2. Kết quả kiểm định chi tiết theo từng mảng

### 2.1. Swift 5.9 & iOS 16.0 Static Compiler Audit (`swift-typechecker`, `#12`) — **PASS**

1. **Tương thích Swift 5.9 & iOS 16.0 (`project.yml:6,11-12`) — PASS**:
   - `IPHONEOS_DEPLOYMENT_TARGET: "16.0"` và `SWIFT_VERSION: "5.9"`.
   - Không sử dụng API chỉ có trên iOS 17+ (`@Observable`, `.onChange` 2 tham số, `ContentUnavailableView`, `.symbolEffect`).
   - Toàn bộ 6 modifier `.onChange` dùng cú pháp 1 tham số iOS 14+ (`App/VNSpamShieldApp.swift:11`, `App/RulesView.swift:670,673,676`, `App/WhitelistAndTestView.swift:469`, `App/SettingsView.swift:471`).
   - `NavigationStack`, `LabeledContent`, `.scrollDismissesKeyboard(.interactively)`, `ShareLink` / `SharePreview("default_rules.json")` tương thích iOS 16.0+.
2. **Đồng bộ symbol & chữ ký hàm trên toàn bộ 12 file Swift (+ `Tests/`) — PASS**:
   - Toàn bộ type, initializer, property, hằng số static và signature khớp chính xác giữa `Shared/Models.swift`, `Shared/PhoneRangeEngine.swift`, `Shared/SnapshotStore.swift`, `CallDirectoryExtension/CallDirectoryHandler.swift`, `App/ExtensionDiscovery.swift`, `App/LocalSyncServer.swift`, `App/SpamShieldViewModel.swift`, `App/VNSpamShieldApp.swift`, `App/ContentView.swift`, `App/RulesView.swift`, `App/WhitelistAndTestView.swift`, `App/SettingsView.swift`.
   - Kiểm tra `switch` đầy đủ trường hợp trên `NumberCheckResult` (`App/WhitelistAndTestView.swift:122-282`), `SyncChannelUsed` (`App/RulesView.swift:316-382`), `ExtensionEnabledState` (`App/SettingsView.swift:146-155`), và `CXErrorCodeCallDirectoryManagerError.Code` (`App/SpamShieldViewModel.swift:589-610`).
3. **Import & phạm vi helper trong `App/*.swift` — PASS**:
   - `import UIKit` có mặt đầy đủ tại 3 file dùng `UIPasteboard` / `UIColor` (`App/RulesView.swift:2`, `App/WhitelistAndTestView.swift:2`, `App/SettingsView.swift:2`).
   - `App/LocalSyncServer.swift:1-2` import `Foundation, Network`; `App/SpamShieldViewModel.swift:1-3` import `CallKit, Foundation, SwiftUI`.
   - Không trùng top-level helper nội bộ: `formatVNNumber` / formatters tại `App/RulesView.swift:4-26` là file-`private`, còn tại `App/WhitelistAndTestView.swift:378-389` và `App/SettingsView.swift:370-385` là `private` struct members.
4. **Cô lập `Shared/` & `CallDirectoryExtension/` — PASS**:
   - `Shared/Models.swift:1`, `Shared/PhoneRangeEngine.swift:1`, `Shared/SnapshotStore.swift:1` chỉ import `Foundation`.
   - `CallDirectoryExtension/CallDirectoryHandler.swift:1-2` chỉ import `Foundation` và `CallKit`. Tuyệt đối không có `SwiftUI`/`UIKit` hay app-only APIs.
5. **Trạng thái `Tests/` — EXISTS**:
   - `Tests/PhoneRangeEngineTests.swift` (`608` dòng, `Foundation` + `XCTest`) tồn tại trên đĩa và khớp target `VNSpamShieldTests` (`project.yml:182-198`).

---

### 2.2. CallKit, Memory Safety & iOS Sandbox Verification (`callkit-verifier`, `#8`) — **PASS**

1. **Principal class & `Extensions/Ext1..6/Info.plist` — PASS**:
   - `CallDirectoryExtension/CallDirectoryHandler.swift:7-8` khai báo `@objc(VNCallDirectoryHandler)` trên lớp con `CXCallDirectoryProvider`.
   - Cả 6 file `Extensions/Ext1..6/Info.plist` (kiểm tra qua `plistlib`) đều có `NSExtensionPrincipalClass = VNCallDirectoryHandler` (`:32-33`), `NSExtensionPointIdentifier = com.apple.callkit.call-directory` (`:30-31`), `NSAllowsLocalNetworking = true` (`:25-26`), `VNShardIndex = 0..5` (`:35-36`), `VNTotalShards = 6` (`:37-38`).
2. **Không import SwiftUI/UIKit trong Extension/Shared — PASS**:
   - Xác nhận nhất quán với `swift-typechecker`: chỉ dùng `Foundation` (`Shared/*`) và `Foundation` + `CallKit` (`CallDirectoryExtension/CallDirectoryHandler.swift:1-2`).
3. **Thác tải 4 tầng bất đồng bộ, CallKit incremental & an toàn bộ nhớ (OOM) — PASS**:
   - `CallDirectoryExtension/CallDirectoryHandler.swift:40-92`:
     - **Tier 1 (App Group)**: được bảo vệ bởi kiểm tra khóa `VNAppGroupID` tại `Shared/SnapshotStore.swift:109-123` nên Free Apple ID không bao giờ gọi `containerURL`.
     - **Tier 2 (Local HTTP IPC)**: `URLSession` ephemeral bất đồng bộ tới `127.0.0.1:48921` (`timeoutIntervalForRequest = 1.5`, `timeoutIntervalForResource = 2.5`, `waitsForConnectivity = false`, `defer { session.finishTasksAndInvalidate() }` tại `:61-70`). Không dùng `DispatchSemaphore` trong `CallDirectoryExtension/`.
     - **Tier 3**: Cache `Application Support`.
     - **Tier 4**: `default_rules.json` đóng gói sẵn trong bundle.
   - `CallDirectoryExtension/CallDirectoryHandler.swift:111-113`: xử lý `context.isIncremental` -> `context.removeAllBlockingEntries()`.
   - `CallDirectoryExtension/CallDirectoryHandler.swift:9,102,117-146`: stream dải số từ `RangePartitioner.buildPlan` trên serial `streamQueue` với `autoreleasepool` mỗi `10_000` entries, bộ nhớ `O(1)` (không bung mảng số), bảo vệ thứ tự tăng nghiêm ngặt (`number > lastInserted`) và tràn `Int64.max`.
4. **Phát hiện Extension động (tương thích Sideloadly rewrite Bundle ID) — PASS**:
   - `App/ExtensionDiscovery.swift:27-106` quét `bundle.builtInPlugInsURL` tìm `.appex` (`:28-44`), đọc `CFBundleIdentifier` và `VNShardIndex` động (`:51-88`). Không hardcode bundle ID extension trong `App/`, `CallDirectoryExtension/`, hay `Shared/`.
5. **LocalSyncServer loopback & HTTP/1.1 — PASS (1 P2)**:
   - `App/LocalSyncServer.swift:57-66` bind chặt chẽ vào `.ipv4(.loopback)` (`127.0.0.1`) với `allowLocalEndpointReuse = true` (bỏ `NWListener(on:)` thừa).
   - `App/LocalSyncServer.swift:26,34-38,52-55,201-205` dùng `NSLock` bảo vệ `ackedShardSet`/`ackedShards`, `payloadData`, `listener`, và `activeConnections`; `stop()` (`:121-137`) gọi `cancel()` bên ngoài lock.
   - `App/LocalSyncServer.swift:211-222` trả về `HTTP/1.1 200 OK`, `Content-Length` đúng byte, `Connection: close`, đóng kết nối sau `.contentProcessed`.

---

### 2.3. XcodeGen, CI/CD, Manifest & Asset Packaging Audit (`ci-packaging-auditor`, `#9`) — **PASS**

1. **YAML & XcodeGen (`project.yml`) — PASS (1 P2)**:
   - `yaml.safe_load` PASS trên `project.yml`, `.github/workflows/build-ipa.yml`, `.gitlab-ci.yml`.
   - Target `VNSpamShield` (`project.yml:21-66`): nguồn `App` loại trừ `Info.plist` (`:25-27`); cả 6 extension `VNSpamShieldExt1..6` khai báo `embed: true`, `codeSign: false` (`:48-66`).
   - Targets `VNSpamShieldExt1..6` (`project.yml:68-180`): `type: app-extension`, `PRODUCT_BUNDLE_IDENTIFIER: com.vnspamshield.app.ext1..6`, `INFOPLIST_FILE: Extensions/Ext1..6/Info.plist`, `GENERATE_INFOPLIST_FILE: NO`, `APPLICATION_EXTENSION_API_ONLY: YES`, `SKIP_INSTALL: YES`.
   - Target `VNSpamShieldTests` (`project.yml:182-198`): `GENERATE_INFOPLIST_FILE: YES`, `TEST_HOST: ""`, `BUNDLE_LOADER: ""`, đính kèm `Config/default_rules.json` (`:188-189`); khớp `Tests/PhoneRangeEngineTests.swift`.
   - An toàn Free Apple ID: `0` file `.entitlements` trên đĩa, không có `CODE_SIGN_ENTITLEMENTS` trong `project.yml`, chuỗi `application-groups` chỉ xuất hiện trong comment (`project.yml:43-47`).
2. **Toàn bộ 7 file `Info.plist` (`plistlib.load`) — PASS**:
   - `App/Info.plist:1-48`: XML hợp lệ, `CFBundleDisplayName = VNSpamShield`, `NSAllowsLocalNetworking = True` (`:25-29`), `VNTotalShards = 6` (`:45-46`), không có `VNAppGroupID`.
   - `Extensions/Ext1..6/Info.plist:1-40`: cả 6 XML hợp lệ, `CFBundleDisplayName = "VNSpamShield - Kênh 1..6"`, `NSAllowsLocalNetworking = True` (`:23-27`), `NSExtensionPointIdentifier = com.apple.callkit.call-directory` (`:30-31`), `NSExtensionPrincipalClass = VNCallDirectoryHandler` (`:32-33`), `VNShardIndex = 0..5` (`:35-36`), `VNTotalShards = 6` (`:37-38`).
3. **`Config/default_rules.json:1-44` — PASS**:
   - JSON hợp lệ khớp `Shared/Models.swift:3-74` (`schemaVersion = 1`, `revision = 1`, `maxEntriesPerShard = 2000000`, `whitelist = []`).
   - Đúng 5 rule đang bật (`isEnabled: true`): `02489`, `02889`, `025889`, `02883`, `02499`.
   - Cả 5 `id` đều là UUID hợp lệ (`uuid.UUID` PASS); `updatedAt` và mọi `createdAt` đều là `"2026-12-17T00:00:00Z"` khớp `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$` (không có fractional seconds, tương thích `JSONDecoder.iso8601`).
4. **GitHub Actions (`.github/workflows/build-ipa.yml`) & GitLab CI (`.gitlab-ci.yml`) — PASS (1 P2)**:
   - `.github/workflows/build-ipa.yml:40-65`: input `workflow_dispatch` (`CUSTOM_PREFIXES`, `CUSTOM_WHITELIST`) truyền qua `env:` và `subprocess.run(cmd, check=True)` dạng arg list (không có lỗ hổng shell injection).
   - `:67-85`: kiểm tra định dạng timestamp `YYYY-MM-DDTHH:MM:SSZ` của `default_rules.json`.
   - `:93-142`: tra cứu động `xcrun simctl list devices available -j` lấy simulator iPhone mới nhất `>= iOS 16.0`, xuất ra `GITHUB_ENV` (`SIM_UDID`, `SIM_NAME`).
   - `:144-196`: chạy `xcodebuild test` (`CODE_SIGNING_ALLOWED=NO`), build Release `iphoneos` unsigned, xác minh `$APP_DIR/default_rules.json`, `$APP_DIR/PlugIns`, đủ 6 `VNSpamShieldExt{1..6}.appex` và `$EXT_BUNDLE/default_rules.json` trước khi đóng gói `VNSpamShield-Unsigned.ipa`.
   - `.gitlab-ci.yml:16-134`: job `validate_project` (`py_compile`, `--help`, JSON/UUID/RFC3339) + manual `macos` job `build_ios_ipa` với cơ chế kiểm tra tương đương.
5. **Assets & Python packaging scripts — PASS**:
   - `Resources/Assets.xcassets/Contents.json`, `AccentColor.colorset/Contents.json`, `AppIcon.appiconset/Contents.json`: JSON hợp lệ.
   - `Resources/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png`: tồn tại (`154,751` bytes), chữ ký PNG & CRC các chunk (`IHDR`/`IDAT`/`IEND`) hợp lệ, `1024x1024`, 8-bit `color_type = 2` (opaque RGB không alpha, chuẩn `actool`), giải nén IDAT = `3,146,752` bytes.
   - `scripts/generate_icon.py` & `scripts/update_default_rules.py`: `py_compile` PASS (`rc = 0`); `update_default_rules.py --help` PASS (`rc = 0`) và xuất UTC `%Y-%m-%dT%H:%M:%SZ` (`:131-133`).

---

### 2.4. Vietnamese Phone Numbering Math & CallKit Sharding Verification (`vn-math-verifier`, `#10`) — **PASS**

1. **Thực thi `scripts/benchmark_sharding.py` (`803` dòng) — EXISTS & PASSED (`exit code 0`)**:
   Kết quả chạy `python D:\gitlab\AntiSpam\scripts\benchmark_sharding.py`:
   - **Scenario 1 (Default 5 Prefixes @ `2,000,000`/shard)**: `Config/default_rules.json` `synced=True`; Requested / Assigned / Overflow = `4,100,000 / 4,100,000 / 0`; Shards = `[S0:2,000,000, S1:2,000,000, S2:100,000, S3:0, S4:0, S5:0]`; Latency = `0.126 ms`; Invariants = **PASS** (stream checked = `4,100,000`, min = `842489000000`, max = `842889999999`).
   - **Scenario 2 (Overflow `+059` 10M)**: `14,100,000 / 12,000,000 / 2,100,000`; Shards = `[S0..S5: 2,000,000 mỗi shard]`; Latency = `0.103 ms`; Invariants = **PASS** (ranges = `7`, min = `84590000000`, max = `842499999999`).
   - **Scenario 3 (Stress: 50 prefix chồng lấn/lồng nhau + 1,000 whitelist holes biên/ngẫu nhiên)**: Raw -> Merged -> Split = `50 -> 9 -> 1001`; Applied Whitelist Holes = `1,000`; `9,099,000 / 9,099,000 / 0`; Shards = `[S0..S3:2,000,000, S4:1,099,000, S5:0]`; tổng thời gian lập kế hoạch = `3.753 ms`; Invariants = **PASS** (duyệt toàn bộ stream `9,099,000` số trong `1232.1 ms`; `curr > prev`, `0` chồng lấn, `0` rò rỉ whitelist).
   - **Scenario 4 (Safe Mode caps 1M / 1.5M / 2M)**: `ALL BENCHMARK SCENARIOS AND INVARIANTS PASSED`.

2. **Phân bổ toán học 5 prefix mặc định (`Config/default_rules.json:6-41`, `Shared/PhoneRangeEngine.swift:394-518`) — PASS**:

   | Prefix | Dải E.164 (`Int64`) | Số lượng | Phân bổ vào Shard |
   | :--- | :--- | :---: | :--- |
   | `02489` | `842489000000..842489999999` | `1,000,000` | Shard 0 (`1,000,000`) |
   | `02499` | `842499000000..842499999999` | `1,000,000` | Shard 0 (`1,000,000`) — đủ `2,000,000` |
   | `025889` | `842588900000..842588999999` | `100,000` | Shard 1 (`100,000`) |
   | `02883` | `842883000000..842883999999` | `1,000,000` | Shard 1 (`1,000,000`) |
   | `02889` | `842889000000..842889999999` | `1,000,000` | Shard 1: `842889000000..842889899999` (`900,000`) + Shard 2: `842889900000..842889999999` (`100,000`) |
   | **Tổng** | **Shard 0..2 active; Shard 3..5 = `0`** | **`4,100,000`** | **Overflow = `0` / Sức chứa `12,000,000`**, biên tách `842889899999 < 842889900000` tăng dần nghiêm ngặt. |

3. **Quy tắc số Việt Nam & presets — PASS**:
   - Cố định `02x`: `Shared/PhoneRangeEngine.swift:186-187` gán `totalDomesticDigits = 11` -> bỏ `0`, thêm `84` (`:205-207`) = `12` số E.164 (`842...`). `areaCodes4` (`:7-68`, `61` mã) + `areaAndMobileCodes3` (`024`, `028`, `:74-75`) bao phủ đủ `63` tỉnh/thành.
   - Di động `03/05/07/08/09`: `isMobilePrefix` (`:368-374`) -> `totalDomesticDigits = 10` (`:188-189`) = `11` số E.164 (`84[35789]...`).
   - Toàn bộ `19` presets trong `Config/vn_spam_presets.json:40-269` và `12` presets trong `Shared/Models.swift:126-198` có `domesticLength` và `estimatedCount` khớp toán học `100%` (`0` sai lệch).
4. **Edge cases trong `Shared/PhoneRangeEngine.swift` — PASS (3 P2)**:
   - Gộp dải (`:413-431`): sort `(start, end)`, gộp trùng (`range.start <= last.end`) và kề nhau (`range.start == last.end + 1`); `last.end <= 15` chữ số (`< 10^15 << Int64.max`), không tràn `Int64`.
   - Trừ whitelist (`:434-462`): khử trùng bằng `Set` + sort; bỏ qua hole `< range.start`; `if whitelisted > cursor` tránh dải đảo ngược tại biên `start` hoặc nhiều hole liên tiếp; `cursor = whitelisted + 1` + `if cursor <= range.end` cắt sạch biên `end`.
   - Phân shard & overflow (`:396-402,473-500,546-573`): kẹp cap trong `100_000...2_000_000`, `shardCount = max(1, totalShards)`, theo dõi chính xác `overflowEntries`, và `evaluateNumber` binary search (`:558-573`) phân biệt rõ `.blocked` vs `.overflowNotBlocked`.
   - Parse wildcard `x/X/*/#` (`:4,129-165,200-214`): bắt buộc wildcard nằm liên tiếp ở cuối (`:153-157`), `+` chỉ ở vị trí 0 (`+84`), từ chối `00...` (`:167`), yêu cầu `>= 3` chữ số cố định (`:176`) và `count <= totalDomesticDigits` (`:200`).

---

### 2.5. Windows Tooling & iOS 27 Free Apple ID Documentation QA (`windows-tooling-qa`, `#11`) — **PASS**

1. **Kiểm kê file (đủ `8/8` file, `0` pending) & kiểm tra cú pháp/CLI chỉ đọc — PASS**:
   - `scripts/push_to_github.ps1` (`638` dòng): `System.Management.Automation.Language.Parser::ParseFile` **PASS** (`3171` tokens, `0` lỗi); `-DryRun` **PASS** (`exit 0`).
   - `scripts/sideload_preflight.ps1` (`961` dòng): `Parser::ParseFile` **PASS** (`5456` tokens, `0` lỗi); kiểm thử in-memory `ConvertFrom-PlistBytes` (XML + binary `bplist00` UTF-16BE) & `Get-RulesSummary` **PASS** dưới `Set-StrictMode -Version Latest` (exit `1` khi chưa có file `.ipa` trên đĩa).
   - `scripts/import_preset_pack.py` (`685` dòng): `--help` **PASS** (`exit 0`); `--list` **PASS** (`exit 0`, báo cáo `4,100,000/12,000,000` active); `--merge-pack` bắt buộc `--output` và khóa bảo vệ `PROTECTED_DEFAULT_RULES` (`:27,526-539`).
   - `scripts/enable_paid_dev_mode.py` (`516` dòng): `--help` **PASS** (`exit 0`); `--team-id AB12CD34EF --shards 15 --dry-run` **PASS** (`exit 0`); `render_paid_dev_project_yml` qua `yaml.safe_load` hợp lệ cho `6`, `15`, và `25` shards.
   - Tài liệu hiện có: `Config/PaidDev/README_PAID_DEV.md` (`169` dòng), `HUONG_DAN_CAI_DAT.md` (`144` dòng), `README.md` (`101` dòng), `PROJECT_CONTEXT.md` (`90` dòng).
2. **Độ chính xác của `HUONG_DAN_CAI_DAT.md` & `README.md` — PASS (kèm P2)**:
   - Luồng Windows + GitHub Actions (`macos-latest`, `Build VNSpamShield Unsigned IPA`, artifact `VNSpamShield-Unsigned`) & Sideloadly/SideStore: `HUONG_DAN_CAI_DAT.md:7-75`, `README.md:3,14,82`.
   - Ngân sách Free Apple ID `7/10` App IDs (`1 + 6 = 7`), giới hạn `3` app đồng thời, cập nhật đè cùng Apple ID và Sideloadly Wi-Fi Auto-Refresh 7 ngày: `HUONG_DAN_CAI_DAT.md:66-69,132-144`, `README.md:10`.
   - Hướng dẫn **iPhone 12 Pro Max iOS 27**: Trust cert, Developer Mode (`:83-91`), `Settings -> Apps -> Phone -> Call Blocking & Identification` bật đủ `VNSpamShield - Kênh 1..6` (`:93-106`, khớp `Extensions/Ext1..6/Info.plist`, `App/RulesView.swift`, `App/WhitelistAndTestView.swift`): `HUONG_DAN_CAI_DAT.md:83-106`, `README.md:9,61,65`.
   - Cơ chế đồng bộ Local IPC `127.0.0.1:48921` (`Đã đồng bộ trực tiếp (X/6 kênh)`) vs fallback khi sandbox Free Apple ID chặn (`iOS Free Apple ID chặn đồng bộ trực tiếp`, `Sao chép cấu hình JSON` / `Xuất file JSON (default_rules.json)`, `workflow_dispatch` `custom_prefixes` / `custom_whitelist`): `HUONG_DAN_CAI_DAT.md:34-43,114-129`, `README.md:64,100` (khớp `Shared/SnapshotStore.swift:4`, `App/LocalSyncServer.swift`, `App/RulesView.swift:333-362`, `.github/workflows/build-ipa.yml:9-65`).
3. **Tính an toàn opt-in của chế độ Paid-Dev — PASS**:
   - Mặc định `App/Info.plist` & `Extensions/Ext1..6/Info.plist` không khai báo `VNAppGroupID` (`VNTotalShards=6`), `0` `.entitlements`, `project.yml` tắt ký (`CODE_SIGNING_ALLOWED: "NO"`, `codeSign: false`), CI không bao giờ gọi `enable_paid_dev_mode.py`, và `Shared/SnapshotStore.swift:109-123` trả về `nil` an toàn khi thiếu `VNAppGroupID`. `Config/PaidDev/README_PAID_DEV.md:149,156,160-169` ghi chú chính xác vòng lặp `1..6` của workflow, nhãn tĩnh `"6"` trên UI và quy trình rollback.

---

## 3. Bảng tổng hợp toàn bộ phát hiện (P0 / P1 / P2)

### 3.1. Blockers nghiêm trọng (P0 & P1)

- **P0 (Critical)**: **Không có (`0`)**.
- **P1 (High)**: **Không có (`0`)**.

### 3.2. Các điểm cải thiện không chặn phát hành (P2 — 12 hạng mục)

| ID | Nguồn | File : Line | Mô tả kỹ thuật & mức ảnh hưởng | Khuyến nghị xử lý |
| :--- | :--- | :--- | :--- | :--- |
| `P2-01` | `swift-typechecker` | `App/WhitelistAndTestView.swift:62`, `App/SettingsView.swift:69`, `App/RulesView.swift:320` | `"phone.badge.waveform"` và `"gearshape.arrow.triangle.2.circlepath"` thuộc SF Symbols 5+ (iOS 17+); chạy runtime trên iOS 16 sẽ trống icon (trên iOS 27 an toàn). Cần đối chiếu thêm `"clock.badge.exclamationmark"` (`RulesView.swift:320`) cho iOS 16 parity. | Đổi sang SF Symbols có sẵn trên iOS 16 (kiểm chứng trong SF Symbols / Xcode cho iOS 16) nếu test trực tiếp trên máy iOS 16. |
| `P2-02` | `swift-typechecker` | `App/RulesView.swift:307,461`, `App/ExtensionDiscovery.swift:96` | Cảnh báo deprecation lành tính: `Color(.secondarySystemGroupedBackground)` (deprecated iOS 15, nên dùng `Color(uiColor:)` như `SettingsView.swift:431,453`) và `NSDictionary(contentsOf:)` (deprecated iOS 11); 6 chỗ `.onChange` 1 tham số có warning iOS 17 (bắt buộc giữ cho target iOS 16). | Chuẩn hóa sang `Color(uiColor:)` và thay `NSDictionary(contentsOf:)` bằng API không deprecated; giữ nguyên `.onChange` 1 tham số. |
| `P2-03` | `callkit-verifier` | `App/LocalSyncServer.swift:68,108`, `App/SpamShieldViewModel.swift:326,380` | `readinessSemaphore.wait(timeout: 800ms)` được gọi đồng bộ từ `@MainActor` (`SpamShieldViewModel`). Không deadlock vì `NWListener` chạy queue riêng (`:25,107`), nhưng có thể khựng main thread tối đa `800ms` và đi tiếp âm thầm nếu timeout xảy ra trước `.ready`/`.failed`. | Chuyển khởi động `LocalSyncServer` sang luồng bất đồng bộ để tránh chờ trên main thread và kiểm tra trạng thái listener thực tế khi timeout. |
| `P2-04` | `ci-packaging-auditor` | `project.yml:13`, `App/Info.plist:41-44` | `TARGETED_DEVICE_FAMILY: "1,2"` (hỗ trợ iPad) trong khi `App/Info.plist` chỉ khai báo `UISupportedInterfaceOrientations` portrait (thiếu `~ipad` orientations hoặc `UIRequiresFullScreen`). Không ảnh hưởng build unsigned hay sideload iPhone. | Bổ sung `UISupportedInterfaceOrientations~ipad` (hoặc `UIRequiresFullScreen: true`) nếu phân phối iPad / App Store. |
| `P2-05` | `ci-packaging-auditor` | `.github/workflows/build-ipa.yml:59-62`, `.gitlab-ci.yml:62-66,85-88` | Truyền `["--prefixes", prefixes]` thay vì `f"--prefixes={prefixes}"` (chỉ ảnh hưởng nếu input `workflow_dispatch` bắt đầu bằng `-`); `.gitlab-ci.yml:62-66` bỏ qua êm khi `scripts/verify_project.py` không tồn tại. | Đổi sang `f"--prefixes={prefixes}"` và `f"--whitelist={whitelist}"` để an toàn tuyệt đối với ký tự `-` đầu chuỗi. |
| `P2-06` | `vn-math-verifier` | `Shared/PhoneRangeEngine.swift:241-260` | `normalizeSingleNumber` giới hạn E.164 từ `10...12` chữ số (chỉ xử lý `0`/`84`/`+84`), nên hotline ngắn `1800`/`1900` hoặc rule độ dài `8` / `12..13` (hợp lệ ở `parsePrefix` `:171,182`) chưa whitelist/test đơn lẻ được; đồng thời số gõ nhầm `02x` 10 số hoặc `09x` 11 số trả về `.allowed` thay vì báo sai độ dài. | Bổ sung chuẩn hóa hotline `1800`/`1900` và kiểm tra độ dài theo loại đầu số (`02x` vs di động) trong `normalizeSingleNumber`. |
| `P2-07` | `vn-math-verifier` | `Shared/PhoneRangeEngine.swift:108-110` | Thiếu đầu số `052` (Vietnamobile — có mặt trong `scripts/update_default_rules.py:116`) trong `areaAndMobileCodes3`; nhãn rơi về `"Di động Việt Nam"` (`:344`), toán học 10 số không bị ảnh hưởng. | Thêm `"052": "Vietnamobile"` vào `areaAndMobileCodes3`. |
| `P2-08` | `vn-math-verifier` | `Shared/PhoneRangeEngine.swift:5` | `ignoredSeparators` chỉ loại khoảng trắng/ký tự phân cách ASCII, khác với `\s` trong `scripts/benchmark_sharding.py:27` (vốn xử lý cả Unicode NBSP khi copy từ danh bạ/web). | Mở rộng `ignoredSeparators` / bước làm sạch chuỗi để xử lý cả khoảng trắng Unicode (như NBSP). |
| `P2-09` | `windows-tooling-qa` | `HUONG_DAN_CAI_DAT.md:61` | Lỗi diễn đạt mâu thuẫn: `**TUYỆT ĐỐI KHÔNG tích** ô Remove App Extensions / Remove PlugIns (nếu bỏ tích hoặc bật chế độ xóa extension...)` — cụm `"nếu bỏ tích"` trái nghĩa với `"TUYỆT ĐỐI KHÔNG tích"`. | Sửa `"nếu bỏ tích"` thành `"nếu tích chọn"`. |
| `P2-10` | `windows-tooling-qa` & `vn-math-verifier` | `HUONG_DAN_CAI_DAT.md:41,126`, `README.md:92` | Ví dụ `02489,02889,025889,02883,02499,059` có tổng `14,100,000` số (`+10M` từ `059`), vượt trần `12,000,000` tới `2,100,000` số (như Scenario 2 và `import_preset_pack.py --list` đã cảnh báo). | Thay `059` trong ví dụ tài liệu bằng `0598` hoặc `024730` để giữ nguyên trạng thái `0` overflow. |
| `P2-11` | `windows-tooling-qa` | `HUONG_DAN_CAI_DAT.md:22-26`, `scripts/push_to_github.ps1:431-478,619`, `README.md`, `PROJECT_CONTEXT.md` | `HUONG_DAN_CAI_DAT.md` dùng remote `github` để giữ nguyên `origin` (GitLab), trong khi `push_to_github.ps1` hardcode `origin`. Ngoài ra `HUONG_DAN_CAI_DAT.md`, `README.md`, `PROJECT_CONTEXT.md` chưa dẫn chiếu tới các script mới (`push_to_github.ps1`, `sideload_preflight.ps1`, `import_preset_pack.py`, `Config/vn_spam_presets.json`, `enable_paid_dev_mode.py`, `Config/PaidDev/README_PAID_DEV.md`). | Cho phép cấu hình tên remote (thay vì hardcode `origin`) trong `push_to_github.ps1` và cập nhật bảng tham chiếu nhanh các helper scripts vào `README.md` / `PROJECT_CONTEXT.md`. |
| `P2-12` | `windows-tooling-qa` | `scripts/sideload_preflight.ps1:685,755,780,858` | Dòng `:755` truy cập trực tiếp `$r.note` dưới `Set-StrictMode -Version Latest` thay vì `Get-JsonProp` (an toàn với schema chuẩn, chỉ lỗi nếu JSON ngoài bỏ qua key `note`); các dòng `:685,780,858` giả định cấu hình mặc định `6` shard Free Apple ID. | Dùng `Get-JsonProp` khi đọc thuộc tính `note` từ `$r` và đọc động số shard nếu mở rộng cho Paid-Dev. |

---

## 4. Đánh giá sẵn sàng phát hành (Release Readiness)

1. **Tình trạng sẵn sàng cho iPhone 12 Pro Max (iOS 27, Free Apple ID)**: **ĐẠT YÊU CẦU**
   - `0` lỗi biên dịch Swift 5.9 / iOS 16+, `0` lỗi CallKit / OOM / sandbox, `0` lỗi XcodeGen / plist / CI / IPA packaging, `0` sai số sharding Việt Nam (`4,100,000 / 12,000,000` mặc định, `0` overflow), và toàn bộ toolchain Windows (`.ps1` / `.py`) đều qua kiểm tra cú pháp & dry-run.
2. **Đề xuất xử lý nhanh (tùy chọn cho vòng hoàn thiện P2)**:
   - Sửa ngay 2 điểm tài liệu nhỏ trước khi chia sẻ cho người dùng cuối: typo `"nếu bỏ tích"` -> `"nếu tích chọn"` tại `HUONG_DAN_CAI_DAT.md:61` (`P2-09`) và thay ví dụ `059` bằng `0598` / `024730` tại `HUONG_DAN_CAI_DAT.md:41,126` & `README.md:92` (`P2-10`).
   - Trong đợt dọn kỹ thuật tiếp theo: bổ sung `"052": "Vietnamobile"` (`P2-07`), thay 2 SF Symbols iOS 17+ nếu hỗ trợ iOS 16 (`P2-01`), dùng `Get-JsonProp` cho `$r.note` trong `sideload_preflight.ps1` (`P2-12`), và cập nhật dẫn chiếu script hỗ trợ trong `README.md` (`P2-11`).

---

## 5. Xác nhận khắc phục toàn bộ 12 hạng mục P2 (Post-Audit Remediation)

Toàn bộ `12/12` hạng mục `P2` đã được xử lý và đồng bộ trước khi phát hành lên GitHub:

| ID | Trạng thái | Thay đổi đã thực hiện |
| :--- | :---: | :--- |
| `P2-01` | **ĐÃ XỬ LÝ** | Đổi sang SF Symbols tương thích iOS 16+ (`phone.and.waveform`, `gearshape`, giữ `clock.badge.exclamationmark` tương thích iOS 16). |
| `P2-02` | **ĐÃ XỬ LÝ** | Thay `Color(.secondarySystemGroupedBackground)` thành `Color(uiColor: .secondarySystemGroupedBackground)` trong `App/RulesView.swift` và thay `NSDictionary(contentsOf:)` bằng `PropertyListSerialization` trong `App/ExtensionDiscovery.swift`. |
| `P2-03` | **ĐÃ XỬ LÝ** | Loại bỏ `DispatchSemaphore` khỏi `App/LocalSyncServer.swift`, chuyển `start(...)` sang `async throws` với `CheckedContinuation` + timeout non-blocking và cập nhật `await server.start(...)` trong `App/SpamShieldViewModel.swift`. |
| `P2-04` | **ĐÃ XỬ LÝ** | Bổ sung `UISupportedInterfaceOrientations~ipad` đủ 4 hướng trong `App/Info.plist`. |
| `P2-05` | **ĐÃ XỬ LÝ** | Dùng `--prefixes=` / `--whitelist=` trong `.github/workflows/build-ipa.yml` và `.gitlab-ci.yml`; `.gitlab-ci.yml` chạy bắt buộc `verify_project.py` và `benchmark_sharding.py`. |
| `P2-06` | **ĐÃ XỬ LÝ** | Hỗ trợ chuẩn hóa đầu số tổng đài `1800`/`1900` (`8..11` chữ số) và dải độ dài tùy chỉnh `8..13` (`9..14` chữ số E.164) đồng nhất trong `Shared/PhoneRangeEngine.swift`, `scripts/verify_project.py`, `scripts/update_default_rules.py`, kèm unit test mới trong `Tests/PhoneRangeEngineTests.swift`. |
| `P2-07` | **ĐÃ XỬ LÝ** | Bổ sung `"052": "Di động Vietnamobile"` vào `VNPhoneParser.areaAndMobileCodes3` trong `Shared/PhoneRangeEngine.swift`. |
| `P2-08` | **ĐÃ XỬ LÝ** | Mở rộng `stripFormatting` trong `Shared/PhoneRangeEngine.swift`, `scripts/verify_project.py` và `scripts/update_default_rules.py` để loại bỏ khoảng trắng Unicode (`\u00A0`, `\u202F`, `$0.isWhitespace`) và ký tự điều hướng ẩn từ iOS Contacts. |
| `P2-09` | **ĐÃ XỬ LÝ** | Sửa lỗi diễn đạt trong `HUONG_DAN_CAI_DAT.md` (`"nếu tích chọn hoặc bật chế độ xóa extension"`). |
| `P2-10` | **ĐÃ XỬ LÝ** | Thay ví dụ `059` bằng `0598` trong `HUONG_DAN_CAI_DAT.md`, `README.md` và `.github/workflows/build-ipa.yml` để minh họa luôn giữ `0` overflow. |
| `P2-11` | **ĐÃ XỬ LÝ** | Thêm tham số `-RemoteName` cho `scripts/push_to_github.ps1` (và bỏ qua thư mục `releases/` ở root), cập nhật đầy đủ bảng công cụ/script trong `README.md`, `HUONG_DAN_CAI_DAT.md`, `PROJECT_CONTEXT.md`. |
| `P2-12` | **ĐÃ XỬ LÝ** | Dùng `Get-JsonProp` đọc `$r.note` và đọc động `VNTotalShards` từ `Info.plist` (hỗ trợ cả 6 shard Free Apple ID lẫn Paid-Dev mở rộng) cùng thư mục `releases/` trong `scripts/sideload_preflight.ps1`. |
