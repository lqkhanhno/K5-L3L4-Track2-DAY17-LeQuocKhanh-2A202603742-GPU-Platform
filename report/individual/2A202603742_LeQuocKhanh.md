# Báo cáo Lab 17 · Từ một GPU đến một cụm

- Họ và tên **Lê Quốc Khánh**
- MSSV **2A202603742**
- Học phần **K5 · L3/L4 · Track 2 · Day17**
- Repo cá nhân [GitHub fork](https://github.com/lqkhanhno/K5-L3L4-Track2-DAY17-LeQuocKhanh-2A202603742-GPU-Platform)

## CP1 · Môi trường

S1 sử dụng GPU NVIDIA GeForce MX230 trên Windows 11 với Python 3.12.16, PyTorch 2.7.1+cu118 và CUDA 11.8. Cùng máy chạy S2, đạt kiểm tra spawn và HTTP cục bộ. S1 dùng dữ liệu CIFAR-10 và số đo CUDA trên GPU này. [Khai báo MSSV](../../submission/student.txt) · [GPU](../../results/env.json) · [Laptop](../../results/local.json) · [STACK](../../submission/s1/STACK.md)

## CP2 · Pipeline GPU

Profile baseline cho thấy mỗi bước có trung vị 5,68 ms chờ dữ liệu và 127,29 ms cho nhóm truyền dữ liệu và tính toán. Các lượt thử thêm worker loader, tăng batch inference, gom đọc loss và gộp convolution với batch normalization có tag riêng. Bảng so sánh trong `OPTIMISE.md` ghi throughput, p95, prediction agreement, hàm loss và tag được chọn để xuất sang S2/S3. [Profile](../../results/s1/profile_baseline_summary.json) · [Tối ưu](../../submission/s1/OPTIMISE.md) · [S1 export](../../results/s1.json)

## CP3 · Song song và scaling

Dự đoán được commit tại `57aae0e` trước matrix. Hai lỗi ban đầu đến từ process con import lại đoạn tạo pool và việc pickle `lambda` cục bộ. Bản sửa tách hàm chạy task ra cấp module và dùng `spawn` rõ ràng. Matrix cuối có 12/12 ô. Bốn process cho W1 đạt 2,61× so với một process trong phép đo scaling, còn tám process đạt 1,92×. [Dự đoán](../../submission/s2/predictions.yaml) · [Demo spawn](../../lab/s2/demo_spawn.py) · [Matrix](../../results/s2/matrix.json) · [Scaling](../../results/s2/scale_w1_processes.json)

## CP4 · Shard và autoscale

Chia dữ liệu theo toàn bộ mã kiện giúp 6.000 kiện được xử lý đúng một lần, với imbalance khoảng 1,031×. Mô phỏng kiểm tra policy theo hàng đợi và theo CPU bằng cùng trace và cold start. Bảng tại `FINDINGS.md` ghi chênh lệch p95 chờ, worker-giây và phạt vượt SLO. Các độ trễ chờ này có đơn vị giây và thuộc mô phỏng S2. [Shard](../../results/s2/shard.json) · [FINDINGS](../../submission/s2/FINDINGS.md) · [S2 export](../../results/s2.json)

## CP5 · Thiết kế cho 100 trạm

Thiết kế LogiX-VN tách tầng nhận ảnh trên CPU và tầng phân loại trên GPU. Khi số ảnh mỗi giây thay đổi, công thức `ceil(λ × share / (X × ρ))` cho biết lúc nào cần thêm replica. `X` trên cụm L4, độ trễ dịch vụ và giá GPU đều là giả định cần kiểm chứng trước khi triển khai. Bản thiết kế trình bày cách xử lý camera lỗi, hàng đợi quá tải và model không sẵn sàng. [Thiết kế](../../submission/s3/DESIGN.md) · [Thông số](../../submission/s3/design.yaml) · [Serving](../../submission/s3/manifests/01-serving.yaml) · [Autoscaling](../../submission/s3/manifests/02-autoscaling.yaml)

## Cách dùng Codex

1. **Chuẩn bị môi trường.** Cài thư viện, chuẩn bị dữ liệu CIFAR-10 và kiểm tra Python, CUDA và GPU.
2. **Làm S1.** Đọc log benchmark, giải thích chỉ số `agreement`, chỉnh pipeline và chạy thêm các lượt đo trên GPU của laptop.
3. **Làm S2.** Giải thích cách điền dự đoán, sửa lỗi `spawn` và `lambda`, triển khai async, shard và policy queue. Hỗ trợ xử lý lỗi PowerShell, chạy lại mô phỏng autoscale và xuất kết quả.
4. **Làm S3 và báo cáo.** Dùng kết quả S1/S2 để tính số replica và chi phí, soạn manifest mẫu, viết và chỉnh các bản phân tích, thiết kế và báo cáo cá nhân.

## Nguồn và phạm vi xác minh

- Bài dùng CIFAR-10 của Alex Krizhevsky. Bản lưu trữ của MIT Open Learning khớp checksum nguồn trước khi chạy `s1 data`. [CIFAR-10](https://www.cs.toronto.edu/~kriz/cifar.html) · [Bản sao dữ liệu](https://huggingface.co/datasets/MIT-OL-AI-D/cifar-10-python)
- Tự kiểm đạt 14/14 mục tiến độ, 19/19 mục S3 và 63/67 điểm script công khai. Inference đạt 1,53× baseline, dưới mốc tạm thời 2,00×. Grader tính cả lượt cũ `workers2` khi lấy throughput train cao nhất. Các lượt thay đổi cấu hình đã xác minh chưa cho thấy train nhanh hơn baseline. Manifest là mẫu thiết kế cần image serving và hạ tầng cụm trước khi có thể triển khai. [Điểm tự kiểm](../../results/score_public.json) · [Rubric](../../RUBRIC.md)
