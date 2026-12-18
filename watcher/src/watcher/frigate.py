import httpx


class Frigate:
    """Frigate 内部 API（5000 端口，无鉴权，仅本机可达）。"""

    def __init__(self, base_url: str):
        self._http = httpx.Client(base_url=base_url, timeout=60)

    def event(self, event_id: str) -> dict:
        r = self._http.get(f"/api/events/{event_id}")
        r.raise_for_status()
        return r.json()

    def snapshot(self, event_id: str, bbox: bool = True) -> bytes:
        r = self._http.get(f"/api/events/{event_id}/snapshot.jpg", params={"bbox": int(bbox)})
        r.raise_for_status()
        return r.content

    def clip(self, camera: str, start: float, end: float) -> bytes:
        r = self._http.get(f"/api/{camera}/start/{int(start)}/end/{int(end)}/clip.mp4")
        r.raise_for_status()
        return r.content
