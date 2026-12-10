# Báo cáo Day 24 · Phan Nhật Trường · 2A202603459

Fork: https://github.com/pnt2504/K5-L3A-Track3-Day24-PhanNhatTruong-2A202603459-MCP-A2A-AI-Gateway

## 0. Dự đoán trước thí nghiệm

| Điều kiện | Retries dự đoán | Fallback dự đoán | Cơ sở |
|---|---:|---:|---|
| fault=0 | 0 | 0 | Không tiêm lỗi. |
| fault=0.05 | 20 | 0 | Một phần nhỏ lời gọi lỗi sẽ được retry. |
| fault=0.2 | 100 | 1 | Nhiều lần retry hơn; chuỗi lỗi liên tiếp có thể vượt giới hạn. |

Các giá trị là dự đoán trước khi đo, phụ thuộc số lượng tool được gọi và tính ngẫu nhiên.

Commit dự đoán: `4187a4c`. Số retry thực tế phụ thuộc số lần gọi và lỗi ngẫu nhiên; dự đoán không phải cam kết kết quả.

## 1. Thí nghiệm độ bền

Các số dưới lấy từ `results/runs.csv`, mỗi điều kiện chạy đủ 100 case trên cùng mã workflow.

## 2. Naive so với resilient

Kết quả `simulate`:

| Kịch bản | Naive | Resilient | Lời gọi resilient | Retry | Dedup |
|---|---|---|---:|---:|---:|
| happy_path | OK | OK | 4 | 0 | 0 |
| transient_timeout | CRASH | OK | 3 | 1 | 0 |
| server_503_twice | CRASH | OK | 4 | 2 | 0 |
| hung_call | OK | OK | 3 | 1 | 0 |
| full_outage | CRASH | FALLBACK | 4 | 2 | 0 |
| not_found | CRASH | FALLBACK | 1 | 0 | 0 |
| bad_response | CRASH | FALLBACK | 2 | 0 | 0 |
| duplicate_calls | OK (5 calls) | OK | 2 | 0 | 3 |
| llm_primary_down | CRASH | OK, secondary | 1 | 0 | 0 |
| llm_bad_json | CRASH | OK, secondary | 1 | 0 | 0 |
| llm_all_down | CRASH | FALLBACK, rule | 1 | 0 | 0 |

Ví dụ timeout: naive dừng sau lỗi get_payments; resilient thử lại một lần và hoàn thành. Với duplicate_calls, cache idempotent giảm 5 lời gọi naive xuống 2 lời gọi resilient, 3 lần còn lại lấy từ cache. Mô phỏng LLM là demo hạ tầng; workflow của bài không gọi LLM.

## 4. Giới hạn

| Thành phần mô phỏng | Hệ quả |
|---|---|
| Dữ liệu Olist cũ với refund và lỗi thanh toán tổng hợp | Không suy ra tỷ lệ sự cố trên sàn hiện tại. |
| Lời khách sinh theo mẫu tiếng Anh | Luật từ khóa có thể không hiểu cách diễn đạt tự nhiên khác. |
| Gateway local, lỗi 503 được tiêm ngẫu nhiên | Không phản ánh độ trễ, lỗi tương quan và outage thực tế. |
| Scorer so đáp án có sẵn | Điểm tự động không thay thế đánh giá của nhân viên chăm sóc khách hàng. |

## 5. Ghi nhận hỗ trợ

Codex hỗ trợ lập trình, chạy kiểm thử, đo và soạn báo cáo; nguồn nghiệp vụ là README, GUIDE, policy qua MCP và tài liệu trong repo. Học viên cần đọc, hiểu và tự giải thích quyết định trong workflow trước khi nộp.

### Kết quả đo

| Điều kiện | workflow_sha | requests | server_calls | retries | failures | fallback_cases |
|---|---|---:|---:|---:|---:|---:|
| fault=0 | 1bb7a5583816 | 497 | 497 | 0 | 0 | 0 |
| fault=0.05 | 1bb7a5583816 | 497 | 531 | 34 | 0 | 0 |
| fault=0.2 | 1bb7a5583816 | 497 | 615 | 118 | 0 | 0 |

Ở fault=0.05 có 34 lần gọi bổ sung, và ở fault=0.2 có 118 lần gọi bổ sung, chính là các retry. Không có fallback trong cả ba lần đo; điều này chỉ chứng minh retry đã che được lỗi trong các lần chạy này, không đảm bảo các lần chạy khác. Dự đoán 20 và 100 retry thấp hơn số đo 34 và 118; dự đoán 1 fallback ở fault=0.2 không xảy ra vì không gặp chuỗi lỗi đủ dài vượt giới hạn retry. Không có case fallback tại fault=0.2 trong lần đo.

## 3. Phân tích case ở lần chạy final

### 3.1 L3A_MOCK_007: thiếu bằng chứng

Khách nói đã trả tiền nhưng không có phản hồi. Order agent gọi `get_order`, nhận found=false với ref `ev_MOCK_FUS0zqzs71-kHnZn1985yW9bjkx3Y4m2`. Verifier trả `insufficient_evidence`, confidence 0.2, không hoàn tiền và chuyển kiểm tra thủ công; không thể xem lời khách là xác nhận thanh toán.

### 3.2 L3A_MOCK_021: xung đột ngày giao

Khách nói giao trễ. Order agent lấy order và item, shipment agent lấy tracking ref `ev_MOCK_u0kDNRIt1gRg-qonY7eGJRJlY0NoCGam`; policy data_sources ref `ev_MOCK_vUFJvya911k5q7WsSn-SSk4G4dmCe7pG` ưu tiên shipment. Order ghi 08/01/2018, shipment ghi 09/01/2018; cả hai sau hạn 18/12/2017. Bàn giao trước hạn item nên kết luận `late_delivery_logistics`, confidence 0.9, đề xuất hoàn phí vận chuyển 14.10 BRL.

### 3.3 L3A_MOCK_045: kết luận cần thận trọng

Khách nói chưa nhận hàng; shipment ref `ev_MOCK_gB8DPZMQFBfg3kxfA23YTzBt5lYLF1DG` ghi đã giao, nên hệ thống trả `unsupported_claim`, confidence 0.9, không hoàn. Tracking đã giao không chứng minh chắc người mua thực sự nhận hàng; thực tế cần xác minh bằng chứng giao hàng trước khi kết luận dứt khoát. Đây là giới hạn của luật hiện tại và cần xem xét hạ confidence hoặc điều tra thêm ngoài môi trường bài lab.
