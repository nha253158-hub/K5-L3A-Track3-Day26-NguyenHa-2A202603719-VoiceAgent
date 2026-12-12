# Báo cáo nộp bài

## Người nộp

- Họ tên và MSSV (hoặc tên nhóm): Nguyễn Hà - 2A202603719
- Lớp (L3A / L3B): L3A
- Domain đã chọn: Trợ lý Ký túc xá Sinh viên

## Video demo

Dài 1–2 phút, có đủ: một câu trả lời đúng, một câu ngoài phạm vi bị từ chối, một lần ngắt lời bot.
Đặt quyền *Bất kỳ ai có đường liên kết đều xem được*.

Link video: https://drive.google.com/file/d/1rZaebLDb5OD7HSvpFoh3CZCGWRNpeY2Y/view?usp=sharing

Ghi chú: video đã được cắt bớt khoảng 28 giây thời gian chờ xử lý ở câu hỏi về tiếng ồn; các câu trả lời của bot không bị chỉnh sửa.

## Khai báo sử dụng AI

| Công cụ | Dùng cho phần nào |
| --- | --- |
| Antigravity (Gemini) | Hỗ trợ soạn thảo `knowledge/faq.md`, `eval/questions.json`, cài đặt bài nâng cao C (`latency.py`, `test_latency.py`) và hoàn thiện khung tài liệu `ARCHITECTURE.md`, `docs/EVALUATION.md`. |
| Claude (Anthropic) | Thêm STT Gipformer (`gipformer_stt_service.py`), thêm timeout/thử lại cho Edge TTS (`edge_tts_service.py`), cắt video demo. |
