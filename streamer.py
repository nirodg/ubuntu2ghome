"""
Capture desktop audio via PulseAudio/PipeWire monitor source and
stream it as a live MP3 stream over HTTP using FFmpeg.

The Cast device is told stream_type=LIVE so it buffers minimally
(jumps to live edge instead of pre-buffering ~10s).

Stream URL:  http://<local_ip>:<port>/stream.mp3
"""

import subprocess
import threading
import socket
import sys
import time
from flask import Flask, Response

app = Flask(__name__)
_ffmpeg_proc: subprocess.Popen | None = None
_audio_source: str = ""
_bitrate: str = "128k"


def _get_local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    finally:
        s.close()


def list_pulse_sources() -> list[str]:
    """
    Return all PulseAudio/PipeWire source names.
    Monitor sources (*.monitor) are the ones that capture playback audio.
    """
    try:
        out = subprocess.check_output(
            ["pactl", "list", "short", "sources"], text=True
        )
    except FileNotFoundError:
        print("ERROR: pactl not found. Install pulseaudio-utils or pipewire-pulse.")
        sys.exit(1)
    sources = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            sources.append(parts[1])
    return sources


def pick_monitor_source(sources: list[str]) -> str | None:
    monitors = [s for s in sources if s.endswith(".monitor")]
    return monitors[0] if monitors else None


def _stream_generator(source: str, bitrate: str):
    global _ffmpeg_proc
    cmd = [
        "ffmpeg",
        "-hide_banner", "-loglevel", "warning",
        "-fflags", "nobuffer",
        "-flags", "low_delay",
        "-probesize", "32",
        "-analyzeduration", "0",
        "-f", "pulse",
        "-thread_queue_size", "512",
        "-i", source,
        "-vn",
        "-c:a", "libmp3lame",
        "-b:a", bitrate,
        "-flush_packets", "1",
        "-f", "mp3",
        "pipe:1",
    ]
    _ffmpeg_proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
    )
    try:
        while True:
            chunk = _ffmpeg_proc.stdout.read(1024)
            if not chunk:
                break
            yield chunk
    except (BrokenPipeError, GeneratorExit):
        pass
    finally:
        _ffmpeg_proc.terminate()
        _ffmpeg_proc.wait()


@app.route("/stream.mp3")
def audio_stream():
    return Response(
        _stream_generator(_audio_source, _bitrate),
        mimetype="audio/mpeg",
        headers={
            "Cache-Control": "no-cache, no-store",
            "Connection": "keep-alive",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.route("/health")
def health():
    return "OK", 200


def start_server(
    source: str,
    port: int = 8090,
    bitrate: str = "128k",
) -> str:
    global _audio_source, _bitrate
    _audio_source = source
    _bitrate = bitrate

    subprocess.run(["fuser", "-k", f"{port}/tcp"],
                   stderr=subprocess.DEVNULL, check=False)
    time.sleep(0.4)

    thread = threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=port, threaded=True),
        daemon=True,
    )
    thread.start()

    local_ip = _get_local_ip()
    url = f"http://{local_ip}:{port}/stream.mp3"
    print(f"Stream server started \u2192 {url}")
    return url


def stop_server():
    global _ffmpeg_proc
    if _ffmpeg_proc and _ffmpeg_proc.poll() is None:
        _ffmpeg_proc.terminate()
        _ffmpeg_proc.wait()
        _ffmpeg_proc = None
        print("FFmpeg stream stopped.")


if __name__ == "__main__":
    sources = list_pulse_sources()
    print("Available sources:")
    for s in sources:
        marker = "  \u2190 monitor (use this)" if s.endswith(".monitor") else ""
        print(f"  {s}{marker}")

    monitor = pick_monitor_source(sources)
    if not monitor:
        print("\nNo monitor source found. Enable one with:")
        print("  pactl load-module module-loopback")
        sys.exit(1)

    url = start_server(monitor)
    print(f"\nStream URL: {url}")
    input("Press Enter to stop...\n")
    stop_server()
