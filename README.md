# Silver Palace EN → VI Translation Workspace

Workspace cục bộ để quản lý bản dịch tiếng Việt và khảo sát tài nguyên Unreal Engine của Silver Palace theo hướng read-only.

> Trạng thái: đã có CLI quản lý bản dịch và adapter inventory/extract `.locres` read-only. Inventory thật ngày 2026-12-15 bị `BLOCKED` do adapter quá 60 giây; chưa trích xuất dữ liệu thật. Chưa có runtime mod, DLL proxy, repack hoặc bản phát hành.

## Yêu cầu

- Windows, Git và [uv](https://docs.astral.sh/uv/).
- Python ≥3.11,<3.14 do `uv` quản lý.
- .NET SDK hỗ trợ `net10.0` để build adapter Unreal và chạy test C#.

## Cấu trúc

- `src/silver_palace_vi/`: workflow Python.
- `tools/unreal/`: adapter Unreal read-only.
- `third_party/CUE4Parse/`: source dependency được ghim commit.
- `tests/`: dữ liệu kiểm thử tổng hợp, không phụ thuộc game.
- `source/`, `artifacts/`: dữ liệu và report cục bộ, luôn bị Git ignore.
- `work/text/`: mục dịch chỉ chứa metadata và tiếng Việt.
- `docs/`: thiết kế, kế hoạch và biên bản khảo sát.

Không ghi hoặc cài bất kỳ thành phần nào vào thư mục game. Không chạy game/ACE và không sử dụng AES key hay network trong lệnh inventory/extract.

## Stage dependency

Chạy mọi lệnh từ root của repository. Kiểm tra vùng output bị ignore trước khi khảo sát; chỉ bước stage này được phép tải dependency:

```powershell
git status --short
git check-ignore -v source/probe.txt artifacts/probe.txt
git submodule update --init --recursive
uv sync
dotnet build tools/unreal/SilverPalaceVi.Unreal -c Release --nologo
```

Sau khi stage, inventory/extract/sync/pending/validate/progress phải chạy offline. Không để adapter tải codec hoặc dependency bổ sung.

## Inventory read-only

```powershell
uv run silver-palace-vi inventory --game-root "E:\Games\SilverPalaceLauncherGlobal\Silver Palace" --adapter "tools\unreal\SilverPalaceVi.Unreal\bin\Release\net10.0\SilverPalaceVi.Unreal.exe" --output "artifacts\inventory"
```

Report và log bắt buộc nằm trong `artifacts/` của workspace hiện tại (ví dụ `artifacts/inventory/`), đồng thời nằm ngoài game root; output root khác bị từ chối trước khi adapter chạy. Exit code 0 chỉ dành cho `PASS`; `PARTIAL` và `BLOCKED` trả exit code 1. Không tự chạy lại bằng AES key, profile khác hoặc runtime injection khi bị chặn. Kết quả thật đầu tiên và giới hạn của nó nằm ở [biên bản inventory](docs/research/2026-12-15-initial-inventory.md).

## Extract và quản lý bản dịch

Chỉ chạy chuỗi này khi inventory đã tìm thấy `.locres` đọc được, không bị `BLOCKED`, và toàn bộ package path/SHA-256 vẫn khớp report đã duyệt:

```powershell
uv run silver-palace-vi extract --game-root "E:\Games\SilverPalaceLauncherGlobal\Silver Palace" --inventory "artifacts\inventory\report.json" --adapter "tools\unreal\SilverPalaceVi.Unreal\bin\Release\net10.0\SilverPalaceVi.Unreal.exe"
uv run silver-palace-vi sync
uv run silver-palace-vi validate
uv run silver-palace-vi progress
```

Nếu extract là `BLOCKED`, dừng toàn bộ chuỗi. Nếu là `PARTIAL`, giữ nguyên trạng thái và coverage limits trong report; không gọi đó là full coverage. Sau khi đã có work hợp lệ, có thể hiển thị tối đa 20 mục chờ dịch bằng:

```powershell
uv run silver-palace-vi pending --limit 20
```

Chỉ sửa tiếng Việt, trạng thái và ghi chú trong `work/text/`. `pending` được phép hiển thị text nguồn để dịch nhưng không ghi text nguồn vào `work/`; `GLOSSARY.md` cũng không chứa nguyên văn game. `PROGRESS.md` chỉ được tạo lại bằng lệnh `progress`, không sửa số liệu thủ công.

## Ranh giới dừng bắt buộc

- Không chạy game/ACE; không tạo, sửa, đổi tên, di chuyển hoặc xóa tệp trong game root; mọi output phải nằm ngoài game root.
- Không nạp, tìm hoặc trích AES key; không submit key; không thử profile khác để né blocker.
- Không bypass ACE/integrity/signature/login/network; không inject runtime, repack hoặc dùng dịch vụ dịch online.
- Inventory `BLOCKED` thì bỏ extract/sync/validate/progress và dừng không thử nghiệm runtime. Extract `BLOCKED` thì dừng chuỗi còn lại.
- `PARTIAL`, unsupported, encrypted, malformed hoặc thiếu dữ liệu phải được giữ rõ trong report; không biến thành `PASS` hoặc full coverage.
- Không commit `source/`, `artifacts/`, raw/decoded text, PAK/IoStore, `.locres`, `.usmap`, AES key, tài nguyên game hoặc test fixture lấy từ game.
- Chưa có bằng chứng thì không tuyên bố full UI/story coverage, tương thích client, hiển thị font tiếng Việt hoặc an toàn tài khoản.

## Kiểm chứng

```powershell
uv run pytest -v
dotnet test tools/unreal/SilverPalaceVi.Unreal.Tests -c Release --nologo
git diff --check
git status --short
```

Nếu VSTest bị lỗi môi trường trước khi chạy test, có thể chạy trực tiếp cùng xUnit assembly để bổ sung bằng chứng, nhưng không được ghi nhận đó là VSTest đã pass:

```powershell
dotnet tools/unreal/SilverPalaceVi.Unreal.Tests/bin/Release/net10.0/SilverPalaceVi.Unreal.Tests.dll
```
