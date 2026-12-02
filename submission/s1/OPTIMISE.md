# S1 — Đo và tối ưu pipeline ResNet-18

## Baseline và profile

Mỗi lượt train một epoch trên 10.000 ảnh và chạy inference trên 2.000 ảnh. Thiết bị là NVIDIA GeForce MX230. Dữ liệu, seed benchmark, model và hàm loss giữ theo harness của lab. Throughput inference tính theo toàn vòng lặp đã làm nóng. p95 tính theo thời gian chạy model của từng batch sau khi tensor đã được chuyển sang GPU. Cold start của lab gồm nạp state vào model, chuẩn bị model và xử lý batch đầu tiên. [Môi trường](../../results/env.json) · [Baseline](../../results/s1/bench_baseline.json) · [Profile](../../results/s1/profile_baseline_summary.json)

Profile baseline ghi trung vị **5,68 ms chờ dữ liệu** và **127,29 ms cho truyền dữ liệu và tính toán** mỗi bước. Trong bảng profiler, `aten::convolution_backward` chiếm 59,26% self CUDA time. Điều đó gợi ý ưu tiên khối tính toán và đồng bộ. Hai số đo trung vị chỉ phân biệt chờ dữ liệu với nhóm truyền và tính toán gộp chung.

## Các lượt thử

### `workers2_verified` · Hai worker DataLoader

Mục tiêu là kiểm tra xem tiền xử lý ảnh nhẹ có hưởng lợi từ hai process hay không. Từ baseline, đặt `NUM_WORKERS=2` cho hai loader. Kết quả giảm train từ 148,01 xuống khoảng 108 ảnh/s và giảm throughput inference từ 341,92 xuống khoảng 87 ảnh/s. Cold start tăng đến khoảng 18,9 s. p95 phần chạy model giảm trong lần này, trong khi thời gian toàn vòng lặp lại tăng. Chi phí `spawn`, import thư viện và phân phối batch trên Windows là các nguyên nhân hợp lý vì profile baseline cho thấy thời gian chờ dữ liệu vốn thấp. Giữ lượt thử để thấy thêm worker không giúp throughput trong môi trường này. [Lượt hai worker](../../results/s1/bench_workers2_verified.json)

### `deferred_loss` · Đọc loss theo nhóm

Quay lại cấu hình loader baseline, sau đó thay mỗi lần `loss.item()` bằng giữ scalar đã `detach()` trên thiết bị. Khi cần in log, chuyển một giá trị trung bình về CPU. Cuối epoch mới trả danh sách giá trị loss. Thử thay đổi này vì `.item()` buộc CPU chờ scalar trên GPU ở mỗi bước. Các bước tối ưu mô hình và kích thước batch giữ nguyên. [Lượt đọc loss theo nhóm](../../results/s1/bench_deferred_loss.json)

### `infer_batch32` · Batch inference 32

Từ `deferred_loss`, tăng `INFER_BATCH` từ 16 lên 32. Nút thắt cần thử là chi phí cố định mỗi lần gọi model và khả năng tận dụng GPU khi có thêm ảnh trong cùng batch. So cả throughput lẫn p95 vì batch lớn có thể làm một lời gọi lâu hơn. [Lượt batch 32](../../results/s1/bench_infer_batch32.json)

### `fused_conv_bn` · Gộp convolution và batch normalization khi inference

Quay về baseline batch 16. Khi model ở chế độ eval, gộp tham số của mỗi cặp convolution và batch normalization thành một convolution để giảm số toán tử GPU riêng khi inference. Code train giữ như baseline. Harness so với model FP32 chưa gộp trên cùng bộ trọng số của lượt đo. [Lượt gộp convolution](../../results/s1/bench_fused_conv_bn.json)

## Bảng đo

| Tag | Train (ảnh/s) | Inference (ảnh/s) | p95 (ms) | Cold start (s) | Agreement | Loss cuối |
|---|---:|---:|---:|---:|---:|---:|
| `baseline` | 148,01 | 341,92 | 79,25 | 0,249 | 100% | 1,924 |
| `workers2_verified` | 107,94 | 87,34 | 31,04 | 18,918 | 100% | 1,858 |
| `deferred_loss` | 129,80 | 285,66 | 79,36 | 0,400 | 100% | 1,850 |
| `infer_batch32` | 81,22 | 366,97 | 281,88 | 0,370 | 100% | 1,881 |
| `fused_conv_bn` | 117,22 | 523,23 | 21,70 | 0,366 | 100% | 1,846 |

Gom đọc loss chưa cải thiện tốc độ train so với baseline trong lần đo này. Code train của `deferred_loss` và `infer_batch32` giống nhau, nhưng số đo train vẫn dao động. Các lượt trên đều vượt ngưỡng agreement 98% và có loss cuối dưới mốc tự kiểm `1,15 × 1,924 ≈ 2,213`. Batch inference 32 có throughput cao hơn baseline đồng thời tăng p95 lên khoảng 282 ms, vượt ngân sách p95 250 ms của dịch vụ S3.

Export **`fused_conv_bn`** vì đạt throughput inference cao nhất trong các lượt đạt ngưỡng agreement và có p95 batch dưới 150 ms. Lượt này đạt 523,23 ảnh/s, tức 1,53× baseline. p95 giảm từ 79,25 xuống 21,70 ms. Cold start tăng từ 0,249 lên 0,366 s. Bước gộp diễn ra lúc chuẩn bị model, nhưng hai số cold start đến từ hai lượt riêng nên chưa tách được chi phí gộp khỏi dao động môi trường. p95 của lab đo ở cấp batch GPU. SLO S3 cần kiểm tra riêng ở cấp request. [S1 export](../../results/s1.json)

## Dấu vết lượt thử cũ

File cũ `bench_workers2.json` được giữ để đối chiếu log. Cấu hình trong file vẫn ghi `NUM_WORKERS=0` và `pipeline_sha` trùng baseline, nên lượt này không được dùng để suy ra tác động của hai worker hoặc chọn cấu hình. Lượt có cấu hình đã xác minh là `workers2_verified`. [Lượt cũ](../../results/s1/bench_workers2.json)
