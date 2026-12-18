#!/usr/bin/env bash
# 安装/更新全部用户级服务（Mosquitto、Frigate、watcher）并（重新）启动。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QUADLET_DIR="$HOME/.config/containers/systemd"
UNIT_DIR="$HOME/.config/systemd/user"

[[ -f "$ROOT/.env" ]] || { echo "缺少 $ROOT/.env，请参照 .env.example 创建" >&2; exit 1; }
[[ -n "$(ls "$ROOT"/frigate/config/model_cache/*.onnx 2>/dev/null)" ]] \
  || { echo "缺少检测模型，请先运行 models/build-yolov9.sh" >&2; exit 1; }

mkdir -p "$QUADLET_DIR" "$UNIT_DIR" "$ROOT/data/media"
for f in webcam.network mosquitto.container frigate.container; do
  install -m 644 "$ROOT/deploy/$f" "$QUADLET_DIR/$f"
done
install -m 644 "$ROOT/deploy/watcher.service" "$UNIT_DIR/watcher.service"

(cd "$ROOT/watcher" && uv sync --frozen)

systemctl --user daemon-reload
# 不设开机自启；watcher → frigate → mosquitto 通过 Wants= 依次拉起
systemctl --user restart mosquitto.service frigate.service watcher.service
echo "已启动。日志：journalctl --user -u frigate -u watcher -f"
