import json

import httpx


class TelegramError(RuntimeError):
    pass


def _reply(reply_to: int | None) -> dict:
    if reply_to is None:
        return {}
    return {"reply_parameters": json.dumps({"message_id": reply_to, "allow_sending_without_reply": True})}


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self._http = httpx.Client(base_url=f"https://api.telegram.org/bot{token}", timeout=120)
        self._chat_id = chat_id

    def send_message(self, text: str) -> int:
        return self._call("sendMessage", data={"text": text})

    def send_photo(self, photo: bytes, caption: str, reply_to: int | None = None) -> int:
        data = {"caption": caption, **_reply(reply_to)}
        return self._call("sendPhoto", data=data, files={"photo": ("snapshot.jpg", photo, "image/jpeg")})

    def send_video(self, video: bytes, caption: str, reply_to: int | None = None) -> int:
        data = {"caption": caption, "supports_streaming": "true", **_reply(reply_to)}
        return self._call("sendVideo", data=data, files={"video": ("clip.mp4", video, "video/mp4")})

    def _call(self, method: str, data: dict, files: dict | None = None) -> int:
        r = self._http.post(f"/{method}", data={"chat_id": self._chat_id, **data}, files=files)
        body = r.json()
        if not body.get("ok"):
            raise TelegramError(f"{method} 失败: {body.get('description', r.text)}")
        return body["result"]["message_id"]
