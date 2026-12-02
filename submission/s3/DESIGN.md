# LogiX-VN · Phân loại ảnh kiện hàng cho 100 trạm

## 1. Ứng dụng và tải

Mình chọn bài toán phân loại kiện hàng vì có thể dùng lại ResNet-18 đã đo ở S1. Camera chụp ảnh kiện, hệ thống trả nhãn để nhân viên biết nên đưa kiện vào luồng nào. Mình lấy mốc từ 1 lên 100 trạm. Nếu mỗi trạm gửi 6 ảnh/s lúc giao ca và mỗi request có một ảnh thì hệ thống nhận tối đa 600 request/s. Mình giả định tải trung bình là 150 request/s và cao điểm kéo dài 2 giờ mỗi ngày. Mục tiêu p95 là 250 ms, tính từ lúc API nhận đủ ảnh đến lúc trả nhãn. Các giả định về tải cần đối chiếu với log camera khi có hệ thống thật.

## 2. Nút thắt và bằng chứng

Mình tách bước nhận ảnh và bước chạy model. CPU kiểm tra kích thước, giải mã JPEG và resize. GPU chạy ResNet-18. Profile S1 cho thấy phần truyền và tính toán mất 127,29 ms mỗi bước theo trung vị, so với 5,68 ms chờ dữ liệu. Đây là số đo của pipeline train trên laptop. Với tầng nhận ảnh, W1 ở S2 nhắc mình thử nhiều cấu hình process trước khi chọn, vì 4 process đạt 2,61× còn 8 process chỉ đạt 1,92× trong bài test đó. Mô phỏng S2 cũng cho thấy CPU thấp dù queue dài, nên tầng GPU sẽ scale theo số ảnh đang chờ và tốc độ ảnh vào. [Profile S1](../../results/s1/profile_baseline_summary.json) · [Lượt export S1](../../results/s1.json) · [Scaling S2](../../results/s2/scale_w1_processes.json) · [S2 export](../../results/s2.json)

## 3. Sizing

Mỗi ảnh đi qua cả hai tầng nên `share = 1`. Mình tính số replica theo `ceil(λ × share / (X × ρ))` và đặt `ρ = 0,65` để chừa công suất cho lúc tải tăng.

- **CPU:** Giả định một replica xử lý 220 ảnh/s và mỗi request mất trung bình 12 ms. Lúc peak cần `ceil(600 / (220 × 0,65)) = 5` replica.
- **GPU:** S1 đo được 523,23 ảnh/s trên MX230. Mình lấy 80% làm mốc sizing, tức 418,59 ảnh/s/replica, để chừa biên cho RPC, batch chưa đầy và khác biệt môi trường. Lúc peak cần `ceil(600 / (418,59 × 0,65)) = 3` replica. Chọn trung bình 70 ms/request, tính cả chờ ghép batch. Cần đo lại throughput và p95 trên L4 trước khi dùng các mốc này.

Theo Little, `L = λ × W`. Dùng thời gian trung bình ở trên, lúc peak có khoảng `600 × 0,012 = 7,2` request ở tầng CPU và `600 × 0,070 = 42` ở tầng GPU, tính cả chờ lẫn đang xử lý. Nếu cold start là 2 s ở CPU và 15 s ở GPU, hệ thống sẽ nhận tương ứng 1.200 và 9.000 request trong khoảng đó. Với `R` replica GPU đang Ready, phần tải vượt công suất mục tiêu trong lúc chờ là `max(0, 600 − R × X × 0,65) × 15`. Mốc 15 s tính từ lúc tạo pod trên node có sẵn đến Ready, gồm cả xếp lịch, chuẩn bị image và warm-up. Với SLO 250 ms, mình sẽ bật thêm pod trước giờ cao điểm và trả `429` nếu hàng đợi đã quá tuổi. [Bảng sizing](design.yaml)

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

Tầng nhận ảnh là Deployment scale theo CPU vì giải mã và resize dùng nhiều CPU. Tầng GPU cũng là Deployment, nằm sau một Service nội bộ. KEDA nhìn số ảnh chờ và tốc độ ảnh vào, đồng thời tăng số pod từ 17:55 cho cao điểm 18:00–20:00 theo giờ Việt Nam. Mình đặt thời gian ghép batch tối đa 15 ms. API đo p95 từ đầu đến cuối và giới hạn chờ theo deadline của từng request. Khi tải giảm, HPA giữ cửa sổ 120 s để tránh vừa hạ pod xong lại phải bật lên. [KEDA ScaledObject](https://keda.sh/docs/2.22/reference/scaledobject-spec/) · [KEDA Prometheus](https://keda.sh/docs/2.22/scalers/prometheus/) · [KEDA Cron](https://keda.sh/docs/2.22/scalers/cron/)

## 5. Cấp phát GPU

Mình chọn một L4 24 GB riêng cho mỗi pod để dễ kiểm soát p95 khi chạy cùng các workload khác. Giữ ít nhất 2 pod. Nếu một pod lỗi, pod còn lại vẫn đủ cho tải trung bình theo giả định sizing. Lúc peak cần 3 GPU, còn quota namespace là 4 để có một chỗ trống cho rolling update. Nếu có nhóm train dùng chung cụm, mình sẽ tách job sang pool khác, đặt quota Kueue là 2 GPU và giới hạn vay bằng 0 để tránh tranh GPU với inference. [NVIDIA L4](https://www.nvidia.com/en-us/data-center/l4/) · [Quota Kubernetes](https://kubernetes.io/docs/concepts/policy/resource-quotas/) · [Kueue ClusterQueue](https://kueue.sigs.k8s.io/docs/concepts/cluster_queue/)

## 6. Manifest và điều kiện triển khai

File `01-serving.yaml` tạo namespace, Deployment và Service nội bộ, với một GPU cho mỗi pod. Service chỉ gửi request đến pod Ready. Endpoint `/readyz` chỉ nên trả 200 sau khi nạp đúng trọng số và chạy thành công một batch warm-up trên GPU. File `02-autoscaling.yaml` đặt giới hạn replica và quota. Để chạy thiết kế, cần thay image minh họa bằng image có model và endpoint thật, rồi cấu hình NVIDIA device plugin, label/taint của node, KEDA và Prometheus. [Serving](manifests/01-serving.yaml) · [Autoscaling](manifests/02-autoscaling.yaml) · [Readiness trong Kubernetes](https://kubernetes.io/docs/concepts/workloads/pods/probes/) · [Device plugin](https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/device-plugins/)

## 7. Lỗi ứng dụng

| Tình huống | Phát hiện | Phản ứng |
|---|---|---|
| Một camera gửi ảnh tối hoặc JPEG lỗi hàng loạt | Tỷ lệ lỗi decode và ảnh có độ sáng thấp tăng theo mã trạm | Chặn sớm ảnh lỗi, báo nhân viên kiểm tra đèn và đưa kiện vào luồng thủ công |
| Sau mất kết nối, camera phát lại nhiều ảnh cũ | Tăng tỷ lệ khóa trùng `station_id + frame_id`, tuổi ảnh đầu hàng đợi tăng | Bỏ ảnh quá hạn hoặc trùng, giới hạn tốc độ từng trạm và ưu tiên ảnh mới |
| Model sai hash hoặc warm-up GPU lỗi sau cập nhật | Lỗi kiểm tra checksum, startup/readiness probe thất bại, số pod Ready giảm | Giữ replica cũ, dừng rollout và quay lại digest đã chạy tốt |
| Tải dồn bất ngờ vượt công suất Ready | p95 end-to-end, tuổi request lớn nhất trong queue và tỷ lệ `429` tăng | Tăng tới giới hạn GPU, giảm nhịp gửi ở camera và phân loại thủ công khi quá hạn |

## 8. Chi phí và phương án giảm

Mình tạm lấy giá **0,80 USD/GPU-giờ** và chỉ tính GPU đang phục vụ. Hai GPU chạy cả ngày dùng 48 GPU-giờ, còn ba GPU dùng 72 GPU-giờ. Theo lịch 22 giờ chạy 2 GPU và 2 giờ chạy 3 GPU, tổng là 50 GPU-giờ hay 40 USD/ngày. Với 12.960.000 request/ngày, chi phí khoảng **0,00309 USD/1.000 request**. Số này chưa gồm CPU, mạng, lưu trữ, node GPU trống và thời gian tăng pod sớm hoặc giảm pod muộn.

Có thể xuống 1 GPU ngoài giờ cao điểm nếu load test cho thấy vẫn đủ công suất. Với 22 giờ thấp điểm, cách này tiết kiệm 17,60 USD/ngày. Đổi lại, nếu pod duy nhất lỗi hoặc tải tăng đột ngột thì dễ vượt SLO hơn. [Bảng chi phí](design.yaml)
