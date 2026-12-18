# WebCam

基于 [Frigate](https://frigate.video) 的家庭摄像头（Tapo C200）智能分析，模型全部在本机 RTX 4070 上运行。

目标：① 陌生人进入 → 警报 + 拍照 + 录像；② 有人碰自行车 → 警报；③ 自行车被碰倒 → 警报。

当前阶段：Frigate 基础系统 + 功能测试。已开启移动检测、YOLOv9 物体检测与跟踪（含 bicycle）、
人脸识别（ArcFace large）、中文语义搜索（jina-clip-v2）、录像、网页回看、云台控制，
以及 Telegram 警报：检测到任何人都推送，并标明身份（人脸库中的名字 / 未识别人员；🏠 仅已知人员，🚨 含未识别人员）。
未识别状态持续超过 `STRANGER_GRACE_SECONDS`（默认 4 秒）的人判为未识别人员；更短的未识别轨迹（路过）也算，
除非与已识别人员的轨迹时间重叠（视为其跟踪碎片）。身份确定后推送快照，之后新出现的未识别人员追加快照，
警报结束后补发片段、最终身份和移动路径图（轨迹为检测框底边中点，即脚下位置；需拍到全身才有意义）。
注意 Frigate 对每个被跟踪的人最多尝试 12 次人脸识别，全部失败后该次跟踪一直是"未识别"。
人脸库应以摄像头自己拍到的人脸为主（Face Library → Train 中标注），手机/电脑摄像头照片角度差异大、效果有限。
后续：自行车区域与状态分类模型，watcher 中的人车接触判定。

## 架构

```
Tapo C200 ─RTSP→ Frigate（容器，GPU 检测/录像/人脸/语义搜索）─MQTT→ Mosquitto（容器）
                     │ API :5000（仅本机）                              │
                     └──────────────→ watcher（本机 uv，规则判断）←───────┘
                                          └─→ Telegram
```

Frigate 与 Mosquitto 在容器网络 `webcam` 中互访；watcher 通过 127.0.0.1:5000 / 127.0.0.1:1883 访问二者。
对外只开放 8971（带登录的网页）和 8555（WebRTC 媒体）；5000（无鉴权 API）、8554（无鉴权 RTSP 转发）、
1883（MQTT）都只绑本机。

## 目录

| 路径 | 说明 |
|---|---|
| `frigate/config/config.yml` | Frigate 配置（只有这个文件进 git，同目录下的数据库和模型缓存被忽略） |
| `models/` | YOLOv9 ONNX 导出脚本 |
| `deploy/` | Quadlet 单元（Frigate、Mosquitto、网络）、watcher 的 systemd 单元、安装脚本 |
| `watcher/` | 规则与推送服务（Python，uv 管理） |
| `data/media/` | 录像与快照（不进 git） |
| `.env` | 摄像头凭据（不进 git，格式见 `.env.example`） |

## 前置条件

- NVIDIA 驱动 + `nvidia-container-toolkit`，并已生成 CDI：`sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml`
  （驱动大版本升级后需重新生成）
- Tapo App 中已创建"摄像头账户"（RTSP/ONVIF 用）

## 部署

```sh
cp .env.example .env && $EDITOR .env      # 填写摄像头凭据和 Telegram 机器人
models/build-yolov9.sh c 320              # 导出检测模型（只需一次）
deploy/install.sh                         # 安装并启动全部服务
journalctl --user -u frigate -f           # 看日志；首次启动会打印 admin 初始密码
```

测试 Telegram 通道：`cd watcher && set -a && . ../.env && set +a && uv run python -m watcher test-telegram`

网页：`https://<本机IP>:8971`（局域网 192.168.0.146，Tailscale 100.86.179.52）。
服务不开机自启，需要时手动启动：`systemctl --user start watcher`（会依次拉起 frigate 和 mosquitto）；
停止：`systemctl --user stop watcher frigate mosquitto`。已开启 user lingering，启动后注销登录也会继续运行。

## 常用操作

```sh
systemctl --user restart frigate   # 改完 config.yml 后重启
systemctl --user restart watcher   # 改完 watcher 代码后重启
systemctl --user status frigate mosquitto watcher
nvidia-smi                         # 应能看到 ffmpeg / frigate 进程占用 GPU
```
