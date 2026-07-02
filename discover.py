"""
Discover Google Home / Chromecast Audio devices on the local network.
Uses PyChromecast + Zeroconf mDNS scanning.
"""

import time
import pychromecast


def discover_devices(timeout: int = 5) -> list[dict]:
    """
    Scan the local network and return a list of discovered Cast devices.

    Returns:
        List of dicts: [{"name": ..., "host": ..., "port": ..., "model": ...}, ...]
    """
    print(f"Scanning for Cast devices ({timeout}s)...")
    casts, browser = pychromecast.get_chromecasts(timeout=timeout)
    pychromecast.discovery.stop_discovery(browser)

    devices = []
    for cast in casts:
        devices.append({
            "name": cast.cast_info.friendly_name,
            "host": cast.cast_info.host,
            "port": cast.cast_info.port,
            "model": cast.cast_info.model_name,
            "uuid": str(cast.cast_info.uuid),
        })
    return devices


def pick_device(devices: list[dict]) -> dict | None:
    """Interactively prompt the user to choose a device from the list."""
    if not devices:
        print("No Cast devices found.")
        return None

    print("\nFound devices:")
    for i, d in enumerate(devices):
        print(f"  [{i}] {d['name']}  ({d['model']})  {d['host']}")

    while True:
        raw = input("\nSelect device number (or q to quit): ").strip()
        if raw.lower() == "q":
            return None
        if raw.isdigit() and 0 <= int(raw) < len(devices):
            return devices[int(raw)]
        print("Invalid selection.")


if __name__ == "__main__":
    devices = discover_devices()
    if not devices:
        print("No devices found. Make sure you are on the same network.")
    else:
        pick_device(devices)
