---
name: photo-gaze-fix
description: Chỉnh hướng ánh mắt và góc nhìn về thẳng camera cho ảnh chân dung hoặc ảnh tập thể nhiều người mà không làm méo mặt, giữ nguyên 100% nét mặt, kính mắt, chữ phông nền và những người xung quanh. Dùng khi người dùng muốn sửa người bị liếc mắt, nhìn lệch hướng, nhắm mắt hoặc quay đầu lệch khỏi ống kính trong ảnh chụp cá nhân/tập thể.
---

# Photo Gaze Fix (Chỉnh ánh mắt & hướng nhìn chống méo mặt)

Quy trình chuẩn chỉnh hướng nhìn tự nhiên cho ảnh chân dung và ảnh tập thể bằng phương pháp **Cắt phóng to từng mặt -> Chỉnh bằng `image-generator` (Nano Banana) -> Ghép phẫu thuật ngược lên ảnh gốc**, đảm bảo không méo mặt, không vỡ chữ phông nền và không ảnh hưởng người không cần sửa.

## Nguyên tắc cốt lõi (Vì sao không chỉnh thẳng cả tấm ảnh)

1. **Không đưa cả ảnh tập thể vào AI vẽ lại một lần:** Trong ảnh 5–10 người, mỗi khuôn mặt chỉ khoảng 80–130px. Vẽ lại cả khung hình sẽ làm biến dạng nhẹ những người vốn đã đẹp, mờ/sai chữ trên băng rôn và làm mặt bị "nhựa" hoặc méo nét.
2. **Phân loại đúng 2 chế độ trước khi sửa:**
   - **Chế độ A — Chỉ dịch tròng mắt (`eye-only`):** Khi góc đầu đã hướng gần thẳng ống kính (lệch dưới ~15 độ), chỉ có tròng mắt/đồng tử nhìn lệch trái, phải hoặc lên/xuống. Tuyệt đối khóa chặt góc đầu, xương hàm, mũi, miệng, gọng kính; khi ghép ngược chỉ lấy **2 hình elip mềm quanh hốc mắt**.
   - **Chế độ B — Xoay nhẹ góc đầu + chỉnh mắt (`head-turn`):** Khi đầu bị quay nghiêng rõ (~20–30 độ sang ngang). Lúc này chỉ dịch tròng mắt 2–3px sẽ vẫn tạo cảm giác đang nhìn lệch; cần xoay nhẹ góc đầu quay thẳng về camera và chỉnh đồng tử nhìn trực diện. **Ưu tiên tìm ảnh mặt chính diện thật của chính người đó trong các tấm chụp liên tiếp cùng buổi** làm ảnh tham chiếu để AI không đoán mò làm méo mặt.
3. **Chống lỗi ghép viền & lệch màu:**
   - Với `head-turn`, mặt nạ phải bao trọn **cả đường viền tóc/cằm cũ lẫn mới** (nhưng dừng trước người đứng cạnh) để không sinh bóng mờ hai viền (ghosting).
   - Cân màu/độ sáng chỉ lấy mẫu trên **vùng da mặt** hoặc vành da quanh mắt — **không** lấy mẫu lẫn tường nền màu mạnh (như tường xanh/đỏ) gây ám màu da.

---

## Quy trình thực hiện (5 bước)

### Bước 1: Khảo sát toàn bộ ảnh đầu vào & lập bảng phân loại
1. Kiểm tra kích thước (resolution) của tất cả ảnh người dùng tải lên.
2. Chọn **ảnh nền chính (base photo)** có bố cục đẹp nhất (đủ người, đủ phông nền, sắc nét, ít người lỗi nhất).
3. Cắt dải phóng to khuôn mặt những người cần chỉnh từ ảnh nền chính và từ các ảnh chụp cùng loạt (nếu người dùng gửi nhiều tấm) rồi đọc bằng `read_file` (`MediaResolution: "high"`).
4. Phân tích rõ cho từng người cần chỉnh:
   - Hướng lệch thực tế của tròng mắt (theo góc nhìn người xem: lệch trái ảnh hay lệch phải ảnh).
   - Góc đầu: chọn `eye-only` (lệch đầu <= 15 độ) hay `head-turn` (lệch đầu > 15–20 độ).
   - Nếu chọn `head-turn`, kiểm tra xem có tấm ảnh khác chụp người đó ở góc chính diện để cắt làm ảnh tham chiếu (`ref_*.png`) hay không.

### Bước 2: Cắt ảnh vuông độ phân giải cao cho từng người
Dùng script đi kèm `scripts/gaze_composite.py` (chỉ cần `Pillow` + `numpy`, không cần OpenCV) để cắt mỗi mục tiêu thành 1 khung vuông 1:1 có đủ vùng đầu + vai và phóng to lên `840x840` (`LANCZOS`), đồng thời lưu tệp tọa độ `boxes.json` để ghép ngược chính xác từng pixel:

```bash
python scripts/gaze_composite.py crop \
  --base "<duong_dan_anh_goc>" \
  --out "<thu_muc_scratch>" \
  --boxes "<thu_muc_scratch>/in_boxes.json" \
  --size 840
```
*(Ghi chú: `--boxes` và `--edits` đều hỗ trợ truyền trực tiếp chuỗi JSON hoặc đường dẫn file `.json`, khuyến nghị dùng file `.json` để tương thích tuyệt đối cả Windows PowerShell lẫn Bash/Zsh.)*

Mở xem lại các file `in_*.png` vừa cắt để chắc chắn khuôn mặt mục tiêu nằm gọn giữa khung hình.

### Bước 3: Gọi `image-generator` song song cho từng khuôn mặt
Gọi song song `invoke_subagent` (`TypeName: "image-generator"`) cho từng người (mỗi subagent chỉ xử lý **1 khuôn mặt trung tâm** để tập trung độ phân giải tối đa).

- **Mẫu prompt cho Chế độ A (`eye-only`):**
  - Chỉ định rõ người mục tiêu ở giữa khung (màu áo, có đeo kính hay không).
  - Nêu rõ hướng lệch hiện tại và hướng dịch cần thiết (ví dụ: tròng mắt đang lệch sang trái ảnh -> dịch nhẹ cả 2 tròng mắt sang phải vào tâm mắt để nhìn thẳng ống kính, giữ ánh sáng phản chiếu tự nhiên trong mắt).
  - Ràng buộc bất biến: giữ nguyên 1:1 khung hình, KHÔNG xoay đầu, KHÔNG đổi xương hàm/mũi/miệng/nụ cười/gọng kính/tóc/màu da/phông nền/người đứng cạnh.

- **Mẫu prompt cho Chế độ B (`head-turn`, có ảnh tham chiếu chính diện `ref_*.png`):**
  - Truyền cả `in_<id>.png` (ảnh đích cần giữ bố cục, nụ cười, ánh sáng, phông nền) và `ref_<id>.png` (ảnh tham chiếu cấu trúc mặt chính diện thật).
  - Yêu cầu xoay nhẹ phần đầu về thẳng ống kính khớp tỷ lệ khuôn mặt từ `ref_<id>.png`, nhưng **giữ nguyên nụ cười và tông màu da sáng của `in_<id>.png`**, đồng thời chỉnh cả 2 tròng mắt nhìn thẳng ống kính.

> Lưu ý: `image-generator` lưu ảnh trực tiếp vào thư mục artifact của phiên hiện tại với hậu tố timestamp `.jpg`. Luôn dùng `read_file` (`MediaResolution: "high"`) kiểm tra từng ảnh AI trả về trước khi ghép.

### Bước 4: Kiểm tra căn chỉnh & ghép phẫu thuật ngược lên ảnh gốc
1. Kiểm tra độ lệch tọa độ `(dx, dy)` và tự động dò tâm 2 hốc mắt bằng lệnh `detect`:
```bash
python scripts/gaze_composite.py detect \
  --scratch "<thu_muc_scratch>" \
  --edits "<thu_muc_scratch>/edits.json"
```
2. Ghép ngược lên ảnh gốc bằng lệnh `composite` (truyền cấu hình mặt nạ JSON cho từng người — hỗ trợ kết hợp cả `eye-only` và `head-turn` trên cùng 1 tấm ảnh):
```bash
python scripts/gaze_composite.py composite \
  --base "<duong_dan_anh_goc>" \
  --scratch "<thu_muc_scratch>" \
  --config "<thu_muc_scratch>/composite_config.json" \
  --output "<thu_muc_artifact>/group_gaze_fixed.jpg" \
  --compare "<thu_muc_artifact>/before_after_faces.jpg"
```

Cấu trúc `composite_config.json`:
```json
{
  "p1": {
    "edit": "C:/.../out_p1_frontal.jpg",
    "mode": "head-turn",
    "head_ellipse": [68, 46, 194, 192],
    "neck_polygon": [[78, 145], [168, 160], [156, 206], [76, 196]],
    "feather": 4.0,
    "soften": 0.3,
    "skin_box": [100, 85, 165, 160]
  },
  "p2": {
    "edit": "C:/.../edit_p2.jpg",
    "mode": "eye-only",
    "eyes": [[128, 113, 15, 9], [161, 116, 15, 9]],
    "feather": 2.0,
    "soften": 0.0
  }
}
```
- Trong `eye-only`: mỗi phần tử trong `eyes` là `[cx, cy, rx, ry]` theo tọa độ ảnh crop gốc (`orig_<id>.png`). **Nên đặt `soften: 0.0` và `feather: 2.0`** để tránh làm nhòe biên đồng tử (đặc biệt với người đeo kính hoặc có tròng mắt sáng màu).
- Trong `head-turn`: `head_ellipse` là `[x0, y0, x1, y1]`, `neck_polygon` là danh sách đỉnh `[x, y]`, `skin_box` là `[x0, y0, x1, y1]` vùng da mặt trung tâm dùng để cân màu an toàn không bị ám màu tường.

### Bước 5: Kiểm định thị giác bắt buộc (Visual QA Gate) & bàn giao
1. Đọc đồng thời 3 ảnh ở `MediaResolution: "high"`:
   - `mask_check.jpg`: xác nhận hình elip mắt khớp chính xác từng hốc mắt; vùng mặt nạ đầu không đè vào người bên cạnh hoặc chi tiết phông nền thừa.
   - `before_after_faces.jpg`: soi cận cảnh từng mặt Trước/Sau — kiểm tra ánh mắt đã nhìn thẳng chưa, có bóng mờ viền tóc/cằm không, có bị lệch màu da hay méo gọng kính không.
   - `group_gaze_fixed.jpg`: kiểm tra tổng thể sự đồng nhất ánh nhìn giữa tất cả mọi người trong ảnh.
2. Nếu phát hiện bất kỳ lỗi viền, bóng mờ hay góc nhìn chưa đủ thẳng -> điều chỉnh lại tọa độ mặt nạ hoặc chạy lại riêng khuôn mặt đó trước khi gửi người dùng.
3. Tạo một artifact Markdown trình bày carousel Trước/Sau toàn ảnh + dải so sánh cận cảnh các khuôn mặt đã chỉnh + link tải trực tiếp `file://` tới ảnh thành phẩm.
