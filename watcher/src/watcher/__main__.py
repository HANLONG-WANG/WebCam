"""用法：
  python -m watcher               订阅 Frigate MQTT 并推送警报
  python -m watcher test-telegram 发送一条测试消息
"""

import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor

import paho.mqtt.client as mqtt

from .alerts import AlertNotifier
from .config import Config
from .frigate import Frigate
from .telegram import Telegram

log = logging.getLogger("watcher")


def run(cfg: Config) -> None:
    telegram = Telegram(cfg.telegram_token, cfg.telegram_chat_id)
    notifier = AlertNotifier(
        Frigate(cfg.frigate_url), telegram, cfg.clip_delay, cfg.clip_max_seconds, cfg.stranger_grace
    )
    # 回调里不做耗时操作：下载片段、上传 Telegram 都放到线程池
    pool = ThreadPoolExecutor(max_workers=4)

    def guarded(fn, payload):
        try:
            fn(payload)
        except Exception:
            log.exception("处理消息失败")

    def on_connect(client, userdata, flags, reason_code, properties):
        log.info("MQTT 已连接 (%s)", reason_code)
        client.subscribe("frigate/reviews")

    def on_message(client, userdata, message):
        payload = json.loads(message.payload)
        if message.topic == "frigate/reviews":
            pool.submit(guarded, notifier.handle_review, payload)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="webcam-watcher")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(cfg.mqtt_host, cfg.mqtt_port)
    client.loop_forever(retry_first_connection=True)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # httpx 的 INFO 日志会打印完整 URL，其中包含 Telegram bot token
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = Config.from_env()
    if sys.argv[1:] == ["test-telegram"]:
        Telegram(cfg.telegram_token, cfg.telegram_chat_id).send_message("✅ WebCam 警报通道测试成功")
        print("已发送")
        return
    run(cfg)


if __name__ == "__main__":
    main()
