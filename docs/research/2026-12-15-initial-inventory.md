# Initial read-only inventory — 2026-12-15

## Kết luận

Kết quả duy nhất của lần inventory thật là **`BLOCKED`**. Adapter không hoàn tất trong giới hạn 60 giây và không trả archive/resource descriptor nào. Đây là lỗi timeout đã quan sát, không phải kết luận rằng package không mã hóa, không có `.locres` hoặc định dạng không được hỗ trợ.

Theo stopping rule, không chạy extract/sync/validate/progress. Không có text thật được giải mã, không có mục dịch mới và không có thay đổi nào trong `GLOSSARY.md` hoặc `PROGRESS.md`. Coverage của archive/resource/text là **chưa biết**, không phải full coverage.

## Identity và provenance

- Game root chỉ đọc: `E:\Games\SilverPalaceLauncherGlobal\Silver Palace`.
- Engine profile được lệnh chọn: `GAME_SilverPalace`; không có profile thay thế hoặc retry.
- Workspace BASE: `0c1401fe843132e6de40732640fe1aea28423441`.
- CUE4Parse source commit: `6409f38e09e2a21aa839cd77b4515bca6c66f280`.
- Adapter Release SHA-256: `b168920afb58a891b30d57daf7bfc7316e56149d2362b3f95fc5e526ced0d101`.
- Report cục bộ bị Git ignore: `artifacts/inventory/report.json`, schema 1.
- Report SHA-256: `d564ae74f66f9a9d02364a975de64c34da52fd51aba5390ff7eafcbb113d0723`.

Report giữ identity đầy đủ của 2.135 package dưới dạng relative path, size, `mtime_ns` và SHA-256. Bảng dưới chỉ lặp lại metadata identity của chín package ở `SilverPalace/Content/Paks/`; các package base/download khác vẫn nằm trong report cục bộ và không bị loại khỏi tổng số.

| Relative package path | Bytes | SHA-256 |
|---|---:|---|
| `SilverPalace/Content/Paks/global.ucas` | 4.647.008 | `d678d9ebf46bb96872bcd29e2d162bbc4eae4c9968a35d894b77bf9330a1e8b5` |
| `SilverPalace/Content/Paks/global.utoc` | 1.055 | `715a5b1dbac6f243466cbaa43a86136b30c264f7623212c1b89b4f95a51a3227` |
| `SilverPalace/Content/Paks/pakchunk0-BaseTableData-WindowsClient.pak` | 419.394 | `906d43a6e77f6a2206fc8574dc9d308a0be05f9b92b208167a947195d75a12c3` |
| `SilverPalace/Content/Paks/pakchunk0-BaseTableData-WindowsClient.ucas` | 64 | `18d1a2dbe187843b9a4399ed00cc3a735a65034522baa0352f1abb1e0b8f77be` |
| `SilverPalace/Content/Paks/pakchunk0-BaseTableData-WindowsClient.utoc` | 249 | `e6d5923ae7c317786510cc74a3e656dab96bffadd58cdcd53d5986818f5f1638` |
| `SilverPalace/Content/Paks/pakchunk0-Project-WindowsClient.pak` | 151.744.848 | `75c730af01121275f120a646a7cd4404f14c3a005c711a4c56bd38d33fdde190` |
| `SilverPalace/Content/Paks/pakchunk0-Project-WindowsClient.ucas` | 347.926.176 | `64cac1c77bd372bc1a4653da5027c165615b9db4c0c5b2c45685a3c6671ef211` |
| `SilverPalace/Content/Paks/pakchunk0-Project-WindowsClient.utoc` | 2.156.794 | `1725892150a32ab607cf0ed78d06cb6bfc1e19ccce8470c3a90a639a376b700b` |
| `SilverPalace/Content/Paks/pakchunk0_ScriptRelease-WindowsClient.pak` | 18.943.361 | `7e10a96cee1dbc0fa516436e5ef51dabd7a80e8477ecf24f3e5b1ef4c229fb69` |

Không suy ra phiên bản tổng thể của client từ tên package/thư mục. Hash của report và bảng identity này chỉ xác định dữ liệu đã khảo sát, không chứng minh tương thích với bản cài khác.

## Lệnh và kết quả

Lệnh được chạy đúng một lần từ repository root sau khi stage dependency:

```powershell
uv run silver-palace-vi inventory --game-root "E:\Games\SilverPalaceLauncherGlobal\Silver Palace" --adapter "tools\unreal\SilverPalaceVi.Unreal\bin\Release\net10.0\SilverPalaceVi.Unreal.exe" --output "artifacts\inventory"
```

Exit code: **1**. Report ghi lỗi `Adapter timed out after 60 seconds`; hai adapter log cục bộ không có output. Không có lần inventory thứ hai, AES submission/discovery, codec download, network fallback, runtime injection hoặc thử nghiệm trên process game.

| Chỉ số trong report | Giá trị | Ý nghĩa giới hạn |
|---|---:|---|
| Package descriptors | 2.135 | Filesystem `.pak/.utoc/.ucas` đã hash; không đồng nghĩa archive đã mount |
| `.pak` / `.utoc` / `.ucas` | 753 / 691 / 691 | Bao gồm cả package ngoài `Content/Paks` theo phạm vi quét của tool |
| Package khớp archive identity | 0 | Adapter chưa trả archive identity để đối chiếu |
| Archive descriptors trả về | 0 | Không được diễn giải là không có archive trên đĩa |
| Resource descriptors trả về | 0 | Không được diễn giải là không có `.locres` |
| `required_key_count` | 0 | Không chứng minh package không mã hóa vì inventory chưa hoàn tất |
| `game_tree_changes` | 0 | Không thấy thay đổi metadata giữa hai snapshot |

Kết quả dẫn xuất của task, không phải trường trong inventory report: **decoded/extracted entries = 0**, vì extraction không được chạy; tổng entry trong archive vẫn chưa biết.

`coverage_limits` nguyên trạng ý nghĩa: inventory không hoàn tất nên coverage chưa biết.

## So sánh game tree

Tool chụp metadata cây game ngay trước và sau lần gọi adapter bằng relative path, size và `mtime_ns`. `game_tree_changes` là mảng rỗng: không phát hiện file created/changed/deleted trong khoảng đó. Các package descriptor cũng chứa SHA-256 được đọc trước khi adapter chạy.

Đây là bằng chứng snapshot theo metadata, không phải phép hash toàn bộ cây game sau chạy và không loại trừ thay đổi ngoài khoảng quan sát hoặc bởi process bên ngoài. Trong phạm vi lệnh này không có output nào được ghi vào game root; report/log nằm trong `artifacts/inventory/`.

## Quyết định extraction

Inventory không tìm thấy resource descriptor đọc được và kết thúc `BLOCKED`, nên điều kiện extract không đạt. Các lệnh extract/sync/validate/progress đều **không được chạy**. Không tạo decoded source, work entry, glossary term, game-derived fixture hoặc claim về số lượng text.

## Static REA evidence đã có

Các quan sát sau chỉ là **static import evidence** từ khảo sát artifact trước đó, không phải runtime observation hay kết quả của inventory này:

- Launcher imports: `ev_1cdf9f69e201a34f135b2d85dc3ec3128bbd7ea50739c883bb104d88c3b4dd73`.
- Shipping EXE imports: `ev_8c28891775d7f61d1415f083e2dd858fd2bafdb38cb40b9d0c85fa61682dc1d9`.

Hai Evidence ID này không chứng minh archive readability, localization coverage, hành vi ACE, client compatibility hoặc account safety. Không có key, nguyên văn game hoặc asset trong tài liệu này.

## Coverage limits và việc chưa làm

- Nguyên nhân gốc của timeout 60 giây chưa được xác định; không sửa production code hoặc tăng timeout để né stopping rule trong task này.
- Chưa biết archive nào mount được, resource nào tồn tại/đọc được, hoặc có bao nhiêu entry trong từng container/culture.
- Chưa khảo sát được `.locres`; StringTable/DataTable, text động và các nguồn text khác vẫn ngoài coverage đã chứng minh.
- Test tổng hợp không thay thế bằng chứng đọc archive thật. Không có claim về full UI/story coverage.
- Chưa thiết kế/kiểm chứng repack, font, glyph, wrapping, clipping, deployment, client compatibility hoặc account safety.
- Không chạy game/ACE và không thực hiện bypass, injection, repack, machine translation hoặc network translation.
