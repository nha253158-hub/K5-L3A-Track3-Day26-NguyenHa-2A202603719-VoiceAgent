# Voice Agent Architecture Record — Trợ lý Ký túc xá Sinh viên

Team cập nhật tài liệu này cùng source. Ghi quyết định kiểm chứng được (số liệu, file, lệnh),
không ghi API key. `voice-agent submission-check` fail nếu còn dấu hiệu chưa hoàn thiện.

## 1. System overview

**Domain:** Hỏi đáp quy định, chi phí và tiện ích Ký túc xá Sinh viên.
**Người dùng mục tiêu:** Sinh viên nội trú hoặc tân sinh viên cần tra cứu nhanh bằng giọng nói trên trình duyệt.
**Phạm vi:** Giờ đóng mở cửa, đăng ký ở, tiền phòng, điện nước, tiếp khách, bảo trì, gửi xe, wifi, giặt sấy, nấu ăn, nhận đồ shipper, mất thẻ từ, khu tự học, chuyển/trả phòng, bảo vệ khẩn cấp, giờ yên tĩnh, vệ sinh và hoàn tiền cọc. **Ngoài phạm vi:** Lịch thi, học phí, thông tin ngoài ký túc xá (từ chối lịch sự).

```mermaid
flowchart LR
    U(["🧑 Sinh viên"]) -->|giọng nói| T1["WebRTC"]
    T1 --> VAD["Silero VAD<br/>stop 0.2s"]
    VAD --> STT["Gipformer 68M (sherpa-onnx)<br/>local · vi"]
    STT --> LLM["LLM qua OpenRouter<br/>gpt-4o-mini · temp 0.3"]
    LLM <-->|search_knowledge| KB[("📚 knowledge/faq.md<br/>18 mục")]
    LLM --> TTS["Edge TTS<br/>vi-VN-HoaiMyNeural"]
    TTS --> T2["WebRTC"] -->|giọng nói| U
    LLM -.-> LOG[("📝 transcript-*.jsonl")]
    VAD -.->|"TurnLatencyObserver"| LOG

    classDef io fill:#e3f2fd,stroke:#1e88e5,color:#0d47a1
    classDef ai fill:#ede7f6,stroke:#5e35b1,color:#311b92
    classDef data fill:#fff8e1,stroke:#f9a825,color:#5d4037
    class T1,T2 io
    class VAD,STT,LLM,TTS ai
    class KB,LOG data
```

Pipeline bổ sung `TurnLatencyObserver` (`src/voice_agent/latency.py`, bài nâng cao C) gắn vào `PipelineWorker` để tự động đo thời gian từ `UserStoppedSpeakingFrame` đến `BotStartedSpeakingFrame` và ghi bản ghi `role="latency"` vào `logs/transcript-<session>.jsonl`.

## 2. Thành phần và cấu hình chốt

| Thành phần | Provider / model | Tham số chính | Lý do chọn |
| --- | --- | --- | --- |
| STT | Gipformer 68M local (`gipformer_stt_service.py`, sherpa-onnx, int8, greedy search) | `STT_PROVIDER=gipformer`, model `g-group-ai-lab/gipformer1.5-68M-rnnt` | Model tiếng Việt nhẹ chạy được trên CPU, không cần API key; trước đó dùng Whisper `small` |
| LLM | OpenRouter (`openai` compatible) | `LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_MODEL=openai/gpt-4o-mini`, `temperature=0.3` | Dùng 1 key OpenRouter duy nhất, hỗ trợ function calling |
| TTS | Edge TTS (`edge_tts_service.py`) | `TTS_PROVIDER=edge`, `TTS_VOICE=vi-VN-HoaiMyNeural`, timeout 5s/8s, thử lại tối đa 3 lần | Miễn phí, giọng tiếng Việt tự nhiên; server hay đóng kết nối nên cần timeout và thử lại |
| VAD / turn-taking | Silero VAD | `VAD_STOP_SECS=0.2`, `VAD_CONFIDENCE=0.7`, `ALLOW_INTERRUPTIONS=true` | Giá trị khuyến nghị mặc định của Pipecat; hỗ trợ barge-in |
| Knowledge base | 18 mục (`knowledge/faq.md`) | `KB_TOP_K=3`, `KB_MIN_SCORE=0.2` | Đạt 100% (18/18) trên `eval/questions.json` offline |

## 3. Grounding và an toàn

```mermaid
flowchart TD
    Q["Câu hỏi đã nhận dạng"] --> C{"Chào hỏi /<br/>cảm ơn?"}
    C -->|có| R1["Trả lời tự nhiên<br/>không gọi tool"]
    C -->|không| S["search_knowledge(query)"]
    S --> F{"found?"}
    F -->|true| R2["Trả lời ≤ 3 câu ngắn<br/>chỉ từ results"]
    F -->|false| R3["Xin lỗi, mình chưa có thông tin<br/>này trong tài liệu + gợi ý chủ đề khác"]

    classDef ok fill:#e8f5e9,stroke:#43a047,color:#1b5e20
    classDef no fill:#ffebee,stroke:#e53935,color:#b71c1c
    classDef gate fill:#fff3e0,stroke:#fb8c00,color:#e65100
    class R1,R2 ok
    class R3 no
    class C,F gate
```

- System prompt (`src/voice_agent/prompts.py`) bắt buộc gọi `search_knowledge` cho mọi câu hỏi kiến thức, cấm markdown, emoji, bảng và giới hạn tối đa 3 câu ngắn để tối ưu cho TTS.
- Khi `found=false`, LLM trả lời đúng mẫu từ chối lịch sự và gợi ý người dùng hỏi chủ đề khác.
- `TranscriptLogger` (`src/voice_agent/transcript.py`) chỉ ghi text hội thoại và số đo `latency_s`; không ghi audio hay API key.

## 4. Thí nghiệm tuning

> Chạy `voice-agent run` với từng cấu hình (hỏi cùng ≥ 5 câu), sau đó chạy `voice-agent latency logs/transcript-<session>.jsonl` để điền số đo thật vào bảng dưới đây.

| # | Thay đổi so với baseline | Latency TB (s) | Số lần bị cắt lời | Đúng / tổng | Nhận xét |
| --- | --- | ---: | ---: | ---: | --- |
| 0 | Baseline: Whisper `small` + Edge TTS, VAD 0.2 (1 phiên, 14 lượt) | 7,3 (median 4,0; max 38,7) | 2 | không đo | 12/14 lượt dưới 10s; 2 lượt chậm bất thường |
| 1 | Gipformer + Edge TTS chưa có thử lại (3 phiên, 10 lượt) | 20,6 (median 14,5; max 56,4) | 4 | không đo | Chỉ 3/10 lượt dưới 10s; log có lỗi "service closed the connection before sending any audio" |
| 2 | Gipformer + Edge TTS có timeout và thử lại (2 phiên, 7 lượt) | 16,4 (median 4,7; max 53,6) | 3 | không đo | 4/7 lượt dưới 10s; vẫn còn lượt 53,6s và 33,9s |

Ghi chú về cách đo: số lấy từ `latency_s` trong `logs/transcript-*.jsonl` (từ lúc người dùng ngừng nói đến lúc bot bắt đầu nói). Cấu hình mỗi phiên được xác định theo thời điểm chạy và thay đổi `.env`/code, vì log không ghi cấu hình. Cột "bị cắt lời" đếm cả các lần chủ động ngắt khi quay demo. Số lượt ít (7–14) nên chỉ mang tính tham khảo. Chưa đo `VAD_STOP_SECS` khác 0.2, `LLM_MAX_TOKENS` hay `KB_TOP_K`, và chưa đo tỷ lệ đúng theo từng cấu hình (độ chính xác truy xuất offline: 18/18 trong `eval/questions.json`).

**Kết luận cấu hình chốt và trade-off:** Cấu hình đang dùng là Gipformer + Edge TTS có timeout/thử lại (hàng 2). Khi tool và STT xong (khoảng 1–2 giây theo Events), phần lớn thời gian chờ nằm ở Edge TTS: server đóng kết nối rồi bot thử lại, nên có lượt mất 30–55 giây. Thử lại làm median về khoảng 4,7s, gần baseline Whisper (4,0s), nhưng chưa loại hết các lượt chậm. Chưa tách riêng được ảnh hưởng của Gipformer so với Whisper lên độ trễ. Trade-off: STT local và TTS miễn phí không cần key nhưng kém ổn định; muốn ổn định hơn có thể đổi `TTS_PROVIDER=openai` (tốn phí).

## 5. Failure policy

| Tình huống | Hành vi mong muốn | Đã kiểm tra? |
| --- | --- | --- |
| Câu hỏi ngoài tài liệu | Từ chối lịch sự, gợi ý chủ đề khác | Đã kiểm tra offline: 3/3 câu ngoài phạm vi trong `eval/questions.json` trả về `None` (đã kiểm tra thêm bằng giọng nói với câu lịch thi: bot từ chối đúng) |
| STT nghe sai / câu mơ hồ | Hỏi lại một câu ngắn | Đã cấu hình trong `prompts.py` (chờ kiểm tra thực tế qua mic) |
| Người dùng ngắt lời | Bot dừng nói ngay, lắng nghe câu mới (`ALLOW_INTERRUPTIONS=true`) | Đã kiểm tra bằng giọng nói: log có `botInterrupted` và bot trả lời câu mới (xem video demo) |
| Provider lỗi 401/429/timeout | `voice-agent check --online` báo mã lỗi HTTP rõ ràng | Đã có xử lý trong `src/voice_agent/cli.py` |
| Người dùng im lặng lâu | Bot chờ, không tự ngắt đột ngột | Pipeline mặc định `idle_timeout_secs=300` |

## 6. Reproducibility

- Hệ điều hành: Windows · Python `3.13.7` · `pipecat-ai` `1.18.0`
- Cài đặt & kiểm tra offline:
  - `.\.venv\Scripts\ruff.exe check .`
  - `.\.venv\Scripts\pytest.exe -q`
  - `.\.venv\Scripts\voice-agent.exe eval`
- Chạy agent & thống kê latency tự động:
  - `.\.venv\Scripts\voice-agent.exe run`
  - `.\.venv\Scripts\voice-agent.exe latency logs/transcript-*.jsonl`

## 7. Bài nâng cao A — Retrieval bằng embedding

`KB_RETRIEVER=keyword|embedding` chọn retriever (mặc định `keyword`). Bản embedding (`src/voice_agent/embedding_kb.py`) tính cosine giữa câu hỏi và heading + câu trả lời của từng mục, dùng `openai/text-embedding-3-small` qua OpenRouter với ngưỡng `KB_EMBED_MIN_SCORE`. Vector mục được cache ở `.cache/embeddings.json` (đã ignore trong git); mỗi lượt hỏi tốn thêm một lời gọi embedding nên tool chạy trong thread (`asyncio.to_thread`) để không chặn pipeline. Nếu gọi embedding lỗi thì tự dùng tìm kiếm từ khoá. Số liệu trước/sau xem `docs/EVALUATION.md` mục 6: trên bộ câu diễn đạt khác, embedding đạt 79% so với 58% của từ khoá, nhưng trên `eval/questions.json` chỉ đạt 83% so với 100% do khớp nhầm câu ngoài phạm vi, nên mặc định vẫn dùng từ khoá.
