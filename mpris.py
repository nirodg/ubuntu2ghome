"""
MPRIS2 D-Bus media player interface.

Registers ubuntu2home as a media player so that:
  - Ubuntu's sound indicator shows it with play/pause controls
  - Keyboard media keys (XF86AudioPlay, XF86AudioStop, etc.) control it
  - GNOME Shell media overlay responds to it

Requires system packages:
  sudo apt install python3-dbus python3-gi
"""

import threading
import dbus
import dbus.service
import dbus.mainloop.glib
from gi.repository import GLib

BUS_NAME       = "org.mpris.MediaPlayer2.ubuntu2home"
OBJECT_PATH    = "/org/mpris/MediaPlayer2"
MPRIS_IFACE    = "org.mpris.MediaPlayer2"
PLAYER_IFACE   = "org.mpris.MediaPlayer2.Player"
PROPS_IFACE    = "org.freedesktop.DBus.Properties"


class MprisPlayer(dbus.service.Object):
    def __init__(self, bus, on_play=None, on_pause=None, on_stop=None):
        super().__init__(bus, OBJECT_PATH)
        self._on_play  = on_play
        self._on_pause = on_pause
        self._on_stop  = on_stop
        self._status   = "Stopped"
        self._device   = ""
        self._source   = ""

    # ── org.mpris.MediaPlayer2 ─────────────────────────────────────────────────

    @dbus.service.method(MPRIS_IFACE)
    def Raise(self): pass

    @dbus.service.method(MPRIS_IFACE)
    def Quit(self): pass

    # ── org.mpris.MediaPlayer2.Player ─────────────────────────────────────────

    @dbus.service.method(PLAYER_IFACE)
    def Play(self):
        if self._on_play:
            self._on_play()
        self._set_status("Playing")

    @dbus.service.method(PLAYER_IFACE)
    def Pause(self):
        if self._on_pause:
            self._on_pause()
        self._set_status("Paused")

    @dbus.service.method(PLAYER_IFACE)
    def PlayPause(self):
        if self._status == "Playing":
            self.Pause()
        else:
            self.Play()

    @dbus.service.method(PLAYER_IFACE)
    def Stop(self):
        if self._on_stop:
            self._on_stop()
        self._set_status("Stopped")

    @dbus.service.method(PLAYER_IFACE)
    def Next(self): pass

    @dbus.service.method(PLAYER_IFACE)
    def Previous(self): pass

    @dbus.service.method(PLAYER_IFACE, in_signature="x")
    def Seek(self, Offset): pass

    @dbus.service.method(PLAYER_IFACE, in_signature="ox")
    def SetPosition(self, TrackId, Position): pass

    @dbus.service.method(PLAYER_IFACE, in_signature="s")
    def OpenUri(self, Uri): pass

    @dbus.service.signal(PLAYER_IFACE, signature="x")
    def Seeked(self, position): pass

    # ── org.freedesktop.DBus.Properties ───────────────────────────────────────

    @dbus.service.method(PROPS_IFACE, in_signature="ss", out_signature="v")
    def Get(self, interface, prop):
        return self.GetAll(interface).get(prop, dbus.String(""))

    @dbus.service.method(PROPS_IFACE, in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        if interface == MPRIS_IFACE:
            return {
                "CanQuit":            dbus.Boolean(False),
                "CanRaise":           dbus.Boolean(False),
                "HasTrackList":       dbus.Boolean(False),
                "Identity":           dbus.String("ubuntu2home"),
                "DesktopEntry":       dbus.String("ubuntu2home"),
                "SupportedUriSchemes": dbus.Array(["http"], signature="s"),
                "SupportedMimeTypes":  dbus.Array(["audio/mpeg"], signature="s"),
            }
        if interface == PLAYER_IFACE:
            metadata = {
                "mpris:trackid": dbus.ObjectPath("/org/ubuntu2home/track/1"),
                "xesam:title":   dbus.String(
                    f"Desktop Audio → {self._device}" if self._device else "Desktop Audio"
                ),
                "xesam:artist":  dbus.Array(
                    [dbus.String(self._source or "ubuntu2home")], signature="s"
                ),
                "xesam:album":   dbus.String("Live Stream"),
            }
            return {
                "PlaybackStatus": dbus.String(self._status),
                "LoopStatus":     dbus.String("None"),
                "Rate":           dbus.Double(1.0),
                "Shuffle":        dbus.Boolean(False),
                "Metadata":       dbus.Dictionary(metadata, signature="sv"),
                "Volume":         dbus.Double(1.0),
                "Position":       dbus.Int64(0),
                "MinimumRate":    dbus.Double(1.0),
                "MaximumRate":    dbus.Double(1.0),
                "CanGoNext":      dbus.Boolean(False),
                "CanGoPrevious":  dbus.Boolean(False),
                "CanPlay":        dbus.Boolean(True),
                "CanPause":       dbus.Boolean(True),
                "CanSeek":        dbus.Boolean(False),
                "CanControl":     dbus.Boolean(True),
            }
        return {}

    @dbus.service.method(PROPS_IFACE, in_signature="ssv")
    def Set(self, interface, prop, value): pass

    @dbus.service.signal(PROPS_IFACE, signature="sa{sv}as")
    def PropertiesChanged(self, interface, changed, invalidated): pass

    # ── Public helpers called from main.py ────────────────────────────────────

    def set_playing(self, device: str = "", source: str = ""):
        self._device = device
        self._source = source
        self._set_status("Playing")

    def set_stopped(self):
        self._set_status("Stopped")

    def set_paused(self):
        self._set_status("Paused")

    # ── Internal ───────────────────────────────────────────────────────────────

    def _set_status(self, status: str):
        self._status = status
        self.PropertiesChanged(
            PLAYER_IFACE,
            {
                "PlaybackStatus": dbus.String(status),
                "Metadata": dbus.Dictionary(
                    self.GetAll(PLAYER_IFACE)["Metadata"], signature="sv"
                ),
            },
            [],
        )


def start_mpris(on_play=None, on_pause=None, on_stop=None) -> MprisPlayer:
    """
    Register ubuntu2home on the session D-Bus and start the GLib event loop
    in a background daemon thread.

    Returns the MprisPlayer instance so the caller can update its state.
    """
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    dbus.service.BusName(BUS_NAME, bus)  # keep reference alive
    player = MprisPlayer(bus, on_play=on_play, on_pause=on_pause, on_stop=on_stop)

    loop = GLib.MainLoop()
    thread = threading.Thread(target=loop.run, daemon=True, name="mpris-glib")
    thread.start()

    print("MPRIS2 registered → media keys and sound indicator active")
    return player
