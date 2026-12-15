# AGENTS.md — Silver Palace EN → VI

## Mục tiêu

Xây workspace dịch Silver Palace Global và công cụ khảo sát/trích xuất tài nguyên Unreal theo hướng read-only. Giai đoạn đầu chỉ hỗ trợ inventory và `.locres`; chưa repack, tạo mod, DLL proxy hoặc runtime hook.

## Ranh giới bắt buộc

- Game root hiện tại: `E:\Games\SilverPalaceLauncherGlobal\Silver Palace`.
- Chỉ đọc game. Không tạo, sửa, di chuyển, xóa hoặc ghi đè bất kỳ tệp nào trong game root; không chạy game hoặc ACE.
- Không bypass ACE, integrity/signature, login hoặc network; không nạp/tìm/trích AES key và không tự tải codec hay dependency trong lúc inventory/extract.
- Không commit/push nội dung trong `source/`, `artifacts/`, `.cache/`, cấu hình `*.local.json`, PAK/IoStore, `.locres`, `.usmap`, AES key, tài nguyên game hoặc nguyên văn game. Ngoại lệ: chỉ hai PAK release đã duyệt `Work/pakchunk99999-ViMod-WindowsClient_99_P.pak` và `Work/pakchunk100002-ViUpdate-WindowsClient_102_P.pak`; không mở rộng ngoại lệ cho artifact khác.
- Không tạo test fixture từ nội dung game. Test dùng dữ liệu tổng hợp do dự án tự viết và chạy được khi game/`source/` không tồn tại.
- `work/` chỉ chứa ID, vị trí, source hash, bản dịch tiếng Việt, trạng thái và ghi chú; không thêm trường nguyên văn nguồn.
- `pending` được phép hiển thị text nguồn để dịch nhưng không ghi text nguồn vào `work/`.
- Raw binary không được đọc tự động như text. Chỉ adapter Unreal được xử lý container bằng parser đã ghim.
- Trước khi trích xuất: `git check-ignore -v source/probe.txt artifacts/probe.txt`. Trước commit: `git status --short`.
- Dependency phải được review và pin. Không dùng release binary chưa kiểm chứng; không thêm network/update/AES-submit path vào adapter.
- Unsupported/encrypted/malformed/partial input phải hiện rõ trong report; không biến `PARTIAL` hoặc `BLOCKED` thành `PASS`.

## Cấu trúc

- `src/silver_palace_vi/`: Python CLI và workflow dịch.
- `tools/unreal/`: adapter .NET read-only và test tổng hợp.
- `third_party/CUE4Parse/`: source dependency được ghim commit.
- `source/`: decoded/raw text và manifest cục bộ, bị Git ignore.
- `artifacts/`: inventory/extraction report và log cục bộ, bị Git ignore.
- `work/text/`: mục dịch JSON được Git track.
- `tests/`: test Python độc lập game.
- `docs/`: thiết kế, kế hoạch và biên bản khảo sát không chứa nguyên văn game.
- `GLOSSARY.md`: thuật ngữ và trạng thái xác minh.
- `PROGRESS.md`: báo cáo tự sinh bằng lệnh `progress`; không sửa số liệu thủ công.

## Trạng thái mục dịch

- `untranslated`: chưa dịch, `vi` rỗng.
- `draft`: bản dịch nháp.
- `reviewed`: đã rà soát nội dung và markup.
- `approved`: đã chốt sau rà soát phù hợp.
- `outdated`: nguồn đã đổi, cần đối chiếu lại.
- `orphaned`: nguồn không còn; giữ bản dịch nhưng không tính tiến trình hiện tại.

Không tự chuyển `approved`; không xóa `orphaned` để làm số liệu đẹp.

## Phát triển

- Python ≥3.11,<3.14, `uv`, pytest; adapter target `net10.0`.
- Viết test trước implementation, xem test fail đúng lý do rồi mới sửa code.
- Chạy `uv run pytest -v` sau thay đổi Python và `dotnet test tools/unreal/SilverPalaceVi.Unreal.Tests --nologo` sau thay đổi adapter.
- Giữ stdout/stderr UTF-8; không dùng ASCII escapes để né lỗi code page Windows.
- Không mở rộng sang StringTable/DataTable, repack, runtime hook hoặc machine translation nếu chưa có thiết kế/phê duyệt riêng.
- Không tuyên bố full coverage, client compatibility hoặc account safety khi report không chứng minh.
