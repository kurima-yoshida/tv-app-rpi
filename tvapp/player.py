"""MPV player control.

Launches mpv without a desktop environment using the DRM/KMS GPU context.
Communicates with mpv via its JSON IPC socket for smooth channel switching.
"""

import json
import os
import socket
import subprocess
import tempfile
import time


class MPVPlayer:
    def __init__(self, config):
        self.config = config
        self.process = None
        self.ipc_socket = None
        self._log_path = None
        self._log_file = None

    def start(self, channel_id, channel_name="", program_name=""):
        """Start mpv and begin playback of the given channel."""
        if self.process is not None:
            self.stop()

        self.ipc_socket = os.path.join(tempfile.gettempdir(), "tv-app-rpi-mpv.sock")
        if os.path.exists(self.ipc_socket):
            try:
                os.unlink(self.ipc_socket)
            except OSError:
                pass

        cmd = self._build_command(self.ipc_socket)
        url = self._build_url(channel_id)

        # Capture mpv stderr to a log file so startup failures can be diagnosed.
        self._log_path = os.path.join(tempfile.gettempdir(), "tv-app-rpi-mpv.log")
        self._log_file = open(self._log_path, "w", buffering=1)

        # Start mpv with the first stream URL.
        self.process = subprocess.Popen(
            cmd + [url],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=self._log_file,
        )

        # Wait for IPC socket to become available.
        socket_appeared = False
        for _ in range(50):
            if os.path.exists(self.ipc_socket):
                socket_appeared = True
                break
            # If mpv exited early, stop waiting immediately.
            if self.process.poll() is not None:
                break
            time.sleep(0.05)

        if not socket_appeared:
            # Give mpv a moment to flush any remaining stderr output.
            if self.process is not None:
                try:
                    self.process.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    pass
            if self._log_file is not None:
                self._log_file.flush()
            log_tail = self._read_log_tail()
            exit_code = self.process.poll() if self.process is not None else None
            cmd_str = " ".join(cmd + [url])
            msg = "mpv IPC socket did not appear"
            msg += f"\ncommand: {cmd_str}"
            if exit_code is not None:
                msg += f"\nexit code: {exit_code}"
            if log_tail:
                msg += f"\nmpv log:\n{log_tail}"
            else:
                msg += "\nmpv log: (empty)"
            self.stop()
            raise PlayerError(msg)

        self.show_text(f"{channel_name}\n{program_name}", duration_ms=3000)

    def play_channel(self, channel_id, channel_name="", program_name=""):
        """Switch to a different channel in an already-running mpv instance."""
        url = self._build_url(channel_id)
        self._send_command("loadfile", url)
        self.show_text(f"{channel_name}\n{program_name}", duration_ms=3000)

    def stop(self):
        """Stop mpv and clean up resources."""
        if self.process is not None and self.process.poll() is None:
            try:
                self._send_command("quit")
            except PlayerError:
                pass
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.kill()
        self.process = None
        if self.ipc_socket and os.path.exists(self.ipc_socket):
            try:
                os.unlink(self.ipc_socket)
            except OSError:
                pass
        self.ipc_socket = None
        if self._log_file is not None:
            try:
                self._log_file.close()
            except OSError:
                pass
            self._log_file = None

    def is_running(self):
        return self.process is not None and self.process.poll() is None

    def show_text(self, text, duration_ms=3000):
        """Display an OSD message via mpv."""
        try:
            self._send_command("show-text", text, str(duration_ms))
        except PlayerError:
            pass

    def _build_command(self, ipc_socket):
        cfg = self.config.get("player", {})
        cmd = [cfg.get("command", "mpv")]

        if cfg.get("fullscreen", True):
            cmd.append("--fs")

        vo = cfg.get("vo")
        if vo:
            cmd.extend(["--vo", vo])

        gpu_context = cfg.get("gpu_context")
        if gpu_context:
            cmd.extend(["--gpu-context", gpu_context])

        hwdec = cfg.get("hwdec")
        if hwdec:
            cmd.extend(["--hwdec", hwdec])

        if cfg.get("deinterlace"):
            cmd.append("--deinterlace")

        if cfg.get("cache", True):
            cache_secs = cfg.get("cache_secs", 5.0)
            cmd.extend([
                "--cache=yes",
                f"--cache-secs={cache_secs}",
            ])
        else:
            cmd.append("--cache=no")

        # Keep UI minimal and disable interactive terminal handling.
        # --really-quiet is omitted so that startup errors are captured in the log.
        log_file = os.path.join(tempfile.gettempdir(), "tv-app-rpi-mpv-debug.log")
        cmd.extend([
            "--no-terminal",
            "--idle=no",
            "--force-window=immediate",
            f"--input-ipc-server={ipc_socket}",
            f"--log-file={log_file}",
        ])

        return cmd

    def _build_url(self, channel_id):
        cfg = self.config.get("player", {})
        modes = cfg.get("stream_modes", [0, 1, 2])
        mode = modes[0] if modes else 0
        base_url = self.config.get("epgstation", {}).get("base_url", "http://192.168.10.120:8888")
        return f"{base_url}/api/streams/live/{channel_id}/m2ts?mode={mode}"

    def _read_log_tail(self, lines=20):
        """Return the last few lines of the mpv stderr log, if available."""
        if not self._log_path or not os.path.exists(self._log_path):
            return ""
        try:
            with open(self._log_path, "r") as f:
                return "".join(f.readlines()[-lines:])
        except OSError:
            return ""

    def _send_command(self, *args):
        if not self.ipc_socket or not os.path.exists(self.ipc_socket):
            raise PlayerError("mpv IPC socket not available")

        payload = json.dumps({"command": list(args)}) + "\n"
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(2)
            sock.connect(self.ipc_socket)
            sock.sendall(payload.encode("utf-8"))
            # Read response so mpv does not block.
            try:
                sock.recv(4096)
            except socket.timeout:
                pass
        finally:
            sock.close()


class PlayerError(Exception):
    pass
