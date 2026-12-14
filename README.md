# Silver Palace EN → VI Translation Workspace

Workspace cục bộ để quản lý bản dịch tiếng Việt và khảo sát tài nguyên Unreal Engine của Silver Palace theo hướng read-only.

> Trạng thái: vừa khởi tạo. Chưa có extractor, runtime mod, DLL proxy, repack hoặc bản phát hành.

## Yêu cầu

- Windows, Git và [uv](https://docs.astral.sh/uv/).
- Python ≥3.11,<3.14 do `uv` quản lý.
- .NET SDK hỗ trợ `net10.0` cho adapter Unreal ở các bước tiếp theo.

## Cấu trúc

- `src/silver_palace_vi/`: workflow Python.
- `tools/unreal/`: adapter Unreal read-only.
- `tests/`: dữ liệu kiểm thử tổng hợp, không phụ thuộc game.
- `source/`, `artifacts/`: dữ liệu và report cục bộ, luôn bị Git ignore.
- `work/text/`: mục dịch chỉ chứa metadata và tiếng Việt.
- `docs/`: thiết kế, kế hoạch và biên bản khảo sát.

Không ghi hoặc cài bất kỳ thành phần nào vào thư mục game. Không chạy game/ACE và không sử dụng AES key hay network trong lệnh inventory/extract.
