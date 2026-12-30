"""Configuration loading utilities."""

import os
import sys


def load_config(path):
    """Load configuration from a TOML file.

    Supports Python 3.11+ tomllib or tomli for older versions.
    Falls back to environment variables for required values.
    """
    try:
        import tomllib
    except ImportError:
        try:
            import tomli as tomllib
        except ImportError:
            tomllib = None

    defaults = {
        "epgstation": {
            "base_url": os.environ.get("EPGSTATION_BASE_URL", "http://192.168.10.120:8888"),
            "timeout": 10,
            "max_retries": 3,
            "retry_delay": 1.0,
        },
        "player": {
            "command": "mpv",
            "fullscreen": True,
            "vo": "gpu",
            "gpu_context": "drm",
            "hwdec": "drm-copy",
            "deinterlace": False,
            "cache": True,
            "cache_secs": 5.0,
            "stream_modes": [0, 1, 2],
        },
        "input": {
            "keyboard": True,
            "evdev": True,
            "evdev_device": None,
        },
        "ui": {
            "refresh_interval": 60,
            "selected_color": 1,
        },
    }

    config = dict(defaults)

    if path and os.path.exists(path):
        if tomllib is None:
            print("ERROR: TOML parser not available. Install tomli or use Python 3.11+.", file=sys.stderr)
            sys.exit(1)
        with open(path, "rb") as f:
            loaded = tomllib.load(f)
        _merge(config, loaded)

    return config


def _merge(base, override):
    """Recursively merge override dict into base dict."""
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _merge(base[key], value)
        else:
            base[key] = value
