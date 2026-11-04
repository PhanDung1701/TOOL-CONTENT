# AutoScript Studio PRO

**AutoScript Studio** là ứng dụng đồ họa chuyên nghiệp (local-first) chạy trên Windows 11 dành cho nhà sáng tạo nội dung video, tự động hóa toàn bộ quy trình:

> **YouTube URL → Bóc tách Phụ đề & ASR (faster-whisper) → Tái cấu trúc Kịch bản AI → Khám phá Video Stock Thông minh → Tổng hợp Giọng đọc AI (KittenTTS 2 / Neural TTS) → Đồng bộ Timeline Đa tỉ lệ (16:9 / 9:16) → Render Video Hoàn Chỉnh (FFmpeg 1080p).**

---

## 1. TÍNH NĂNG NỔI BẬT

### 🚀 Chế độ Tự Động 1-Click (START AUTO WORKFLOW)
- Nhập bất kỳ liên kết video YouTube nào (URL thường, Shorts, rút gọn, embed).
- Tự động thực thi tuần tự **15 giai đoạn** mà không yêu cầu người dùng xác nhận thủ công giữa các bước.
- Cập nhật tiến độ trực tiếp, thanh phần trăm, nhật ký thực thi (live terminal stream), hỗ trợ huỷ tác vụ an toàn.

### 🎥 Module 1: YouTube Import & ASR
- Trích xuất metadata đầy đủ (tiêu đề, kênh, thời lượng, mô tả, ảnh thumbnail, số lượt xem).
- Ưu tiên đọc phụ đề chính thức kèm mốc thời gian (YouTube Captions).
- Cơ chế dự phòng thông minh: tự động tải âm thanh bản quyền và chuyển giọng nói sang văn bản với **faster-whisper** cục bộ (Int8 CPU).
- Phân định rõ ràng: Phụ đề gốc (`caption`), Nhận diện máy (`machine`), Hiệu đính AI (`ai_corrected`).

### ✍️ Module 2: AI Script Rewriter & Scene Segmentation
- Phân tích sâu nội dung video: chủ đề cốt lõi, lập luận trọng tâm, cấu trúc trần thuật.
- Cảnh báo các luận điểm chưa được kiểm chứng (`unverified_claims`).
- Tái cấu trúc kịch bản thuyết minh tối ưu hóa cho bộ máy đọc TTS (câu ngắn, ngắt nghỉ tự nhiên, chuyển số và từ viết tắt thành dạng nói).
- Chia nhỏ kịch bản thành các phân cảnh trực quan (~8–18 giây/cảnh).
- Tự động tạo 3–5 từ khóa tìm kiếm video stock bằng **tiếng Anh chuẩn xác** cho từng phân cảnh.

### 🎬 Module 3: Auto Stock Footage Discovery
- Tích hợp 2 nhà cung cấp stock video hàng đầu: **Pixabay Video API** và **Mixkit B-Roll Catalog**.
- Hệ thống chấm điểm phù hợp đa tiêu chí: độ tương đồng ngữ nghĩa, độ phân giải (1080p/4K), tỉ lệ khung hình (16:9 / 9:16), độ dài clip.
- **Anti-Repetition Engine**: Cơ chế tính toán băm SHA256 và phạt trùng lặp, đảm bảo không dùng lặp cảnh quay trong cùng một dự án.
- Hiển thị tối đa 6 thẻ ứng viên/cảnh kèm video xem trước, thông tin giấy phép thương mại và nút đổi cảnh linh hoạt.

### 🎙️ Module 4: Động Cơ Giọng Đọc Đa Tầng (KittenTTS 2 + Neural)
- Tích hợp động cơ cục bộ **KittenTTS 2** (115 giọng tiếng Anh nam/nữ tại `D:\TTS\KittenTTS`).
- **An toàn ngôn ngữ**: Tự động nhận biết ngôn ngữ đích. Với tiếng Việt, hệ thống tự động chọn giọng đọc Neural tiếng Việt cao cấp (**Nam Minh** - Nam chuẩn Việt, **Hoài My** - Nữ truyền cảm) thay vì phát âm sai.
- Chuẩn hóa âm lượng tự động (loudnorm -16 LUFS), cắt bỏ khoảng lặng thừa, đo lường thời lượng thực tế chính xác bằng `ffprobe`.

### ⏱️ Module 5: Đồng Bộ Timeline Đa Tỉ Lệ
- Đo chính xác thời lượng audio từng phân cảnh.
- Cắt và khớp video stock tương ứng; co dãn và crop thông minh (cover crop) không làm méo hình và không để lại khung đen.
- Hỗ trợ cả 2 định dạng: **16:9 (YouTube Video)** và **9:16 (YouTube Shorts / TikTok)**.

### 📦 Module 6: Xuất Bản Đa Định Dạng & Render MP4
- **Kịch bản**: TXT (văn bản thuần), JSON (cấu trúc chi tiết), SRT (phụ đề khớp mili-giây), CSV (bảng phân cảnh kèm prompt).
- **Âm thanh**: Từng file WAV phân cảnh, Master Audio WAV không nén, Master Audio MP3 192kbps.
- **Bản quyền**: Bản ghi giấy phép bản quyền stock video phục vụ bảo vệ nội dung thương mại.
- **Render Video**: Xuất file MP4 1080p chuẩn H.264 / AAC 30 FPS.

---

## 2. KIẾN TRÚC HỆ THỐNG

```
AutoScript Studio/
├── backend/
│   ├── app/
│   │   ├── config.py           # Cấu hình Pydantic & tự động phát hiện binary
│   │   ├── database.py         # SQLite async engine & AsyncSession
│   │   ├── models.py           # Bảng Project, Transcript, Scene, StockAsset, Job
│   │   ├── schemas.py          # Pydantic schemas xác thực request/response
│   │   ├── core/
│   │   │   ├── ffmpeg.py       # Wrapper FFmpeg / FFprobe xử lý media an toàn
│   │   │   ├── job_runner.py   # Hàng đợi tác vụ ngầm & nhật ký tiến trình
│   │   │   └── anti_repetition.py # Thuật toán chống trùng lặp cảnh quay
│   │   ├── services/
│   │   │   ├── youtube_service.py  # Trích xuất URL & Whisper ASR
│   │   │   ├── ai_rewriter.py      # LLM Provider (Gemini / OpenAI / Groq / Fallback)
│   │   │   ├── stock_service.py    # Adapter Pixabay & Mixkit + xếp hạng clip
│   │   │   ├── tts_service.py      # KittenTTS 2 + EdgeTTS Neural
│   │   │   ├── timeline_service.py # Đồng bộ timeline & chuẩn bị clip
│   │   │   ├── render_service.py   # Render video MP4 & xuất file tài nguyên
│   │   │   └── workflow_manager.py # Bộ điều phối 1-Click Workflow 15 giai đoạn
│   │   └── routers/            # Các API endpoints RESTful
│   └── tests/                  # Bộ test tự động (Pytest)
│
├── frontend/
│   ├── src/
│   │   ├── components/         # Sidebar, Header, OneClickModal...
│   │   ├── pages/              # 8 trang chức năng chuyên biệt
│   │   ├── api/client.ts       # Kết nối API Backend
│   │   └── types/              # Định nghĩa kiểu TypeScript
│
├── projects/                   # Thư mục lưu trữ dự án và media cục bộ
├── start.bat                   # File khởi động 1-click toàn bộ ứng dụng
├── run_backend.bat             # Khởi động Backend FastAPI (Port 8000)
└── run_frontend.bat            # Khởi động Frontend React + Vite (Port 5173)
```

---

## 3. HƯỚNG DẪN KHỞI CHẠY TRÊN WINDOWS 11

### Cách 1: Khởi động 1-Click (Khuyên dùng)
Nhấp đúp vào file:
```cmd
start.bat
```
File này sẽ tự động:
1. Mở cửa sổ Backend FastAPI chạy tại `http://127.0.0.1:8000`
2. Mở cửa sổ Frontend Vite chạy tại `http://127.0.0.1:5173`
3. Tự động mở trình duyệt web hiển thị giao diện AutoScript Studio.

---

### Cách 2: Khởi động thủ công qua dòng lệnh

**Bước 1: Chạy Backend**
```cmd
run_backend.bat
```
Hoặc dùng lệnh PowerShell:
```powershell
$env:PYTHONPATH = "D:\TOOL CONTENT"
& "C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\python\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Bước 2: Chạy Frontend**
```cmd
run_frontend.bat
```
Hoặc:
```powershell
cd "D:\TOOL CONTENT\frontend"
npm run dev
```

---

## 4. CHẠY KIỂM THỬ TỰ ĐỘNG (TEST SUITE)

Để chạy toàn bộ bài kiểm tra Unit test và End-to-end integration test:

```powershell
$env:PYTHONPATH = "D:\TOOL CONTENT"
& "C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\python\python.exe" -m pytest backend/tests -v
```

Kết quả đã kiểm chứng:
- `test_youtube_url_normalization`: Chuẩn hóa URL YouTube chuẩn, Shorts, rút gọn: **PASSED**
- `test_ai_rewriting_and_segmentation`: Tái cấu trúc và tạo từ khóa tiếng Anh: **PASSED**
- `test_stock_candidate_ranking_and_anti_repetition`: Xếp hạng và phạt lặp: **PASSED**
- `test_tts_voice_selection_and_language_safety`: Bảo vệ ngôn ngữ KittenTTS vs Edge: **PASSED**
- `test_ffmpeg_and_ffprobe_presence`: Đo kiểm tra binary FFmpeg: **PASSED**
- `test_full_pipeline_end_to_end`: Quy trình hoàn chỉnh tạo video MP4 1080p: **PASSED**

---

## 5. THÔNG TIN CẤU HÌNH BỔ SUNG

1. **Google Gemini / OpenAI API Key**:
   - Nhập trong giao diện tab **Settings** hoặc điền vào file `.env` (`GEMINI_API_KEY=...`).
   - Nếu chưa nhập API key, hệ thống tự động kích hoạt bộ máy tái cấu trúc ngữ nghĩa thông minh tích hợp sẵn để không làm gián đoạn công việc.

2. **Pixabay Video API Key**:
   - Đăng ký miễn phí tại [Pixabay API](https://pixabay.com/api/docs/) để mở rộng kho hàng triệu video 4K trực tiếp.
   - Nhập key trong tab **Settings**.

3. **KittenTTS 2**:
   - Đã được định vị tự động tại `D:\TTS\KittenTTS` sử dụng venv và cache mô hình CPU.

