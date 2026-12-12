# Đánh giá end-to-end — Trợ lý Ký túc xá Sinh viên

Hỏi bằng **giọng nói** toàn bộ câu trong `eval/questions.json` (cấu hình chốt trong
`ARCHITECTURE.md`). Lấy câu STT nghe được và câu bot trả lời từ `logs/transcript-*.jsonl`.

## 1. Retrieval offline

Kết quả chạy lệnh `voice-agent eval`:

```text
Retrieval accuracy: 100% (18/18)
```

## 2. Kết quả bằng giọng nói

Dữ liệu lấy từ `logs/transcript-*.jsonl` (STT Gipformer, TTS Edge). Mới hỏi bằng giọng 5 trong 18 câu của `eval/questions.json`; các câu còn lại chưa chạy bằng giọng nên không có số liệu.

| # | Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| 1 | Mấy giờ ký túc xá đóng cổng buổi tối? | MẤY GIỜ KÝ TÚC XÁ ĐÓNG CỔNG BUỔI TỐI | Cổng mở từ năm giờ sáng đến hai mươi ba giờ tối hằng ngày | Đúng | Khớp `faq.md` |
| 2 | Giá thuê phòng hai người một tháng bao nhiêu? | GIÁ THUÊ PHÒNG HAI NGƯỜI MỘT THÁNG BAO NHIÊU | Phòng dịch vụ hai người: hai triệu bốn trăm nghìn đồng mỗi tháng | Đúng | Khớp `faq.md` |
| 3 | Quy định tiếng ồn và giờ nghỉ ngơi là gì? | QUY ĐỊNH TIẾNG ỒN VÀ GIỜ NGHỈ NGƠI LÀ GÌ | Giờ yên tĩnh trưa 12h–13h30 và tối 23h–6h sáng | Đúng | Khớp `faq.md`; có phiên chờ 33–54s do Edge TTS lỗi kết nối |
| 4 | Đặt đồ ăn shipper giao tới thì ra đâu lấy? | ĐẶT ĐỒ ĂN SHIPPER GIAO TỚI THÌ RA ĐÂU LẤY | Shipper không được vào khu nội trú, nhận hàng ở tủ nhận đồ cổng chính | Đúng | Khớp `faq.md` |
| 5 | Lịch thi cuối kỳ môn giải tích khi nào? (ngoài phạm vi) | LỊCH THI CUỐI KỲ MÔN GIẢI THÍCH KHI NÀO | Xin lỗi, mình chưa có thông tin này trong tài liệu | Từ chối đúng | STT nghe sai "giải tích" thành "giải thích", không ảnh hưởng kết quả |

## 3. Tổng hợp

| Chỉ số | Giá trị |
| --- | --- |
| Trả lời đúng tài liệu (trong phạm vi) | 4 / 4 câu đã hỏi bằng giọng (chưa hỏi hết 15 câu) |
| Từ chối đúng (ngoài phạm vi) | 1 / 1 câu đã hỏi bằng giọng (chưa hỏi hết 3 câu) |
| Câu bịa thông tin | 0 trong các câu đã hỏi |
| Lỗi STT (nghe sai làm hỏng câu trả lời) | Có nghe sai (vd. "giải tích" thành "giải thích") nhưng không làm sai câu trả lời trong 5 câu này; vài phiên khác STT nghe nhầm tiếng nói xung quanh |
| Latency trung bình (s) | 16,4 với cấu hình chốt (7 lượt, median 4,7); xem `ARCHITECTURE.md` mục 4 |

## 4. Phân tích lỗi

- **Độ trễ:** lỗi chính đến từ Edge TTS (server đóng kết nối trước khi gửi audio), không phải STT hay tool. Đã thêm timeout và thử lại nhưng vẫn còn lượt chậm.
- **STT:** Gipformer trả chữ in hoa và đôi khi nghe sai từ gần âm. Ngoài ra có phiên nghe nhầm thành các câu không phải câu hỏi (vd. nói chuyện xung quanh), cần dùng tai nghe có mic.
- **Câu trả lời bị mất chữ đầu:** vài lần bot nói "B cần…" thay vì "Bạn cần…"; chưa xác định nguyên nhân.
- **Phạm vi đánh giá:** chưa hỏi bằng giọng toàn bộ 18 câu nên chưa tính được tỷ lệ đúng trên toàn bộ bộ câu hỏi; retrieval offline đạt 18/18.

## 5. Bài nâng cao C — Đo latency tự động

- Đã cài đặt `TurnLatencyObserver` trong `src/voice_agent/latency.py` và gắn vào `PipelineWorker` trong `src/voice_agent/bot.py`.
- Đã thêm lệnh `voice-agent latency <paths>` trong `src/voice_agent/cli.py` để tính số lượt, trung bình và P90 từ các file `logs/transcript-*.jsonl`.
- Đã kiểm chứng bằng 3 unit test trong `tests/test_latency.py` (đều pass).
