# SubSync

Công cụ tạo phụ đề tự động bằng AI, sử dụng [faster-whisper](https://github.com/SYSTRAN/faster-whisper).

Upload file video hoặc audio → nhận phụ đề trong vài giây.

<video src="assets/demo/demo.mp4" autoplay loop muted playsinline width="800"></video>

## Giao diện

| Dark | Light |
|------|-------|
| ![Giao diện tối](assets/demo/Dark-theme.png) | ![Giao diện sáng](assets/demo/Light-theme.png) |

## Tính năng

- 🎙️ Nhận dạng giọng nói bằng AI (model Whisper: small / medium / large-v3)
- 🎨 Nhiều preset style chữ với hiệu ứng highlight từng từ đang nói
- 📝 Hỗ trợ nhập script để căn chỉnh phụ đề chính xác hơn
- 📦 3 định dạng xuất file:
  - **MOV** — video nền trong suốt, chữ chạy theo từng từ đang nói
  - **SRT** — file phụ đề chuẩn
  - **ASS** — phụ đề nâng cao với karaoke tags
- 🖥️ Dùng được dưới dạng app desktop (Windows .exe) hoặc web app local

## Tải về

Vào phần [Releases](../../releases) và tải file `SubSync.zip` mới nhất.

Giải nén và chạy `SubSync.exe` — không cần cài Python hay ffmpeg.

> ⚠️ Lần đầu chạy sẽ tự tải model AI (~500MB–3GB tùy model). Cần có kết nối internet.

## Chạy từ mã nguồn

```bash
git clone https://github.com/vitra1841-oss/subsync
cd subsync
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd frontend && npm install && cd ..
python dev.py
```

Mở `http://localhost:5173` trên trình duyệt.

## Tech stack

- Backend: FastAPI + faster-whisper
- Frontend: React + Vite + Tailwind CSS
- Desktop: PyInstaller + pywebview

## License

MIT — miễn phí cho mọi mục đích.