"""Main application entry point.

Coordinates the UI, input handling, EPGStation API client and MPV player.
"""

import curses
import os
import queue
import signal
import sys
import time
from pathlib import Path

from tvapp.api import EPGStationClient, APIError
from tvapp.config import load_config
from tvapp.input import InputEvent, InputThread
from tvapp.player import MPVPlayer, PlayerError
from tvapp.ui import ChannelListUI


class TVApp:
    def __init__(self, config):
        self.config = config
        self.api = EPGStationClient(
            base_url=config["epgstation"]["base_url"],
            timeout=config["epgstation"]["timeout"],
            max_retries=config["epgstation"]["max_retries"],
            retry_delay=config["epgstation"]["retry_delay"],
        )
        self.player = MPVPlayer(config)
        self.input_queue = queue.Queue()
        self.input_thread = InputThread(config, self.input_queue)
        self.ui = None
        self.stdscr = None
        self.channels = []
        self.current_channel_index = 0
        self.in_player = False
        self.running = True
        self._original_sigterm = None

    def _handle_signal(self, signum, frame):
        self.running = False

    def run(self, stdscr):
        self.stdscr = stdscr
        self.ui = ChannelListUI(stdscr)

        # Register signal handlers for clean shutdown.
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)

        curses.curs_set(0)
        stdscr.timeout(100)
        stdscr.keypad(True)

        # Initialize colors if supported.
        if curses.has_colors():
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_WHITE)

        self._load_channels()

        # Start input handling for evdev devices.
        self.input_thread.start()

        while self.running:
            self._tick()

        self._cleanup()

    def _load_channels(self):
        self.ui.set_status("チャンネル情報を取得中...")
        self.ui.draw()
        try:
            self.channels, _ = self.api.fetch_channel_list()
            self.ui.set_channels(self.channels)
            self.ui.set_status(f"{len(self.channels)} チャンネル")
        except APIError as e:
            self.ui.set_status(f"取得失敗: {e}")

    def _tick(self):
        if self.in_player:
            self._handle_player_input()
        else:
            self._handle_ui_input()

    def _handle_ui_input(self):
        self.ui.draw()

        try:
            key = self.stdscr.getch()
        except curses.error:
            key = -1

        if key != -1:
            self.input_thread.push_curses_key(key)

        try:
            event = self.input_queue.get(block=False)
        except queue.Empty:
            return

        action = event.action
        if action in (InputEvent.UP,):
            self.ui.move_selection(-1)
        elif action in (InputEvent.DOWN,):
            self.ui.move_selection(1)
        elif action == InputEvent.ENTER:
            selected = self.ui.get_selected()
            if selected:
                self._play_channel(selected)
        elif action in (InputEvent.BACK, InputEvent.HOME, InputEvent.APP_SWITCH):
            # In UI, back just reloads channels for convenience.
            self._load_channels()
        elif action == InputEvent.QUIT:
            self.running = False

    def _handle_player_input(self):
        if not self.player.is_running():
            self._exit_player()
            return

        # During playback curses is suspended; rely on evdev/queued input.
        try:
            event = self.input_queue.get(timeout=0.1)
        except queue.Empty:
            return

        action = event.action
        if action in (InputEvent.BACK, InputEvent.HOME, InputEvent.APP_SWITCH):
            self._exit_player()
        elif action in (InputEvent.RIGHT, InputEvent.DOWN):
            self._next_channel()
        elif action in (InputEvent.LEFT, InputEvent.UP):
            self._previous_channel()
        elif action == InputEvent.QUIT:
            self._exit_player()
            self.running = False

    def _play_channel(self, channel):
        if not self.channels:
            return
        try:
            self.current_channel_index = self.channels.index(channel)
        except ValueError:
            self.current_channel_index = 0

        self.in_player = True
        self.ui.set_status(f"再生開始: {channel.get('name', '')}")

        # Temporarily leave curses display so MPV can take over DRM.
        curses.endwin()

        try:
            self.player.start(
                channel_id=channel["id"],
                channel_name=channel.get("name", ""),
                program_name=channel.get("programName", ""),
            )
        except PlayerError as e:
            self._resume_ui()
            self.ui.set_status(f"再生エラー: {e}")
            self.in_player = False

    def _next_channel(self):
        if not self.channels:
            return
        self.current_channel_index = (self.current_channel_index + 1) % len(self.channels)
        self._switch_to_current_channel()

    def _previous_channel(self):
        if not self.channels:
            return
        self.current_channel_index = (self.current_channel_index - 1) % len(self.channels)
        self._switch_to_current_channel()

    def _switch_to_current_channel(self):
        channel = self.channels[self.current_channel_index]
        try:
            self.player.play_channel(
                channel_id=channel["id"],
                channel_name=channel.get("name", ""),
                program_name=channel.get("programName", ""),
            )
        except PlayerError:
            self._exit_player()

    def _exit_player(self):
        self.player.stop()
        self.in_player = False
        self._resume_ui()
        self._load_channels()

    def _resume_ui(self):
        # Re-initialize curses after MPV releases DRM.
        self.stdscr = curses.initscr()
        curses.noecho()
        curses.cbreak()
        self.stdscr.keypad(True)
        curses.curs_set(0)
        if curses.has_colors():
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_WHITE)
        self.ui.stdscr = self.stdscr
        self.ui.draw()

    def _cleanup(self):
        self.player.stop()
        self.input_thread.stop()
        if self.stdscr:
            curses.endwin()


def _default_config_path():
    """Return the config.toml path next to the tvapp package."""
    project_root = Path(__file__).resolve().parent.parent
    return str(project_root / "config.toml")


def main():
    config_path = os.environ.get("TV_APP_CONFIG", _default_config_path())
    config = load_config(config_path)

    # Ignore SIGTSTP to prevent accidental suspend when running on TTY.
    signal.signal(signal.SIGTSTP, signal.SIG_IGN)

    app = TVApp(config)
    try:
        curses.wrapper(app.run)
    except KeyboardInterrupt:
        app._cleanup()
        sys.exit(0)


if __name__ == "__main__":
    main()
