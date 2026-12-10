# Báo cáo Day 24 · Phan Nhật Trường · 2A202603459

Fork: https://github.com/pnt2504/K5-L3A-Track3-Day24-PhanNhatTruong-2A202603459-MCP-A2A-AI-Gateway

## 0. Dự đoán trước thí nghiệm

| Điều kiện | Retries dự đoán | Fallback dự đoán | Cơ sở |
|---|---:|---:|---|
| fault=0 | 0 | 0 | Không tiêm lỗi. |
| fault=0.05 | 20 | 0 | Một phần nhỏ lời gọi lỗi sẽ được retry. |
| fault=0.2 | 100 | 1 | Nhiều lần retry hơn; chuỗi lỗi liên tiếp có thể vượt giới hạn. |

Các giá trị là dự đoán trước khi đo, phụ thuộc số lượng tool được gọi và tính ngẫu nhiên.
