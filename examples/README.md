# Workflow mẫu

Import ở **Workflows → Nhập file**. Sau khi import, sửa URL và các bộ chọn (selector) cho khớp trang thật rồi bấm Chạy.

| File | Mô tả |
|---|---|
| `demo-httpbin-form.json` | Demo điền form trên trang công khai httpbin.org, chạy thử được ngay. |
| `dien-form-lap-lai.json` | Kịch bản điền form 4 ô lặp lại: dữ liệu ngẫu nhiên → mở trang → điền → kiểm tra → lưu khi thành công, báo lỗi khi thất bại. |
| `dang-ky-co-cho-captcha.json` | Như trên, thêm bước chờ captcha load xong rồi bấm nút lần 2. |

**Lưu ý về selector:** các id tự sinh như `#el-id-2753-8` (Element UI) đổi mỗi lần tải trang, nên dùng bộ chọn ổn định hơn, ví dụ `.el-form .el-input:nth-of-type(1) input` hoặc `input[placeholder="..."]`.
