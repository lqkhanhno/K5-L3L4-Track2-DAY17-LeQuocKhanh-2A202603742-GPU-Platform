# S2 — Từ song song trên laptop đến cụm worker

## Dự đoán và kết quả matrix

Dự đoán cho 8 worker được lưu tại commit `57aae0e`. Mỗi cặp trong bảng ghi **dự đoán → kết quả** theo đơn vị lần so với sequential, tính bằng `T_sequential / T_mode`. Matrix có đủ 12 ô, gồm ba mốc sequential. [Dự đoán gốc](predictions.yaml) · [Matrix](../../results/s2/matrix.json)

| Workload | Threads | Processes | Async |
|---|---:|---:|---:|
| W1 · tính tuyến đường | 0,90 → 0,75 | 1,20 → 1,23 | 1,00 → 0,86 |
| W2 · SHA-256 | 1,20 → 5,33 | 1,20 → 2,16 | 1,00 → 1,14 |
| W3 · gọi HTTP cục bộ | 1,50 → 8,63 | 1,00 → 4,98 | 1,50 → 8,89 |

W1 chạy Python thuần nên các thread cạnh tranh GIL. Vòng lặp async gọi phép tính đồng bộ nên các coroutine cũng chờ nhau. Processes tận dụng nhiều lõi nhưng còn trả chi phí `spawn`, import và gửi công việc. Với W2, hàm băm trên khối dữ liệu lớn nhả GIL nên threads song song được mà ít chi phí khởi tạo hơn processes. Mức 1,14× của W2 async là số đo một lượt, và harness vẫn gọi workload đồng bộ trên một event loop. W3 có thể chồng thời gian chờ I/O bằng cả ba chế độ. Trong lần đo này, threads và async đạt mức cao hơn processes. [Workload](../../lab/s2/workloads.py) · [Harness](../../lab/s2/measure.py)

Trên Windows, process con import lại module. Demo đặt đoạn tạo pool dưới `if __name__ == "__main__"` và giữ `square` ở cấp module. Process runner cũng dùng hàm cấp module để pickle được task. Async lấy `Semaphore(n)` để giới hạn số tác vụ đang chạy, và `gather` trả kết quả theo thứ tự đầu vào. [Demo spawn](../../lab/s2/demo_spawn.py) · [Executors](../../lab/s2/executors.py)

## Scaling và Amdahl

| Số process | Giây | Speed-up | Hiệu suất `S(n)/n` |
|---:|---:|---:|---:|
| 1 | 3,926 | 1,00× | 100% |
| 2 | 1,972 | 1,99× | 99,6% |
| 4 | 1,502 | 2,61× | 65,3% |
| 8 | 2,045 | 1,92× | 24,0% |

Khớp bình phương tối thiểu `T(n)/T(1) − 1/n = s·(1−1/n)` cho `n=2,4,8` được **`s ≈ 0,283`**. Đây là phần tuần tự hiệu dụng của phép đo, gồm cả chi phí vận hành pool mà mô hình gom vào hệ số. Từ 4 lên 8 process thời gian tăng, trong khi mô hình Amdahl với một `s` cố định cho speed-up tăng đơn điệu. Vì vậy nên dùng `s` để mô tả xấp xỉ và chọn 4 process từ số đo W1 trên laptop này. [Kết quả scaling](../../results/s2/scale_w1_processes.json)

## Shard và autoscaler

Shard dùng toàn bộ mã kiện và hash BLAKE2b cố định giữa các process. Lượt chạy chia 6.000 kiện cho 4 process, xử lý đúng một lần toàn bộ, với `missing = 0`, `duplicates = 0` và imbalance 1,031×. [Kết quả shard](../../results/s2/shard.json)

| Chính sách | p95 chờ (s) | Worker-giây | Vượt SLO chờ 2 s | Chi phí mô phỏng |
|---|---:|---:|---:|---:|
| CPU | 224 | 309 | 97,15% | 56.260,8 |
| Queue | 3 | 550 | 9,84% | 619,2 |

Với workload I/O, CPU vẫn thấp khi hàng đợi dài. Queue policy ước lượng tốc độ tăng hàng đợi, tính số worker để giải phóng backlog, tính worker đang khởi động vào số đã cấp và giữ worker một khoảng khi hàng đợi rỗng. Nó dùng thêm 241 worker-giây và giảm chi phí theo công thức của lab. p95 vẫn là 3 giây, cao hơn SLO chờ 2 giây. Hai policy dùng cùng trace và `T_cold = 0,366 s` của lượt `fused_conv_bn`. [Policy CPU](../../results/s2/autoscale_cpu_sim.json) · [Policy queue](../../results/s2/autoscale_queue_sim.json) · [S2 export](../../results/s2.json)
