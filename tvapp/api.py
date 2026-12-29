"""EPGStation API client.

Mirrors the Android app's API usage:
- GET /api/channels
- GET /api/schedules/broadcasting?isHalfWidth=true
"""

import json
import time
import urllib.error
import urllib.request


class EPGStationClient:
    def __init__(self, base_url, timeout=10, max_retries=3, retry_delay=1.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay

    def _get_json(self, url):
        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "tv-app-rpi/0.1.0",
                        "Accept": "application/json",
                    },
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as e:
                last_error = e
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay)
        raise APIError(f"Failed to fetch {url}: {last_error}")

    def get_channels(self):
        url = f"{self.base_url}/api/channels"
        return self._get_json(url)

    def get_broadcasting_schedules(self, half_width=True):
        url = f"{self.base_url}/api/schedules/broadcasting?isHalfWidth={str(half_width).lower()}"
        return self._get_json(url)

    def fetch_channel_list(self):
        """Fetch channels enriched with current program names.

        Returns a list of channel dicts in the same order as returned by
        EPGStation's broadcasting schedules endpoint, which is the same
        ordering used by the Android app.
        """
        channels = self.get_channels()
        schedules = self.get_broadcasting_schedules(half_width=True)

        # Build a lookup from channel id to channel metadata.
        channel_map = {}
        for ch in channels:
            channel_map[ch.get("id")] = ch

        result = []
        program_names = {}
        for schedule in schedules:
            ch = schedule.get("channel")
            programs = schedule.get("programs") or []
            if ch is None or not programs:
                continue

            channel_id = ch.get("id")
            full_channel = channel_map.get(channel_id)
            if full_channel is None:
                continue

            program_name = programs[0].get("name") or ""
            program_names[channel_id] = program_name
            result.append({
                "id": channel_id,
                "name": full_channel.get("name") or full_channel.get("halfWidthName") or "",
                "halfWidthName": full_channel.get("halfWidthName") or "",
                "remoteControlKeyId": full_channel.get("remoteControlKeyId"),
                "channelType": full_channel.get("channelType") or "",
                "channel": full_channel.get("channel") or "",
                "programName": program_name,
            })

        return result, program_names

    def build_stream_url(self, channel_id, mode=0):
        return f"{self.base_url}/api/streams/live/{channel_id}/m2ts?mode={mode}"


class APIError(Exception):
    pass
