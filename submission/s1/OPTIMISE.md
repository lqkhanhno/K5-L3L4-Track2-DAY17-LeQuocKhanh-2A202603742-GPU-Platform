# S1 — Đo và tối ưu pipeline ResNet-18

## Baseline và profile

Máy dùng GPU NVIDIA GeForce MX230. Mỗi lượt train một epoch trên 10.000 ảnh rồi chạy inference trên 2.000 ảnh. Các lượt dùng chung dữ liệu, seed, ResNet-18 và hàm loss của lab. Khi đọc bảng, mình xem throughput để biết cả vòng lặp xử lý được bao nhiêu ảnh mỗi giây sau khi làm nóng. p95 chỉ đo thời gian chạy model trên từng batch sau khi dữ liệu đã lên GPU. Cold start tính từ lúc nạp trọng số vào model đến khi xử lý xong batch đầu. [Môi trường](../../results/env.json) · [Baseline](../../results/s1/bench_baseline.json) · [Profile](../../results/s1/profile_baseline_summary.json)

Điểm mình chú ý nhất trong profile là mỗi bước chỉ chờ dữ liệu **5,68 ms**, còn phần chuyển dữ liệu và tính toán mất **127,29 ms**. Cả hai đều là trung vị. `aten::convolution_backward` chiếm 59,26% self CUDA time trong bảng profiler. Vì vậy mình ưu tiên xem phần tính toán và đồng bộ. Số 127,29 ms gộp cả truyền dữ liệu lẫn tính toán nên chưa biết riêng mỗi phần mất bao lâu.

## Các lượt thử

### `workers2_verified` · Hai worker DataLoader

Lượt này đổi `NUM_WORKERS` từ 0 lên 2 để xem hai loader có lấy ảnh nhanh hơn không. Train giảm từ 148 xuống 108 ảnh/s, inference giảm từ 342 xuống 87 ảnh/s và cold start tăng lên 18,9 s. p95 chạy model có giảm, nhưng tính cả vòng lặp thì tốc độ xử lý ảnh vẫn thấp hơn. Mình nghĩ `spawn`, import thư viện và chuyển batch giữa các process trên Windows có thể góp phần làm chậm. Profile baseline cũng cho thấy thời gian chờ dữ liệu vốn đã thấp. [Lượt hai worker](../../results/s1/bench_workers2_verified.json)

### `deferred_loss` · Đọc loss theo nhóm

Lượt này đưa số worker về 0 rồi đổi cách đọc loss. `loss.item()` ở mỗi bước làm CPU phải đợi một giá trị từ GPU. Code giữ scalar đã `detach()` trên GPU, chỉ lấy trung bình khi in log và gom giá trị cuối epoch. Batch và cách cập nhật model giữ như baseline. [Lượt đọc loss theo nhóm](../../results/s1/bench_deferred_loss.json)

### `infer_batch32` · Batch inference 32

Từ `deferred_loss`, lượt này chỉ tăng batch inference từ 16 lên 32. Mình muốn xem xử lý nhiều ảnh hơn mỗi lần gọi model có tăng throughput không. Một batch lớn cũng có thể chạy lâu hơn, nên mình xem cả p95 trước khi chọn. [Lượt batch 32](../../results/s1/bench_infer_batch32.json)

### `fused_conv_bn` · Gộp convolution và batch normalization khi inference

Lượt này quay về baseline với batch 16. Khi model ở chế độ `eval`, code gộp từng cặp convolution và batch normalization thành một convolution để GPU chạy ít toán tử hơn. Code train giữ như baseline. Lab so nhãn với model FP32 chưa gộp trên cùng bộ trọng số để kiểm tra dự đoán. [Lượt gộp convolution](../../results/s1/bench_fused_conv_bn.json)

## Bảng đo

| Tag | Train (ảnh/s) | Inference (ảnh/s) | p95 (ms) | Cold start (s) | Agreement | Loss cuối |
|---|---:|---:|---:|---:|---:|---:|
| `baseline` | 148,01 | 341,92 | 79,25 | 0,249 | 100% | 1,924 |
| `workers2_verified` | 107,94 | 87,34 | 31,04 | 18,918 | 100% | 1,858 |
| `deferred_loss` | 129,80 | 285,66 | 79,36 | 0,400 | 100% | 1,850 |
| `infer_batch32` | 81,22 | 366,97 | 281,88 | 0,370 | 100% | 1,881 |
| `fused_conv_bn` | 117,22 | 523,23 | 21,70 | 0,366 | 100% | 1,846 |

Gom đọc loss chưa làm train nhanh hơn baseline. `deferred_loss` và `infer_batch32` dùng cùng code train nhưng throughput train vẫn chênh nhau, nên mình xem đây là kết quả theo từng lượt đo. Cả năm lượt đều đạt agreement 100% và có loss cuối dưới mốc tự kiểm khoảng 2,213. Batch 32 đẩy throughput lên gần 367 ảnh/s, nhưng p95 riêng của model đã khoảng 282 ms. Mức này vượt cả ngân sách 250 ms cho một request ở S3.

Mình chọn **`fused_conv_bn`** vì đây là lượt có throughput cao nhất trong nhóm đạt agreement tối thiểu 98% và p95 batch dưới 150 ms. Kết quả là 523,23 ảnh/s, tức 1,53× baseline. p95 giảm từ 79,25 xuống 21,70 ms. Cold start tăng từ 0,249 lên 0,366 s. Bước gộp nằm trong lúc chuẩn bị model, nhưng hai lượt đo chưa đủ để kết luận toàn bộ chênh lệch đến từ bước này. SLO S3 vẫn cần kiểm tra lại bằng thời gian của cả request. [S1 export](../../results/s1.json)

## Dấu vết lượt thử cũ

File cũ `bench_workers2.json` được giữ để đối chiếu log. Cấu hình trong file vẫn ghi `NUM_WORKERS=0` và `pipeline_sha` trùng baseline, nên lượt này không được dùng để suy ra tác động của hai worker hoặc chọn cấu hình. Lượt có cấu hình đã xác minh là `workers2_verified`. [Lượt cũ](../../results/s1/bench_workers2.json)
