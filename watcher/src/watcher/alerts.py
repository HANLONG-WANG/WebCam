"""Frigate 警报（review severity=alert，仅 person）→ Telegram，并标明触发者身份。

所有人都会报警，区别在于消息中标明是人脸库中的已知人员还是未识别人员。
一次警报期间每秒查询其中的 person tracked object，逐个判定身份：
- 已被人脸识别为人脸库中的人（sub_label 非空）→ 已知；
- 出现不满 stranger_grace 秒且仍未识别 → 待定，给人脸识别留时间；
- 未识别且持续 stranger_grace 秒以上 → 未识别人员；
- 未满 stranger_grace 秒就消失的未识别轨迹 → 路过的未识别人员；但若与某个已知人员的轨迹时间重叠，
  多半是该人的跟踪碎片（同一人被拆成多段），忽略。
推送：所有人身份确定后发快照；之后又出现新的未识别人员则追加快照；警报结束后补发片段、最终身份和移动路径图。
"""

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

from .frigate import Frigate
from .paths import GRAY, GREEN, RED, draw_paths
from .telegram import Telegram

log = logging.getLogger(__name__)


@dataclass
class _Watch:
    review: dict
    ended: threading.Event = field(default_factory=threading.Event)


def _end(event: dict) -> float:
    return event["end_time"] or time.time()


def _duration(event: dict) -> float:
    return _end(event) - event["start_time"]


def _overlaps(a: dict, b: dict) -> bool:
    return a["start_time"] <= _end(b) and b["start_time"] <= _end(a)


def _clock(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%m-%d %H:%M:%S")


class AlertNotifier:
    def __init__(
        self,
        frigate: Frigate,
        telegram: Telegram,
        clip_delay: float,
        clip_max_seconds: int,
        stranger_grace: float,
    ):
        self._frigate = frigate
        self._telegram = telegram
        self._clip_delay = clip_delay
        self._clip_max_seconds = clip_max_seconds
        self._stranger_grace = stranger_grace
        self._lock = threading.Lock()
        self._watches: dict[str, _Watch] = {}

    def handle_review(self, msg: dict) -> None:
        review = msg["after"]
        if review["severity"] != "alert":
            return
        with self._lock:
            watch = self._watches.get(review["id"])
            is_new = watch is None
            if is_new:
                watch = self._watches[review["id"]] = _Watch(review)
            else:
                watch.review = review
            if msg["type"] == "end":
                watch.ended.set()
        if is_new:
            threading.Thread(target=self._run_guarded, args=(watch,), daemon=True).start()

    def _run_guarded(self, watch: _Watch) -> None:
        try:
            self._run(watch)
        except Exception:
            log.exception("处理警报失败 review=%s", watch.review["id"])
        finally:
            with self._lock:
                self._watches.pop(watch.review["id"], None)

    def _run(self, watch: _Watch) -> None:
        start_msg = None
        reported: set[str] = set()  # 已推送过快照的未识别人员 event id
        while True:
            ended = watch.ended.wait(1.0)
            review = watch.review
            people = self._people(review)
            strangers = [p for p in people if self._is_stranger(p, people, ended)]
            if start_msg is None:
                if people and not any(self._is_pending(p, ended) for p in people):
                    start_msg = self._send_start(review, people, strangers)
                    reported.update(p["id"] for p in strangers)
            elif new := [p for p in strangers if p["id"] not in reported]:
                self._send_new_stranger(review, new[0], start_msg)
                reported.update(p["id"] for p in new)
            if ended:
                break

        if start_msg is None:
            log.warning("警报中没有 person 事件，未推送 review=%s", review["id"])
            return
        self._send_end(review, people, strangers, start_msg)

    def _people(self, review: dict) -> list[dict]:
        events = (self._frigate.event(eid) for eid in review["data"]["detections"])
        return [e for e in events if e["label"] == "person"]

    def _is_pending(self, p: dict, final: bool) -> bool:
        # 警报结束时做最终判定，不再等待
        return not final and not p["sub_label"] and time.time() - p["start_time"] < self._stranger_grace

    def _is_stranger(self, p: dict, people: list[dict], final: bool) -> bool:
        if p["sub_label"] or self._is_pending(p, final):
            return False
        if _duration(p) >= self._stranger_grace:
            return True
        return not any(q["sub_label"] and _overlaps(p, q) for q in people)

    @staticmethod
    def _who(people: list[dict], strangers: list[dict]) -> str:
        parts = sorted({p["sub_label"] for p in people if p["sub_label"]})
        if strangers:
            parts.append("未识别人员" + (f" ×{len(strangers)}" if len(strangers) > 1 else ""))
        return "、".join(parts)

    def _send_start(self, review: dict, people: list[dict], strangers: list[dict]) -> int:
        subject = strangers[0] if strangers else next(p for p in people if p["sub_label"])
        icon = "🚨" if strangers else "🏠"
        caption = f"{icon} {review['camera']} 检测到：{self._who(people, strangers)}\n时间：{_clock(subject['start_time'])}"
        msg_id = self._telegram.send_photo(self._frigate.snapshot(subject["id"]), caption)
        log.info("警报已推送 review=%s 人员=%s", review["id"], self._who(people, strangers))
        return msg_id

    def _send_new_stranger(self, review: dict, stranger: dict, reply_to: int) -> None:
        caption = f"🚨 {review['camera']} 又出现未识别人员\n时间：{_clock(stranger['start_time'])}"
        self._telegram.send_photo(self._frigate.snapshot(stranger["id"]), caption, reply_to=reply_to)
        log.info("追加未识别人员 review=%s event=%s", review["id"], stranger["id"])

    def _send_end(self, review: dict, people: list[dict], strangers: list[dict], reply_to: int) -> None:
        time.sleep(self._clip_delay)  # 等录像片段写盘
        start, end = review["start_time"], review["end_time"]
        duration = end - start
        clip_end = min(end, start + self._clip_max_seconds)
        video = self._frigate.clip(review["camera"], start - 3, clip_end + 3)

        lines = [f"📹 警报结束，持续 {duration:.0f} 秒", f"人员：{self._who(people, strangers)}"]
        if duration > self._clip_max_seconds:
            lines.append(f"（片段只截取前 {self._clip_max_seconds} 秒，完整录像请在 Frigate 中查看）")
        self._telegram.send_video(video, "\n".join(lines), reply_to=reply_to)
        self._send_paths(people, strangers, reply_to)
        log.info("警报结束已推送 review=%s", review["id"])

    def _send_paths(self, people: list[dict], strangers: list[dict], reply_to: int) -> None:
        stranger_ids = {p["id"] for p in strangers}

        def color(p: dict) -> tuple[int, int, int]:
            if p["sub_label"]:
                return GREEN
            return RED if p["id"] in stranger_ids else GRAY  # 灰色：已知人员的跟踪碎片

        tracks = [(p["data"]["path_data"], color(p)) for p in people if len(p["data"].get("path_data") or []) >= 2]
        if not tracks:
            return  # 原地未动，没有路径可画
        base = strangers[0] if strangers else people[0]
        image = draw_paths(self._frigate.snapshot(base["id"], bbox=False), tracks)
        caption = "🧭 移动路径：绿=已识别 红=未识别 灰=已识别人员的跟踪碎片\n○ 起点  ▶ 终点"
        self._telegram.send_photo(image, caption, reply_to=reply_to)
