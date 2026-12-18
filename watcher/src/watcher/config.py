import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    telegram_token: str
    telegram_chat_id: str
    frigate_url: str = "http://127.0.0.1:5000"
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    # 警报结束后等待录像片段写盘的时间（秒）
    clip_delay: float = 20.0
    # 发送到 Telegram 的片段最长秒数（Bot 上传上限 50MB）
    clip_max_seconds: int = 90
    # 给人脸识别留的时间：未识别状态超过此秒数即判为未识别人员；更短的未识别轨迹按路过/碎片规则判定
    stranger_grace: float = 4.0

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            telegram_token=os.environ["TELEGRAM_BOT_TOKEN"],
            telegram_chat_id=os.environ["TELEGRAM_CHAT_ID"],
            frigate_url=os.environ.get("FRIGATE_URL", cls.frigate_url),
            mqtt_host=os.environ.get("MQTT_HOST", cls.mqtt_host),
            mqtt_port=int(os.environ.get("MQTT_PORT", cls.mqtt_port)),
            stranger_grace=float(os.environ.get("STRANGER_GRACE_SECONDS", cls.stranger_grace)),
        )
