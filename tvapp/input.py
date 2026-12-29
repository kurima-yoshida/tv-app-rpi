"""Input handling for USB remote controls and keyboard.

This module reads input events from:
1. The terminal (curses keyboard input) - used as fallback.
2. Linux evdev devices - preferred for dedicated USB remotes.

Input is placed into a thread-safe queue so the main loop can handle it
regardless of whether the UI or MPV currently owns the display.
"""

import curses
import queue
import select
import threading


class InputEvent:
    """Normalized input event."""

    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    ENTER = "enter"
    BACK = "back"
    HOME = "home"
    APP_SWITCH = "app_switch"
    QUIT = "quit"
    UNKNOWN = "unknown"

    def __init__(self, action, raw_key=None):
        self.action = action
        self.raw_key = raw_key

    def __repr__(self):
        return f"InputEvent({self.action}, raw={self.raw_key!r})"


class InputThread(threading.Thread):
    """Read input from keyboard and/or evdev and put events into a queue."""

    def __init__(self, config, input_queue):
        super().__init__(daemon=True)
        self.config = config
        self.input_queue = input_queue
        self.use_keyboard = config.get("input", {}).get("keyboard", True)
        self.use_evdev = config.get("input", {}).get("evdev", False)
        self.evdev_device = config.get("input", {}).get("evdev_device")
        self._stop_event = threading.Event()
        self._keyboard_fd = None
        self._evdev = None
        self._evdev_fd = None

    def stop(self):
        self._stop_event.set()

    def run(self):
        if self.use_evdev:
            self._setup_evdev()

        while not self._stop_event.is_set():
            self._poll()

    def _setup_evdev(self):
        try:
            import evdev
        except ImportError:
            self._fallback_print("evdev module not installed; disabling evdev input.")
            self.use_evdev = False
            return

        try:
            if self.evdev_device:
                device_path = self.evdev_device
                device = evdev.InputDevice(device_path)
            else:
                device = self._find_keyboard_device(evdev)
                if device is None:
                    self._fallback_print("No suitable evdev input device found.")
                    self.use_evdev = False
                    return
                device_path = device.path

            device.grab()
            self._evdev = device
            self._evdev_fd = device.fd
            self._fallback_print(f"Using evdev device: {device_path} ({device.name})")
        except Exception as e:
            self._fallback_print(f"Failed to open evdev device: {e}")
            self.use_evdev = False

    def _find_keyboard_device(self, evdev):
        for path in evdev.list_devices():
            try:
                device = evdev.InputDevice(path)
                caps = device.capabilities()
                if evdev.ecodes.EV_KEY in caps:
                    keys = caps[evdev.ecodes.EV_KEY]
                    # Look for devices that have cursor/enter keys.
                    if (evdev.ecodes.KEY_UP in keys or
                            evdev.ecodes.KEY_DOWN in keys or
                            evdev.ecodes.KEY_ENTER in keys):
                        return device
            except (OSError, PermissionError):
                continue
        return None

    def _poll(self):
        timeout = 0.1
        fds = []
        if self.use_keyboard:
            self._keyboard_fd = self._get_keyboard_fd()
            if self._keyboard_fd is not None:
                fds.append(self._keyboard_fd)
        if self._evdev_fd is not None:
            fds.append(self._evdev_fd)

        if not fds:
            self._stop_event.wait(timeout)
            return

        readable, _, _ = select.select(fds, [], [], timeout)
        for fd in readable:
            if fd == self._keyboard_fd:
                self._read_keyboard()
            elif fd == self._evdev_fd:
                self._read_evdev()

    def _get_keyboard_fd(self):
        # When running under curses, stdin is already set up.
        # We read via the queue from curses getch instead.
        return None

    def push_curses_key(self, key):
        """Called by the UI loop to inject a curses key press."""
        event = self._normalize_curses_key(key)
        if event:
            self.input_queue.put(event)

    def _read_keyboard(self):
        # Placeholder if direct stdin handling is added later.
        pass

    def _read_evdev(self):
        import evdev
        try:
            for event in self._evdev.read():
                if event.type == evdev.ecodes.EV_KEY:
                    key_event = evdev.categorize(event)
                    if key_event.keystate == key_event.key_down:
                        normalized = self._normalize_evdev_key(key_event.keycode)
                        if normalized:
                            self.input_queue.put(normalized)
        except OSError:
            self.use_evdev = False
            self._evdev = None
            self._evdev_fd = None

    def _normalize_curses_key(self, key):
        mapping = {
            curses.KEY_UP: InputEvent.UP,
            curses.KEY_DOWN: InputEvent.DOWN,
            curses.KEY_LEFT: InputEvent.LEFT,
            curses.KEY_RIGHT: InputEvent.RIGHT,
            10: InputEvent.ENTER,  # Enter
            13: InputEvent.ENTER,  # Return
            27: InputEvent.BACK,   # Esc
            ord("q"): InputEvent.QUIT,
        }
        action = mapping.get(key)
        if action:
            return InputEvent(action, raw_key=key)
        return None

    def _normalize_evdev_key(self, keycode):
        # keycode may be a list of aliases.
        if isinstance(keycode, list):
            codes = keycode
        else:
            codes = [keycode]

        for code in codes:
            if code in ("KEY_UP",):
                return InputEvent(InputEvent.UP, raw_key=code)
            if code in ("KEY_DOWN",):
                return InputEvent(InputEvent.DOWN, raw_key=code)
            if code in ("KEY_LEFT", "KEY_CHANNELUP", "KEY_PAGEUP"):
                return InputEvent(InputEvent.LEFT, raw_key=code)
            if code in ("KEY_RIGHT", "KEY_CHANNELDOWN", "KEY_PAGEDOWN"):
                return InputEvent(InputEvent.RIGHT, raw_key=code)
            if code in ("KEY_ENTER", "KEY_KPENTER", "KEY_OK"):
                return InputEvent(InputEvent.ENTER, raw_key=code)
            if code in ("KEY_ESC", "KEY_BACK", "KEY_EXIT"):
                return InputEvent(InputEvent.BACK, raw_key=code)
            if code in ("KEY_HOME", "KEY_HOMEPAGE"):
                return InputEvent(InputEvent.HOME, raw_key=code)
            if code in ("KEY_COMPOSE", "KEY_MENU", "KEY_APP_SWITCH"):
                return InputEvent(InputEvent.APP_SWITCH, raw_key=code)
            if code in ("KEY_Q",):
                return InputEvent(InputEvent.QUIT, raw_key=code)
        return None

    def _fallback_print(self, message):
        # Avoid stderr during curses to prevent screen corruption.
        try:
            import sys
            sys.stderr.write(message + "\n")
        except Exception:
            pass
