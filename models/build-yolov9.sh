#!/usr/bin/env bash
# 导出 YOLOv9 ONNX 模型到 frigate/config/model_cache/。
# 用法：models/build-yolov9.sh [MODEL_SIZE=c] [IMG_SIZE=320]
# 换尺寸后需同步修改 frigate/config/config.yml 中 model.path / width / height。
set -euo pipefail

MODEL_SIZE="${1:-c}"
IMG_SIZE="${2:-320}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/frigate/config/model_cache"

mkdir -p "$OUT"
podman build "$ROOT/models" \
  -f "$ROOT/models/yolov9.Dockerfile" \
  --build-arg MODEL_SIZE="$MODEL_SIZE" \
  --build-arg IMG_SIZE="$IMG_SIZE" \
  --output "type=local,dest=$OUT"

echo "已生成：$OUT/yolov9-${MODEL_SIZE}-${IMG_SIZE}.onnx"
