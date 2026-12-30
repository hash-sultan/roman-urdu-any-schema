#!/usr/bin/env bash
# Installs the tool that runs our models, built for Kaggle's T4 graphics cards.
#
# Building it is slow. The result is saved in /kaggle/working/wheels, so if you
# add that file to a later session as an input, this script uses it instead.
set -euo pipefail
cd "$(dirname "$0")/.."

tool=$(grep '^llama-cpp-python==' requirements-model.txt)
wheels=/kaggle/working/wheels

find_built() {
  find /kaggle/input "$wheels" -name "llama_cpp_python-${tool#*==}-*.whl" -print -quit 2>/dev/null || true
}

built=$(find_built)
if [ -z "$built" ]; then
  export PATH="$PATH:/usr/local/cuda/bin"
  if ! command -v nvcc >/dev/null; then
    echo "NVIDIA's compiler is missing. In the notebook settings, choose the GPU T4 x2 accelerator."
    exit 1
  fi
  echo "Building $tool for the graphics cards. This happens once and takes a while."
  # 75 means T4 cards only, which is much quicker to build. NATIVE=OFF lets the
  # built file work on another Kaggle computer with a different processor.
  export CMAKE_ARGS="-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES=75 -DGGML_NATIVE=OFF"
  export CMAKE_BUILD_PARALLEL_LEVEL=4
  pip wheel --quiet --no-deps --no-cache-dir --wheel-dir "$wheels" "$tool"
  built=$(find_built)
fi

echo "Installing $built"
pip install --quiet "$built" -r requirements.txt -r requirements-model.txt
python - <<'PYTHON'
import llama_cpp
if not llama_cpp.llama_supports_gpu_offload():
    raise SystemExit("The tool is installed, but it can't use the graphics cards.")
print("Ready to use the graphics cards.")
PYTHON
