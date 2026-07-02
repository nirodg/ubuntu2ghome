#!/usr/bin/env python3
"""
ubuntu2home — cast Ubuntu desktop audio to Google Home / Chromecast Audio

Usage:
    python main.py                        # interactive mode
    python main.py --url URL              # cast a remote audio URL directly
    python main.py --source SOURCE_NAME   # skip source selection prompt
    python main.py --device DEVICE_NAME   # skip device selection prompt
    python main.py --port 8090            # HTTP server port (default 8090)
    python main.py --volume 0.8           # set volume 0.0–1.0
"""

import argparse
import signal
import sys
import time

from discover import discover_devices, pick_device
from streamer import list_pulse_sources, pick_monitor_source, start_server, stop_server
from caster import Caster
try:
    from mpris import start_mpris
    _MPRIS_AVAILABLE = True
except ImportError:
    _MPRIS_AVAILABLE = False


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Cast Ubuntu desktop audio to Google Home / Chromecast"
    )
    p.add_argument("--url", help="Cast a specific stream URL instead of desktop audio")
    p.add_argument("--source", help="PulseAudio source name (skip interactive prompt)")
    p.add_argument("--device", help="Cast device name substring (skip interactive prompt)")
    p.add_argument("--port", type=int, default=8090, help="Local HTTP server port")
    p.add_argument("--volume", type=float, default=None, help="Volume 0.0–1.0")
    p.add_argument("--auto", action="store_true", help="Auto-select first found device (no prompt)")
    p.add_argument("--bitrate", default="128k", help="AAC bitrate (default 128k)")
    p.add_argument(
        "--list-sources", action="store_true", help="List PulseAudio sources and exit"
    )
    p.add_argument(
        "--list-devices", action="store_true", help="List Cast devices and exit"
    )
    return p.parse_args()


def main():
    args = parse_args()

    # ── list-only modes ────────────────────────────────────────────────────────
    if args.list_sources:
        sources = list_pulse_sources()
        print("PulseAudio / PipeWire sources:")
        for s in sources:
            tag = "  ← monitor" if s.endswith(".monitor") else ""
            print(f"  {s}{tag}")
        return

    if args.list_devices:
        devices = discover_devices()
        if not devices:
            print("No Cast devices found.")
        for d in devices:
            print(f"  {d['name']}  ({d['model']})  {d['host']}")
        return

    # ── discover Cast device ───────────────────────────────────────────────────
    devices = discover_devices()
    if not devices:
        print("No Cast devices found on the network. Exiting.")
        sys.exit(1)

    if args.device:
        match = next(
            (d for d in devices if args.device.lower() in d["name"].lower()), None
        )
        if not match:
            print(f"Device matching '{args.device}' not found. Available:")
            for d in devices:
                print(f"  {d['name']}")
            sys.exit(1)
        device_info = match
    elif args.auto:
        device_info = devices[0]
        print(f"Auto-selected device [0]: {device_info['name']}")
    else:
        device_info = pick_device(devices)
        if device_info is None:
            sys.exit(0)

    # ── resolve stream URL ─────────────────────────────────────────────────────
    if args.url:
        stream_url = args.url
        print(f"Using provided URL: {stream_url}")
    else:
        # Capture desktop audio
        sources = list_pulse_sources()

        if args.source:
            if args.source not in sources:
                print(f"Source '{args.source}' not found. Available:")
                for s in sources:
                    print(f"  {s}")
                sys.exit(1)
            source = args.source
        else:
            monitor = pick_monitor_source(sources)
            if monitor is None:
                print(
                    "No monitor source found.\n"
                    "Enable one with:  pactl load-module module-loopback\n"
                    "Or pass --source SOURCE_NAME manually."
                )
                sys.exit(1)
            print(f"Auto-selected source: {monitor}")
            source = monitor

        # start_server blocks until the first HLS segment is ready
        stream_url = start_server(source, port=args.port, bitrate=args.bitrate)

    # ── connect and cast ──────────────────────────────────────────────────────────────────────────────
    caster = Caster(device_info)
    caster.connect()

    if args.volume is not None:
        caster.set_volume(args.volume)

    content_type = "audio/mpeg"
    caster.play(stream_url, content_type=content_type)

    # ── MPRIS2 — register as media player for sound indicator & media keys ─────
    mpris = None
    if _MPRIS_AVAILABLE:
        try:
            def _on_play():
                caster.resume()

            def _on_pause():
                caster.pause()

            def _on_stop():
                caster.stop()
                stop_server()
                sys.exit(0)

            mpris = start_mpris(on_play=_on_play, on_pause=_on_pause, on_stop=_on_stop)
            mpris.set_playing(
                device=device_info["name"],
                source=source if not args.url else stream_url,
            )
        except Exception as e:
            print(f"MPRIS2 unavailable ({e}) — media keys won't work")

    # ── keep alive until Ctrl+C ────────────────────────────────────────────────
    def _shutdown(sig, frame):
        print("\nShutting down...")
        if mpris:
            mpris.set_stopped()
        caster.stop()
        stop_server()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    print("\nStreaming. Press Ctrl+C to stop.\n")
    while True:
        time.sleep(5)
        if not caster.is_playing:
            print("Playback ended remotely.")
            break

    stop_server()


if __name__ == "__main__":
    main()
