# Silver Palace EN → VI — thiết kế workspace dịch và khảo sát runtime

Ngày: 2026-12-14

## 1. Mục đích

Tạo workspace tại `D:\Workspace\Trans Sliver` để dịch bản Silver Palace Global do người dùng sở hữu/quản lý, học lại quy trình quản lý bản dịch từ `D:\Workspace\Trans Arkngiht` nhưng dùng công nghệ phù hợp với Unreal Engine.

Ưu tiên đầu tiên là biết chính xác text nằm ở đâu, đọc được bao nhiêu và giữ bản dịch ổn định qua cập nhật. Không đánh đổi điều đó lấy một demo hook chạy trước nhưng không có pipeline dịch bền vững.

## 2. Quan sát nền tảng

- Game root: `E:\Games\SilverPalaceLauncherGlobal\Silver Palace`.
- Bản PAK hiện quan sát: `1.0.1.0`.
- Client là Unreal Engine 5.4/native x64, dùng PAK và IoStore (`.utoc/.ucas`).
- Có AntiCheatExpert (ACE) trong client.
- EXE chính import `SilverPalaceClient-Win64-ShippingBase.dll` theo ordinal 1; DLL này có một export và export name nội bộ `TPShell64.dll`. Đây không phải proxy mặc định của dự án.
- Không thấy `.locres` rời trong filesystem; điều đó không nói gì về file bên trong PAK/IoStore.
- Trans Arkngiht cung cấp workflow `source/work`, ID/hash, trạng thái dịch, glossary, validate và progress. Runtime Unity IL2CPP của nó không tương thích với Silver Palace và chưa được xem là runtime đã kiểm chứng.

## 3. Mục tiêu giai đoạn đầu

1. Tạo CLI quản lý dự án dịch, chạy được trên Windows và không phụ thuộc bản cài game trong test.
2. Inventory read-only các package được chọn; ghi identity, hash, định dạng, mức hỗ trợ và lý do bị chặn.
3. Nếu package đọc được, trích xuất localization resources/StringTable/DataTable được hỗ trợ vào vùng dữ liệu cục bộ.
4. Đồng bộ text nguồn thành mục dịch có ID ổn định, giữ bản dịch cũ khi đồng bộ lại.
5. Validate markup/token và báo tiến trình mà không làm đẹp số liệu.
6. Kết luận bằng report: `PASS`, `PARTIAL` hoặc `BLOCKED`, kèm coverage thực tế và unknowns.

## 4. Non-goals và anti-goals

Giai đoạn đầu không:

- chạy/inject game, cài DLL proxy hoặc hook vào client;
- sửa, đổi tên, di chuyển hoặc ghi bất kỳ file nào trong game root;
- repack PAK/IoStore hoặc tạo bản cài mod;
- bypass ACE, integrity/signature, login, network hoặc cơ chế bảo vệ;
- tự động tìm/trích khóa AES từ runtime được bảo vệ; gặp mã hóa chưa được phép thì ghi `BLOCKED`;
- dịch tự động toàn bộ game hoặc gọi dịch vụ dịch online;
- hứa full UI/story coverage hoặc an toàn tài khoản;
- port IL2CPP/UGUI/TMP hooks từ Arknights sang Unreal.

Thất bại theo kiểu im lặng bỏ qua package, đoán schema, ghi source text vào Git hoặc báo thành công khi chưa đọc được dữ liệu đều là kết quả không chấp nhận được.

## 5. Các phương án đã cân nhắc

### A. Asset-first

Inventory PAK/IoStore rồi trích xuất `.locres`, StringTable và DataTable nếu định dạng cho phép. Tận dụng localization pipeline của Unreal trước khi viết hook.

- Ưu: ít can thiệp, ít mã runtime, dùng lại được workflow dịch.
- Chi phí: có thể cần `.usmap`, gặp mã hóa/custom format và không phủ text động.

### B. UE4SS + proxy + runtime translation module

Nếu A không đủ, đánh giá UE4SS và một module C++ dùng dictionary offline; chỉ hook sau khi xác định đúng localization/UI boundary.

- Ưu: phù hợp text động, tái sử dụng hạ tầng Unreal.
- Chi phí: injection/native modification, tương thích và rủi ro ACE/tài khoản chưa biết.

### C. Custom DLL proxy + MinHook

Tự xây toàn bộ loader, forwarding, hook và lifecycle.

- Ưu: kiểm soát tối đa.
- Chi phí: lớn nhất, dễ vỡ sau update, không có lợi ích rõ trước khi A/B được khảo sát.

**Lựa chọn:** A → B theo xác nhận “ok thử đi” của người dùng. Giai đoạn này chỉ thực hiện A. B cần một thiết kế và phê duyệt riêng sau khi có report của A. C bị loại khỏi baseline.

## 6. Kiến trúc giai đoạn A

### 6.1 Công nghệ

- Python ≥3.11, `uv`, pytest cho CLI/workflow/test, theo cấu trúc đã quen thuộc từ Trans Arkngiht. `uv` hiện có trên máy; không phụ thuộc alias `python.exe` của Windows.
- Unreal archive adapter ưu tiên dùng CUE4Parse/UEExtractor đã được review và pin commit/hash, thay vì tự viết parser PAK/IoStore.
- .NET SDK hiện có (`11.0.101`) có thể build adapter .NET 10 nếu phần review xác nhận phù hợp. Không tải/chạy release binary chưa kiểm chứng.
- Adapter phải nhận input/output rõ ràng; không được tự ghi `aes.txt`, CSV, log hay cache vào game root.

### 6.2 Bố cục

- `src/silver_palace_vi/`: CLI và logic quản lý mục dịch độc lập game.
- `tests/`: dữ liệu tổng hợp do dự án tự viết.
- `source/`: raw/decoded text và manifest do game tạo ra; local-only, Git ignore.
- `artifacts/`: report/log/binary cục bộ; Git ignore.
- `work/text/`: ID, vị trí, source hash, tiếng Việt, trạng thái và ghi chú; không chứa trường nguyên văn nguồn.
- `docs/research/`: metadata, coverage, Evidence ID và giới hạn khảo sát; không chứa tài nguyên hoặc nguyên văn dài từ game.
- `GLOSSARY.md`, `PROGRESS.md`, `AGENTS.md`, `README.md`: thuật ngữ, tiến trình và hướng dẫn/ranh giới.

Không tạo `runtime/` hoặc mã proxy trống “để sau”.

### 6.3 Luồng lệnh

```text
inventory --game-root <path>
    → manifest package + coverage + blockers

extract --game-root <path> --manifest <approved-manifest>
    → source/raw hoặc source/decoded (chỉ format được hỗ trợ)

sync
    → work/text, giữ translation và lịch sử trạng thái

pending / validate / progress
    → hàng đợi dịch, lỗi markup/token và số liệu thực
```

- `inventory` là lệnh đầu tiên và chỉ đọc.
- `extract` phải kiểm tra artifact identity theo manifest đã duyệt; không lặng lẽ đổi hash để nhận build khác.
- Raw binary không được tự động đọc như text.
- Nguồn dịch chuẩn là dữ liệu trong `work/`; PO/CSV chỉ là định dạng trao đổi nếu cần sau này.

### 6.4 Identity và trạng thái

- `.locres`: localization target + culture + namespace + key; lưu thêm source hash để phát hiện nguồn đổi.
- StringTable: asset path + table + key.
- DataTable: asset path + row + field, chỉ với schema/mapping đã được adapter hỗ trợ.
- Không dịch theo English text làm khóa duy nhất vì mất context và dễ trùng.
- Trạng thái: `untranslated`, `draft`, `reviewed`, `approved`, `outdated`, `orphaned`.
- Nguồn đổi → `outdated`; nguồn biến mất → `orphaned`, không xóa bản dịch.
- Không tự chuyển `approved`.

### 6.5 Bảo toàn nội dung

- Giữ số lượng/nội dung token như `{0}`, `%s`, markup `<...>`, `[...]` và xuống dòng theo loại resource.
- Giữ context, xưng hô và giọng nhân vật; thuật ngữ chưa chắc là `provisional`.
- Chưa triển khai font/repack/render nên không tuyên bố đã giải quyết glyph, wrapping hoặc clipping tiếng Việt.

## 7. Ranh giới dữ liệu và vận hành

- Mọi truy cập tới game root đều read-only; output bắt buộc nằm trong workspace.
- Không commit/push game assets, PAK/IoStore, raw text, AES key, account/token/SDK data hoặc Evidence chứa nguyên văn game.
- Không tạo test fixture từ nội dung game; test dùng dữ liệu tổng hợp.
- Dependency phải được pin; không có network call trong inventory/extract/sync/validate/progress sau khi tool đã được stage.
- Không chạy game hay liên hệ game service để “thử xem có bị phát hiện không”.
- Mọi unsupported/encrypted/partial case phải hiện rõ trong report; exit code không được biến partial thành full success.

## 8. Tiêu chí hoàn thành lần thử đầu

1. `inventory` chạy trên game path đã cho và tạo report ngoài game root, liệt kê đủ package được chọn và tình trạng từng package.
2. Không có file trong game root bị tạo/sửa; tool không launch client hoặc ACE.
3. Nếu format được hỗ trợ: ít nhất một resource text được extract → sync → validate bằng dữ liệu thật cục bộ, với số lượng và coverage ghi rõ.
4. Nếu bị chặn: dừng sạch tại blocker, không bypass; report nêu dependency/evidence còn thiếu.
5. Sync trên fixture tổng hợp chứng minh giữ bản dịch, đánh `outdated` và `orphaned` đúng.
6. Test không cần game/source tồn tại; toàn bộ test và validate được chạy thật trước khi báo hoàn thành.
7. Không tạo runtime mod, installer hoặc release online trong milestone này.

## 9. Quyết định tiếp theo sau report

- Nếu static localization đọc tốt: thiết kế build/repack/deploy là một gate riêng.
- Nếu chỉ thiếu text động: thiết kế phạm vi runtime capture thay vì hook toàn bộ UI.
- Nếu package bị mã hóa/custom format: dừng, báo `BLOCKED`; không tự chuyển sang injection để né blocker.
- Nếu đề xuất UE4SS/runtime hook: phải có thiết kế mới về synthetic harness, no-op, font, lifecycle, disable/restore và rủi ro ACE; người dùng phê duyệt riêng trước khi triển khai.

## 10. Phần builder được quyền quyết định

- Tên hàm/class/module, chi tiết schema JSON và cách chia file theo convention của Trans Arkngiht.
- Chọn chính xác commit và hình thức adapter CUE4Parse/UEExtractor sau source review, miễn giữ các ranh giới trên.
- Các thông báo lỗi, cấu trúc report chi tiết và test doubles tối thiểu.
- Không được tự mở rộng sang repack, runtime hook, AES extraction hay dịch vụ dịch tự động.
