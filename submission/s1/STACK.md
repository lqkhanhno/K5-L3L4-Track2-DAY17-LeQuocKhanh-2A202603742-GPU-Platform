# Môi trường GPU của Lab 17

ResNet-18 được đo trên Windows 11 với Python 3.12.16. Chuỗi từ phần cứng đến framework là:

```text
NVIDIA GeForce MX230 · 2.048 MiB · compute capability 6.1 (sm_61)
  → NVIDIA driver 556.12 trên Windows 11
    → CUDA runtime 11.8 và cuDNN 9.1.0
      → PyTorch 2.7.1+cu118 · torchvision 0.22.1+cu118
        → ResNet-18 và pipeline ảnh của lab
```

Driver cung cấp giao diện để CUDA giao tiếp với GPU. PyTorch dùng CUDA để đưa tensor và phép tính lên thiết bị, đồng thời gọi cuDNN cho các phép tích chập được hỗ trợ. `check env` xác nhận `cuda_available: true`, và benchmark ghi `device: cuda`. [Kiểm tra môi trường](../../results/env.json) · [Benchmark baseline](../../results/s1/bench_baseline.json)

## Wheel cần driver mới hơn

Nếu driver thiếu mức hỗ trợ mà runtime yêu cầu, khởi tạo CUDA có thể trả về `cudaErrorInsufficientDriver`. PyTorch có thể báo driver quá cũ hoặc cho thấy CUDA không khả dụng. Kiểm tra phiên bản driver, CUDA runtime đi kèm wheel và bảng tương thích cho đúng phiên bản. [Tài liệu tương thích CUDA](https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html) · [Mã lỗi CUDA](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html)

## Image chỉ có kernel cho `sm_90`

`sm_90` nhắm đến Hopper, còn MX230 có compute capability 6.1. Nếu image chỉ mang kernel `sm_90` thì khi chạy kernel tương ứng trên MX230, CUDA có thể trả về `cudaErrorNoKernelImageForDevice`. Image dành cho MX230 cần có kernel hoặc PTX phù hợp với thiết bị và driver. [Tương thích kiến trúc CUDA](https://docs.nvidia.com/cuda/cuda-programming-guide/01-introduction/cuda-platform.html) · [Mã lỗi CUDA](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html)
