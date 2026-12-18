"""ovos-gui-tui: an OpenVoiceOS GUI-1 screen in a terminal."""
try:
    from importlib.metadata import version as _version
    __version__ = _version("ovos-gui-tui")
except Exception:  # running from a checkout that isn't installed
    __version__ = "0.0.0"
