"""
Connect to a Cast device and control playback.
"""

import time
import uuid as _uuid_mod
import pychromecast
from pychromecast.models import CastInfo, HostServiceInfo


class Caster:
    def __init__(self, device_info: dict):
        """
        device_info: dict returned by discover.discover_devices()
        """
        self._info = device_info
        self._cast: pychromecast.Chromecast | None = None

    def connect(self, timeout: int = 10):
        """Open a connection to the Cast device by IP — no re-discovery needed."""
        host = self._info["host"]
        port = self._info.get("port", 8009)
        raw_uuid = self._info.get("uuid") or ""
        try:
            device_uuid = _uuid_mod.UUID(raw_uuid)
        except (ValueError, AttributeError):
            device_uuid = _uuid_mod.uuid4()

        service = HostServiceInfo(host, port)
        cast_info = CastInfo(
            services={service},
            uuid=device_uuid,
            model_name=self._info.get("model", ""),
            friendly_name=self._info["name"],
            host=host,
            port=port,
            cast_type=None,
            manufacturer=None,
        )
        cast = pychromecast.Chromecast(cast_info)
        cast.wait(timeout=timeout)
        self._cast = cast
        print(f"Connected to: {cast.name}")

    def play(self, url: str, content_type: str = "audio/mpeg"):
        """Tell the device to play a stream URL."""
        if self._cast is None:
            raise RuntimeError("Not connected. Call connect() first.")

        mc = self._cast.media_controller
        # stream_type=LIVE tells Cast to minimise buffering and jump to live edge
        mc.play_media(url, content_type, stream_type="LIVE")

        # Poll for PLAYING or BUFFERING (up to 15s)
        for _ in range(30):
            time.sleep(0.5)
            state = mc.status.player_state
            if state in ("PLAYING", "BUFFERING"):
                break
        print(f"Playing → {url}")
        print(f"Status  → {mc.status.player_state}")

    def pause(self):
        """Pause playback on the Cast device."""
        if self._cast is None:
            return
        try:
            self._cast.media_controller.pause()
        except Exception:
            pass
        print("Playback paused.")

    def resume(self):
        """Resume paused playback on the Cast device."""
        if self._cast is None:
            return
        try:
            self._cast.media_controller.play()
        except Exception:
            pass
        print("Playback resumed.")

    def stop(self):
        """Stop playback and disconnect."""
        if self._cast is None:
            return
        try:
            self._cast.media_controller.stop()
            self._cast.quit_app()
        except Exception:
            pass
        self._cast = None
        print("Playback stopped.")

    @property
    def is_playing(self) -> bool:
        if self._cast is None:
            return False
        state = self._cast.media_controller.status.player_state
        return state in ("PLAYING", "BUFFERING")

    def set_volume(self, level: float):
        """Set volume 0.0–1.0."""
        if self._cast is None:
            raise RuntimeError("Not connected.")
        level = max(0.0, min(1.0, level))
        self._cast.set_volume(level)
        print(f"Volume set to {int(level * 100)}%")
