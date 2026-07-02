# ubuntu2ghome

Cast Ubuntu desktop audio to **Google Home / Chromecast Audio** devices on your LAN,
with native Ubuntu media-key & sound-indicator control via MPRIS2.

```
Ubuntu audio output
   ↓  PipeWire/PulseAudio monitor source
   ↓  FFmpeg  → live MP3 stream (low-latency flags, no muxer buffering)
   ↓  Flask HTTP server  (auto-frees port if busy)
   ↓  PyChromecast  →  Google Home  (streamType=LIVE)

         D-Bus  ↔  MPRIS2  ↔  GNOME sound indicator / media keys
```

---

## Install

```bash
bash setup.sh
source .venv/bin/activate
```

Manual deps if you prefer:

```bash
sudo apt install ffmpeg pulseaudio-utils python3-dbus python3-gi gir1.2-glib-2.0
pip install -r requirements.txt
```

> The venv needs a `.pth` file so it can see the system D-Bus bindings:
> ```bash
> echo /usr/lib/python3/dist-packages > .venv/lib/python3.12/site-packages/system-dbus.pth
> ```
> `setup.sh` handles this for you.

---

## Usage

```bash
# Discover Cast devices on the network
python main.py --list-devices

# List PulseAudio sources (find your monitor source)
python main.py --list-sources

# Interactive: choose device + auto-detect monitor source
python main.py

# Auto-select first found device (no prompt)
python main.py --auto

# Non-interactive: name the device and let it auto-pick the monitor source
python main.py --device "Living Room"

# Cast a remote audio URL (no local streaming needed)
python main.py --url https://www.soundhelix.com/examples/mp3/SoundHelix-Song-1.mp3

# Tune bitrate and port
python main.py --bitrate 192k --port 8091

# Set initial volume (0.0–1.0)
python main.py --volume 0.7
```

Once streaming, you can also:
- Use the **play/pause button** in the GNOME sound indicator
- Press keyboard **media keys** (`XF86AudioPlay`, `XF86AudioPause`, `XF86AudioStop`)
- Press **Ctrl+C** in the terminal to disconnect

---

## How it works

| File | Role |
|------|------|
| [discover.py](discover.py) | mDNS scan via PyChromecast, interactive device picker |
| [streamer.py](streamer.py) | Spawns FFmpeg on the monitor source, serves live MP3 via Flask (auto-frees port, low-latency flags) |
| [caster.py](caster.py) | Connects to the Cast device by IP (no re-discovery), controls playback with `streamType=LIVE` |
| [mpris.py](mpris.py) | Registers `org.mpris.MediaPlayer2.ubuntu2home` on the session D-Bus — media keys + sound indicator |
| [main.py](main.py) | CLI glue: args → discover → stream → cast → MPRIS → keep-alive |

---

## Troubleshooting

**No monitor source found**

```bash
# Load a loopback module (temporary)
pactl load-module module-loopback

# Or pass a source manually
python main.py --source alsa_output.pci-0000_00_1f.3.analog-stereo.monitor
```

**No Cast devices found**

- Make sure Ubuntu and the Google Home device are on the **same LAN/VLAN**.
- mDNS (port 5353) must not be blocked by a firewall.
- Try `avahi-browse -a` to verify mDNS is reachable.

**FFmpeg not found**

```bash
sudo apt install ffmpeg
```

**Port 8090 already in use**

`streamer.py` automatically runs `fuser -k 8090/tcp` before binding, so a stale
process from a previous run is killed. If that fails:

```bash
sudo fuser -k 8090/tcp
# or pick a different port
python main.py --port 8091
```

**Media keys don't work**

Make sure the D-Bus/GLib packages are installed and the venv `.pth` link exists
(see Install section). Verify registration:

```bash
qdbus org.mpris.MediaPlayer2.ubuntu2home /org/mpris/MediaPlayer2 \
    org.freedesktop.DBus.Properties.Get \
    org.mpris.MediaPlayer2.Player PlaybackStatus
```

---

## Known Issues

### High latency (~10–30 s) on Google Home / Nest speakers

The current implementation streams progressive MP3 to the **Default Media
Receiver** built into every Cast device. Even with `streamType=LIVE` and every
FFmpeg low-latency flag applied (`-fflags nobuffer -flags low_delay
-probesize 32 -analyzeduration 0 -flush_packets 1`, `bufsize=0`, 1 KB HTTP
chunks), Google Home pre-buffers **~10–30 seconds** of audio before playback
begins and maintains that buffer thereafter.

**Why we can't fix it from the sender side:**

Per the [Cast Audio Devices documentation](https://developers.google.com/cast/docs/audio):

> "When using `HTMLMediaElement`, the application's stream buffer size is
> defined by Chrome based on the stream rate."

The Default Media Receiver uses `HTMLMediaElement` with **no buffer override**,
and Chrome auto-sizes the buffer to whatever it thinks is safe for the given
bitrate. `streamType=LIVE` only tells the player to seek to the live edge — it
does **not** shrink the buffer. HLS with 1 s segments doesn't help either
because Google Home audio devices load the whole playlist into that same
over-sized `HTMLMediaElement` buffer.

### Fix: build a Custom Web Receiver

The [documentation explicitly recommends](https://developers.google.com/cast/docs/audio#memory):

> "When using MSE (Media Source Extensions), applications must **limit the
> stream buffer to 2 MB**."

At 128 kbps MP3, 2 MB ≈ **2 seconds** of buffered audio — the target latency.
To achieve this we need a **Custom Web Receiver**: a small HTML/JS page that
uses MSE directly with an explicit 2 MB SourceBuffer cap, hosted at a public
HTTPS URL, and registered against a Google Cast Developer Console App ID.

**Rough roadmap** (not yet implemented):

1. **`receiver/index.html`** — ~30 lines of JS:
   - Load `//www.gstatic.com/cast/sdk/libs/caf_receiver/v3/cast_receiver_framework.js`
   - Create a `MediaSource` + `SourceBuffer('audio/mpeg')`
   - Fetch the MP3 stream, appendBuffer chunks, and evict old data past 2 MB
   - Start the `CastReceiverContext`
2. **Host it over HTTPS.** Cast devices require TLS for receiver URLs.
   Options: GitHub Pages, Cloudflare Pages, Netlify (all free).
3. **Register at [cast.google.com/publish](https://cast.google.com/publish):**
   - Add New Application → **Custom Receiver**
   - Receiver URL: `https://<your-host>/receiver/`
   - Register your Google Home device (Devices tab) for unpublished testing
   - Copy the **Application ID**
4. **Update [caster.py](caster.py)** to pass that App ID when connecting so the
   speaker loads *our* receiver instead of the default one:
   ```python
   cast.start_app("YOUR_APP_ID")
   ```
5. **Update [main.py](main.py)** to point the receiver at our local MP3 URL via
   the CAF `LOAD` message (already handled by PyChromecast's
   `media_controller.play_media`).

After this change, expected latency is **~2–3 s** (network RTT + MSE decode
prime), matching what Spotify Connect / Google Cast native apps achieve.

### Other limitations

- **Fixed monitor source auto-pick.** If you have multiple audio outputs (dock,
  HDMI, internal), the app picks the first `.monitor` returned by `pactl`.
  Use `--source` to override.
- **Single-device only.** Casting to a Google Cast **group** works (they appear
  in discovery as `Google Cast Group`), but multi-room sync depends entirely on
  the group's leader speaker — no per-device drift correction is done here.
- **Flask dev server.** Fine for one client (the Cast device), not intended for
  concurrent streaming clients. Swap for `waitress` or `gunicorn` if needed.

---

## License

Released under the [MIT License](LICENSE).

---

Created with ♥ by [Brage Dorin](https://github.com/nirodg)

# ubuntu2ghome
