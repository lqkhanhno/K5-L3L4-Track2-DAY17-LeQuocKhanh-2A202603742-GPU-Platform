# S2 — Từ song song trên laptop đến cụm worker

## Dự đoán và kết quả matrix

Mình chọn 8 worker và lưu dự đoán ở commit `57aae0e` trước khi đo. Mỗi ô trong bảng ghi **dự đoán → kết quả**, tính bằng thời gian chạy tuần tự chia cho thời gian của chế độ đang xét. Matrix đủ 12 ô, tính cả ba lượt tuần tự. [Dự đoán gốc](predictions.yaml) · [Matrix](../../results/s2/matrix.json)

| Workload | Threads | Processes | Async |
|---|---:|---:|---:|
| W1 · tính tuyến đường | 0,90 → 0,75 | 1,20 → 1,23 | 1,00 → 0,86 |
| W2 · SHA-256 | 1,20 → 5,33 | 1,20 → 2,16 | 1,00 → 1,14 |
| W3 · gọi HTTP cục bộ | 1,50 → 8,63 | 1,00 → 4,98 | 1,50 → 8,89 |

- **W1:** Dự đoán cho processes khá sát, 1,20× so với 1,23×. Threads và async đều chậm hơn chạy tuần tự. W1 chạy Python thuần nên threads cạnh tranh GIL, còn async gọi phép tính đồng bộ và chặn event loop. Processes dùng được nhiều lõi nhưng có thêm thời gian `spawn`, import và gửi task. [Workload](../../lab/s2/workloads.py) · [Harness](../../lab/s2/measure.py)
- **W2:** Mình đánh giá thấp threads. Kết quả là 5,33×, cao hơn nhiều so với dự đoán 1,20×. SHA-256 nhả GIL khi băm khối dữ liệu lớn, nên các thread làm việc song song mà không phải khởi tạo process. Async đạt 1,14× trong lần đo này. Hàm băm vẫn chạy đồng bộ trên event loop, nên một lượt đo chưa đủ để kết luận async giúp tăng tốc. [Workload](../../lab/s2/workloads.py) · [Harness](../../lab/s2/measure.py)
- **W3:** Đây là chỗ mình đoán thấp nhất. Threads và async lần lượt đạt 8,63× và 8,89× vì request này có thể chờ HTTP trong lúc request khác đang chạy. Processes cũng chồng được thời gian chờ và đạt 4,98×, nhưng còn chi phí tạo process. [Workload](../../lab/s2/workloads.py) · [Harness](../../lab/s2/measure.py)

Lỗi mình gặp lúc đầu liên quan đến `spawn` và `lambda`. Trên Windows, process con import lại module. Đặt đoạn mở pool dưới `if __name__ == "__main__":` giúp phần này chỉ chạy ở process chính. Hàm gửi cho worker được đặt ở cấp module để pickle được. Phần async dùng `Semaphore(n)` để giới hạn số tác vụ cùng chạy và `gather` để giữ thứ tự kết quả. [Demo spawn](../../lab/s2/demo_spawn.py) · [Executors](../../lab/s2/executors.py)

## Scaling và Amdahl

| Số process | Giây | Speed-up | Hiệu suất `S(n)/n` |
|---:|---:|---:|---:|
| 1 | 3,926 | 1,00× | 100% |
| 2 | 1,972 | 1,99× | 99,6% |
| 4 | 1,502 | 2,61× | 65,3% |
| 8 | 2,045 | 1,92× | 24,0% |

Khớp `T(n)/T(1) − 1/n = s·(1−1/n)` theo bình phương tối thiểu cho `n=2,4,8` cho kết quả **`s ≈ 0,283`**. Hệ số này gộp phần chạy tuần tự và chi phí vận hành pool vào cùng một con số. Amdahl với `s` cố định dự đoán speed-up tăng khi thêm process. Số đo cho thấy từ 4 lên 8 process, thời gian lại tăng từ 1,502 lên 2,045 s. Vì vậy mình chọn 4 process cho W1 trên laptop này và xem `s` là giá trị xấp xỉ. [Kết quả scaling](../../results/s2/scale_w1_processes.json)

## Shard và autoscaler

Shard dùng toàn bộ mã kiện và hash BLAKE2b cố định giữa các process. Lượt chạy chia 6.000 kiện cho 4 process, xử lý đúng một lần toàn bộ, với `missing = 0`, `duplicates = 0` và imbalance 1,031×. [Kết quả shard](../../results/s2/shard.json)

| Chính sách | p95 chờ (s) | Worker-giây | Vượt SLO chờ 2 s | Chi phí mô phỏng |
|---|---:|---:|---:|---:|
| CPU | 224 | 309 | 97,15% | 56.260,8 |
| Queue | 3 | 550 | 9,84% | 619,2 |

Điểm mình rút ra là CPU vẫn thấp dù hàng đợi I/O đang dài. Policy queue nhìn số việc đang chờ và tốc độ hàng đợi tăng để quyết định số worker. Nó tính cả worker đang khởi động và đợi hàng đợi rỗng một lúc mới giảm worker. Cùng trace và `T_cold = 0,366 s` từ S1, policy queue tốn thêm 241 worker-giây nhưng kéo p95 chờ từ 224 s xuống 3 s. Chi phí mô phỏng giảm vì số giây chờ bị phạt giảm mạnh. p95 còn cao hơn SLO chờ 2 s. [Policy CPU](../../results/s2/autoscale_cpu_sim.json) · [Policy queue](../../results/s2/autoscale_queue_sim.json) · [S2 export](../../results/s2.json)
