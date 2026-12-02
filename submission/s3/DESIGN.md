# LogiX-VN · Phân loại ảnh kiện hàng cho 100 trạm

## 1. Ứng dụng và tải

Nhân viên kho dùng camera để gợi ý luồng phân loại cho từng kiện. Điểm xuất phát giả định là một trạm chạy một bản ResNet-18. Khi mở rộng lên 100 trạm, mỗi trạm gửi tối đa 6 ảnh/s lúc giao ca, tương ứng 600 request/s. Mỗi request có một ảnh. Giả định lưu lượng trung bình 150 request/s, cao điểm gấp bốn lần trung bình và kéo dài khoảng hai giờ mỗi ngày. Mục tiêu là p95 từ lúc API nhận ảnh hoàn chỉnh đến lúc trả nhãn không quá 250 ms. Số trạm và nhịp camera là giả định để sizing, cần kiểm tra lại bằng log vận hành.

## 2. Nút thắt và bằng chứng

Tầng nhận ảnh tiêu CPU để kiểm kích thước, giải mã và resize. Benchmark GPU dùng ResNet-18 cùng kích thước đầu vào. Profile baseline ghi trung vị 127,29 ms cho nhóm truyền và tính toán, so với 5,68 ms chờ dữ liệu. Throughput và cold start dùng đúng lượt được export, ghi ở `design.yaml`. W1 trong S2 đạt 2,61× ở bốn process và 1,92× ở tám process. Vì vậy tầng nhận ảnh cần thử tải với nhiều process vừa phải trên từng pod trước khi tăng số thread. Hai policy S2 dùng workload I/O mô phỏng và cho thấy CPU thấp vẫn có thể đi kèm hàng đợi dài. Điều đó là cơ sở chọn queue depth cùng tốc độ ảnh vào để scale tầng GPU. [Profile S1](../../results/s1/profile_baseline_summary.json) · [Lượt export S1](../../results/s1.json) · [Scaling S2](../../results/s2/scale_w1_processes.json) · [S2 export](../../results/s2.json)

## 3. Sizing

Mỗi ảnh đi qua cả hai tầng, nên `share = 1`. Tính `N_peak = ceil(λ × share / (X × ρ))` với `ρ = 0,65`. Với GPU, lấy 80% throughput S1, tức `0,8 × 523,23 ≈ 418,59` ảnh/s/replica và cần **3 replica GPU** lúc peak. Hệ số 80% dành biên cho RPC, batch chưa đầy và khác biệt môi trường. Cần load test trên L4 để thay giả định này bằng throughput đo được theo SLO. Với CPU, giả định 220 ảnh/s/replica và trung bình 12 ms/request. Từ đó cần **5 replica CPU** lúc peak. Tầng GPU dùng giả định trung bình 70 ms/request đã kể cả thời gian chờ ghép batch. Sizing dùng **trung bình** cho Little, còn SLO dùng p95.

Tại peak, Little cho trung bình `600 × 0,012 = 7,2` request trong tầng CPU và `600 × 0,070 = 42` trong tầng GPU, gồm yêu cầu chờ và đang xử lý trong mỗi tầng. Tải đi vào trong một cold start giả định là `600 × 2 = 1.200` request ở CPU và `600 × 15 = 9.000` ở GPU. Nếu còn `R` replica GPU Ready, dự trữ tải theo mục tiêu là `max(0, 600 − R × X × 0,65) × 15`. Hàng đợi trực tuyến chỉ được giữ trong ngân sách latency, nên dùng prewarm, giới hạn nhận thêm yêu cầu và trả `429` khi queue quá tuổi. Cold start 15 giây là giả định từ lúc tạo pod trên node có sẵn đến khi Ready, có thêm scheduling, image và warm-up so với phép đo S1. [Bảng sizing](design.yaml)

## 4. Đường đi của request và tín hiệu scale

```mermaid
flowchart LR
    A[Camera trạm phân loại] --> B[API nhận ảnh và kiểm tra giới hạn]
    B --> C[CPU giải mã và resize]
    C --> D[Hàng đợi có giới hạn và ghép batch]
    D --> E[Service dẫn tới pod GPU đã Ready]
    E --> F[Trả nhãn và độ tin cậy]
    D -. số ảnh đang chờ .-> G[KEDA và HPA]
    B -. tốc độ ảnh vào .-> G
    G -. số replica GPU .-> E
```

Tầng CPU là Deployment, scale theo CPU vì giải mã và resize dùng CPU. Tầng GPU là Deployment sau Service nội bộ. KEDA theo dõi số ảnh còn chờ và tốc độ ảnh đã nhận, đồng thời prewarm trước giờ 18:00–20:00 theo giờ Việt Nam. Ghép batch chờ tối đa 15 ms. API đo p95 trực tiếp, giới hạn thời gian chờ theo deadline từng yêu cầu và ngừng nhận thêm khi hết ngân sách. KEDA giữ cửa sổ giảm replica 120 giây để tránh giảm rồi phải khởi động lại ngay. CPU utilization được dùng để giám sát nhưng không đủ để nhận diện backlog ở tầng GPU. [KEDA ScaledObject](https://keda.sh/docs/2.22/reference/scaledobject-spec/) · [KEDA Prometheus](https://keda.sh/docs/2.22/scalers/prometheus/) · [KEDA Cron](https://keda.sh/docs/2.22/scalers/cron/)

## 5. Cấp phát GPU

Mỗi replica dùng một L4 dedicated, 24 GB VRAM, trên pool dành riêng cho inference. Dedicated giúp xác định giới hạn tài nguyên và kiểm soát nhiễu p95 giữa workload. Mức cơ sở hai replica giúp một replica còn có thể xử lý tải trung bình khi replica kia gián đoạn, với điều kiện throughput giả định được xác nhận. Giới hạn GPU trong namespace bằng số replica peak cộng một chỗ cho rolling update. Nếu có thêm nhóm huấn luyện, đặt job trên pool riêng và dùng Kueue `ClusterQueue` với quota danh nghĩa 2 GPU và giới hạn vay 0 để tránh ảnh hưởng pool inference. Dung lượng pool và ngân sách cho GPU dự phòng khi rollout cần được xác nhận trước khi vận hành. [NVIDIA L4](https://www.nvidia.com/en-us/data-center/l4/) · [Quota Kubernetes](https://kubernetes.io/docs/concepts/policy/resource-quotas/) · [Kueue ClusterQueue](https://kueue.sigs.k8s.io/docs/concepts/cluster_queue/)

## 6. Manifest và điều kiện triển khai

`01-serving.yaml` khai báo namespace, Deployment inference, Service nội bộ và yêu cầu một GPU nguyên cho mỗi pod. `/readyz` chỉ trả 200 sau khi tải đúng phiên bản trọng số lên GPU và chạy một batch warm-up thành công. `02-autoscaling.yaml` khai báo KEDA và quota. Đây là manifest của thiết kế. Cụm cần NVIDIA device plugin, node label/taint như trong manifest, KEDA và Prometheus thu metric từ API. Image mang địa chỉ minh họa và cần thay bằng image thật đã đóng gói model cùng các endpoint đã nêu. [Serving](manifests/01-serving.yaml) · [Autoscaling](manifests/02-autoscaling.yaml) · [Readiness trong Kubernetes](https://kubernetes.io/docs/concepts/workloads/pods/probes/) · [Device plugin](https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/device-plugins/)

## 7. Lỗi ứng dụng

| Tình huống | Phát hiện | Phản ứng |
|---|---|---|
| Một camera gửi ảnh tối hoặc JPEG lỗi hàng loạt | Tỷ lệ lỗi decode và ảnh có độ sáng thấp tăng theo mã trạm | Chặn sớm ảnh lỗi, báo nhân viên kiểm tra đèn và đưa kiện vào luồng thủ công |
| Sau mất kết nối, camera phát lại nhiều ảnh cũ | Tăng tỷ lệ khóa trùng `station_id + frame_id`, tuổi ảnh đầu hàng đợi tăng | Bỏ ảnh quá hạn hoặc trùng, giới hạn tốc độ từng trạm và ưu tiên ảnh mới |
| Model sai hash hoặc warm-up GPU lỗi sau cập nhật | Lỗi kiểm tra checksum, startup/readiness probe thất bại, số pod Ready giảm | Giữ replica cũ, dừng rollout và quay lại digest đã chạy tốt |
| Tải dồn bất ngờ vượt công suất Ready | p95 end-to-end, tuổi request lớn nhất trong queue và tỷ lệ `429` tăng | Tăng tới giới hạn GPU, giảm nhịp gửi ở camera và phân loại thủ công khi quá hạn |

## 8. Chi phí và phương án giảm

Giả định giá **0,80 USD/GPU-giờ**, tính phần GPU của replica hoạt động. Chi phí CPU, mạng, lưu trữ và node GPU trống nằm ngoài ước tính này. Duy trì hai GPU cả ngày dùng 48 GPU-giờ. Duy trì ba GPU cả ngày dùng 72 GPU-giờ. Lịch 22 giờ thấp điểm và 2 giờ peak dùng 50 GPU-giờ, tức 40 USD/ngày, tương đương khoảng **0,00309 USD/1.000 request** với `150 × 86.400 = 12.960.000` request/ngày. Cửa sổ chuẩn bị 5 phút và cửa sổ scale-down 120 giây làm chi phí thực cao hơn mô hình hai giờ peak. Phương án rẻ hơn là chạy một replica ngoài cao điểm khi load test xác nhận công suất. Với 22 giờ thấp điểm, giảm một GPU tiết kiệm 22 GPU-giờ, tức 17,60 USD/ngày, đổi lại mất dự phòng GPU và dễ vượt SLO khi một pod lỗi hoặc lưu lượng tăng đột ngột. [Bảng chi phí](design.yaml)
