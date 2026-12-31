#!/usr/bin/env bash
# Installs the tool that runs our models, ready-built for NVIDIA graphics cards.
#
# Its makers publish these files, so nothing has to be built on Kaggle. pip checks
# each file's fingerprint (sha256), so a changed file would be refused.
set -euo pipefail
cd "$(dirname "$0")/.."

version=$(sed -n 's/^llama-cpp-python==//p' requirements-model.txt)
name="llama_cpp_python-$version-py3-none-manylinux_2_35_x86_64.whl"
files="https://github.com/abetlen/llama-cpp-python/releases/download"

# The file must match the NVIDIA libraries on this computer: version 12 or 13.
cuda=""
IFS=: read -ra folders <<< "${LD_LIBRARY_PATH:-}:/usr/local/cuda/lib64"
for folder in "${folders[@]}"; do
  for number in 12 13; do
    if [ -z "$cuda" ] && [ -n "$folder" ] && [ -e "$folder/libcublas.so.$number" ]; then
      cuda=$number
      echo "Found NVIDIA libraries, version $cuda, in $folder"
    fi
  done
done

case "$cuda" in
  12) file="$files/v$version-cu125/$name#sha256=b4272416aef1c51e6e2d4767888b53f9bb195a45aa5ab22b40a41ce470bb825e" ;;
  13) file="$files/v$version-cu130/$name#sha256=04dd342691e03dec2d4f9f666e750f7e3168e2946998204756b7624fac3504a6" ;;
  *)
    echo "NVIDIA's libraries (version 12 or 13) are missing."
    echo "In the notebook settings, choose the GPU T4 x2 accelerator."
    echo "If you already did, send this list to whoever is helping you:"
    ls -d /usr/local/cuda* /usr/local/cuda/lib64/libcublas.so* 2>&1 || true
    exit 1
    ;;
esac

echo "Installing the tool. The download is up to 2 GB."
pip install --no-cache-dir --progress-bar off "$file" -r requirements.txt -r requirements-model.txt

python - <<'PYTHON'
import llama_cpp
if not llama_cpp.llama_supports_gpu_offload():
    raise SystemExit("The tool is installed, but it can't use the graphics cards.")
print("Ready to use the graphics cards.")
PYTHON
