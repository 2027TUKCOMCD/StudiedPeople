# PyTorch를 브라우저에서 돌릴 수 있나 (2026-10-28 조사)

결론: **PyTorch 자체를 브라우저에서 돌리는 실용적인 방법은 아직 없다.** 대신 **PyTorch로 학습하고 ONNX로 내보내 브라우저에서 추론**하는 길이 표준이며, WebGPU는 그 추론을 빠르게 하는 수단이다.

## 선택지

| 방법 | 상태 | 이 프로젝트에 맞나 |
|---|---|---|
| Pyodide에 PyTorch 설치 | Pyodide 패키지 목록에 torch가 없고, 쓸 만한 wasm 빌드도 찾지 못했다. Pyodide 쪽에서도 GPU 가속은 PyTorch·TensorFlow가 WebGPU 백엔드를 먼저 만들어야 한다는 입장 | 안 됨 |
| PyTorch 학습 → `torch.onnx.export` → **ONNX Runtime Web** | 안정. 1.17부터 WebGPU 실행 공급자 정식 지원, 없으면 WASM으로 대체(`executionProviders: ['webgpu', 'wasm']`) | **추천**. 작은 모델은 WASM으로 충분하다는 게 공식 안내 |
| ExecuTorch WebGPU 백엔드 | 실험 단계. 지원하지 않는 연산자가 있으면 자동 대체 없이 실패 | 아직 이르다 |
| numpy만으로 추론(지금 Pyodide 그대로) | 바로 됨 | 로지스틱 회귀·작은 MLP라면 이게 가장 단순 |

## WebGPU 지원 현황

Chrome·Edge(113+, Android 121+), Safari 26(2025-09, macOS·iOS·iPadOS), Firefox 141(Windows)·145(Apple Silicon Mac)에 들어갔다.
Firefox의 Linux·Android는 아직 일부 빌드에서만 된다는 자료가 있어, WASM 대체 경로를 함께 두는 게 안전하다.

## 이 프로젝트에 대한 제안

1. 탐지기 3~4주 차 ML 모델은 **브라우저 추론을 전제로 작게** 만든다(창 특징 20~40개 → 로지스틱 회귀 또는 은닉층 1~2개 MLP).
   학습은 일반 Python(PyTorch든 scikit-learn이든)에서 하고, 가중치를 JSON으로 내보내 numpy로 추론하면 지금 구조(Pyodide 워커)를 그대로 쓴다.
2. 모델이 커지거나(시계열 CNN·GRU 등) PyTorch 기능이 꼭 필요하면 **ONNX로 내보내 ONNX Runtime Web**으로 추론한다.
   이때 실시간 프레임 처리량이 작아(1초에 1스텝) WebGPU보다 WASM이 오히려 단순하고 충분할 가능성이 크다.
3. 어느 경우든 브라우저에서 학습하지는 않는다. 학습 데이터 생성(실험 자동화)·학습·보정은 명령줄에서 한다.
4. 배포 제약: Claude 아티팩트처럼 외부 WebAssembly 내려받기를 막는 곳에서는 ONNX Runtime Web도 Pyodide처럼 못 쓴다.
   Docker frontend 이미지에서는 wasm 파일을 같이 넣어 서빙하면 된다.

## 출처

- [ONNX Runtime: WebGPU Execution Provider](https://onnxruntime.ai/docs/execution-providers/WebGPU-ExecutionProvider.html)
- [ONNX Runtime: Using the WebGPU Execution Provider (tutorial)](https://onnxruntime.ai/docs/tutorials/web/ep-webgpu.html)
- [ONNX Runtime 1.17 release](https://onnxruntime.ai/blogs/ort-1-17-release)
- [ONNX Runtime Web unleashes generative AI in the browser using WebGPU (Microsoft Open Source Blog)](https://opensource.microsoft.com/blog/2024/02/29/onnx-runtime-web-unleashes-generative-ai-in-the-browser-using-webgpu/)
- [ExecuTorch WebGPU backend overview](https://docs.pytorch.org/executorch/main/backends/webgpu/webgpu-overview.html)
- [Pyodide discussion #4623: GPU processes in Pyodide](https://de.github.com/pyodide/pyodide/discussions/4623)
- [Install PyTorch in Pyodide (third-party guide)](https://www.codegenes.net/blog/install-pytorch-pyodide/)
- [web.dev: WebGPU is now supported in major browsers](https://web.dev/blog/webgpu-supported-major-browsers)
- [Wikipedia: WebGPU](https://en.wikipedia.org/wiki/WebGPU)
