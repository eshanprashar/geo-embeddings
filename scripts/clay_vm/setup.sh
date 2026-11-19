#!/usr/bin/env bash
# setup.sh: build the Clay v1.5 inference environment on the GPU VM (#25).
# Run on the VM (scripts/clay-vm setup does it). Idempotent: re-running skips
# what is already there. Everything is pinned, so a deleted VM can be rebuilt.
#
#   ~/clay-env          Python 3.12 venv (uv) with requirements.txt
#   ~/clay-model        Clay-foundation/model at CLAY_COMMIT (code + configs/metadata.yaml)
#   ~/clay-v1.5.ckpt    checkpoint, sha256-checked
set -euo pipefail

CLAY_COMMIT="f14e698f3c237cabf8d28dec669a362d66625381"   # Clay-foundation/model main, 2026-03-27
HF_REPO="made-with-clay/Clay"
HF_REVISION="70200ebcccdf67bf2a0cb9984c77ddee26c10ed2"     # 2026-04-05
HF_FILE="v1.5/clay-v1.5.ckpt"
CKPT_SHA256="21432069250b9b3f9a65ffd0071c5ad56b793247285ab0604edf7f531d4798d0"

here="$(cd "$(dirname "$0")" && pwd)"

echo "== GPU"
for i in $(seq 1 30); do nvidia-smi >/dev/null 2>&1 && break; echo "waiting for the NVIDIA driver…"; sleep 10; done
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv

echo "== uv + Python 3.12 venv"
if ! command -v uv >/dev/null && [[ ! -x ~/.local/bin/uv ]]; then
  curl -LsSf https://astral.sh/uv/0.9.9/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"
[[ -d ~/clay-env ]] || uv venv --python 3.12 ~/clay-env
uv pip install --python ~/clay-env/bin/python -r "$here/requirements.txt"

echo "== Clay code at $CLAY_COMMIT"
if [[ ! -d ~/clay-model ]]; then
  git clone --quiet https://github.com/Clay-foundation/model.git ~/clay-model
fi
git -C ~/clay-model fetch --quiet origin "$CLAY_COMMIT"
git -C ~/clay-model checkout --quiet "$CLAY_COMMIT"
uv pip install --python ~/clay-env/bin/python --no-deps ~/clay-model

echo "== Checkpoint"
if [[ ! -f ~/clay-v1.5.ckpt ]]; then
  ~/clay-env/bin/python - <<EOF
from huggingface_hub import hf_hub_download
import shutil, os
p = hf_hub_download("$HF_REPO", "$HF_FILE", revision="$HF_REVISION")
shutil.copy(p, os.path.expanduser("~/clay-v1.5.ckpt"))
EOF
  rm -rf ~/.cache/huggingface
fi
echo "$CKPT_SHA256  $HOME/clay-v1.5.ckpt" | sha256sum -c -

echo "== Freeze"
uv pip freeze --python ~/clay-env/bin/python > ~/clay-env-freeze.txt
~/clay-env/bin/python -c "import torch; print('torch', torch.__version__, 'cuda', torch.version.cuda, 'gpu', torch.cuda.get_device_name(0))"
echo "Setup done."
