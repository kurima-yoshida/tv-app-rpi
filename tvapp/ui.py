"""Curses-based channel list UI."""

import curses


class ChannelListUI:
    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.channels = []
        self.selected = 0
        self.offset = 0
        self.status_message = ""

    def set_channels(self, channels):
        self.channels = channels
        self.selected = 0
        self.offset = 0

    def draw(self):
        self.stdscr.erase()
        height, width = self.stdscr.getmaxyx()

        # Header
        header = " tv-app-rpi - チャンネル一覧 "
        self.stdscr.addstr(0, 0, header.ljust(width), curses.A_REVERSE)

        # Status line
        status = self.status_message or ""
        if len(status) > width:
            status = status[: width - 1]
        self.stdscr.addstr(1, 0, status.ljust(width))

        # Channel list
        list_top = 2
        list_bottom = height - 2
        visible_rows = max(0, list_bottom - list_top)

        if visible_rows <= 0:
            self.stdscr.refresh()
            return

        self._ensure_visible(visible_rows)

        for i in range(visible_rows):
            idx = self.offset + i
            if idx >= len(self.channels):
                break

            ch = self.channels[idx]
            y = list_top + i

            number = ch.get("remoteControlKeyId") or ch.get("channel") or ""
            name = ch.get("name") or ""
            program = ch.get("programName") or ""

            left = f"{number:>3} {name}" if number else f"    {name}"
            line = f"{left}  {program}"
            line = line[: width - 1]

            attr = curses.A_NORMAL
            if idx == self.selected:
                attr = curses.A_REVERSE

            try:
                self.stdscr.addstr(y, 0, line.ljust(width - 1), attr)
            except curses.error:
                pass

        # Footer
        footer = " ↑/↓:選択  Enter:視聴  q:終了 "
        try:
            self.stdscr.addstr(height - 1, 0, footer.ljust(width), curses.A_DIM)
        except curses.error:
            pass

        self.stdscr.refresh()

    def _ensure_visible(self, visible_rows):
        if self.selected < 0:
            self.selected = 0
        if self.channels and self.selected >= len(self.channels):
            self.selected = len(self.channels) - 1

        if self.selected < self.offset:
            self.offset = self.selected
        elif self.selected >= self.offset + visible_rows:
            self.offset = self.selected - visible_rows + 1

    def move_selection(self, delta):
        if not self.channels:
            return
        self.selected = (self.selected + delta) % len(self.channels)

    def get_selected(self):
        if not self.channels or not (0 <= self.selected < len(self.channels)):
            return None
        return self.channels[self.selected]

    def set_status(self, message):
        self.status_message = message
