# Architecture Record · Day 24 · Track 3

## 1. Tổng quan

Input → coordinator → specialist → MCP gateway → specialist handoff → verifier → output và trace. Bộ phân loại dùng luật và evidence, không dùng LLM. CLI xử lý 100 case tuần tự.

## 2. Agent và phạm vi

| Agent | Tool | Trách nhiệm |
|---|---|---|
| Coordinator | Không | Điều phối theo case và tổng hợp. |
| Order | get_order, get_order_items | Xác minh đơn, item và seller từ item. |
| Payment | get_payments | Kiểm capture, authorization và số tiền. |
| Refund | get_refunds | Kiểm trạng thái và số tiền refund. |
| Shipment | get_shipment | Kiểm theo dõi và thời điểm bàn giao. |
| Policy | get_policy | Truy xuất chính sách theo nhánh xử lý. |
| Verifier | Không | Kiểm các điều kiện an toàn trước kết luận. |

## 3. Giao tiếp

Coordinator giao từng việc với `case_id`, tool và tham số thuộc đơn đang xét. Agent trả evidence envelope qua `handoff`; trace ghi task_assigned, tool_result_consumed và handoff. Không có vòng giao việc lặp. Gateway xử lý timeout và retry có giới hạn; lỗi không phục hồi chuyển cho CLI fallback.

## 4. Vòng đời evidence

Gateway kiểm schema response. Mỗi ref nhận trong case được ghi vào tool_result_consumed, handoff và output. Không dùng ref xuyên case; không đọc file server. Khi đơn không tồn tại, ref found=false là bằng chứng của việc thiếu dữ liệu. Xung đột ngày giao được ghi trong data_conflicts, chọn shipment theo policy data_sources.

## 5. Xử lý lỗi

Timeout/5xx/429 được gateway retry có giới hạn với backoff và idempotency; hết retry CLI trả insufficient_evidence. Not found hợp lệ được giữ làm evidence; response sai contract bị gateway từ chối. Thiếu ngày, item hoặc trạng thái không rõ được chuyển manual review. Không sử dụng LLM. Xung đột order/shipment dùng policy ưu tiên shipment; không tự chọn khi thiếu dữ liệu.

## 6. Verifier

Trước khi chốt kiểm có evidence và số tiền không âm; nhánh cần hoàn phải có số tiền dương. Refund line và tổng cùng lấy từ một giá trị Decimal làm tròn hai chữ số; no_action không có refund. Entity lấy từ evidence cùng case, confidence trong [0,1]; khi thiếu thông tin cần thiết, hạ xuống insufficient_evidence và không hoàn. Schema được CLI kiểm tra độc lập. Giới hạn: verifier hiện dựa vào việc code xây output từ dữ liệu đã nhận, chưa thực hiện kiểm chéo tổng quát mọi entity/claim.

## 7. Tái lập

Python 3.11, phụ thuộc theo pyproject.toml; xử lý tuần tự, không dùng model hoặc seed riêng. Khởi động server, chạy `python -m student_agent.cli run`, `validate`, `package`, `verify --mssv 2A202603459`. Trên Windows tại đường dẫn Unicode, đặt PYTHONPATH=src và PYTHONUTF8=1. Lỗi được tiêm ngẫu nhiên, số retry có thể khác giữa lần chạy.
