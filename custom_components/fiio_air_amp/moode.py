"""Read what a moOde audio player is playing, whatever the source.

moOde plays its library with MPD, but AirPlay and Spotify Connect bypass MPD.
Its own web commands cover all of them, so this client uses only those.
"""

import json
from typing import Any
from urllib.parse import quote

from aiohttp import ClientError, ClientSession, ClientTimeout

from .protocol import Track

TIMEOUT = ClientTimeout(total=4)
RENDERER_DETAILS = {"AirPlay": "get_aplmeta", "Spotify": "get_spotmeta"}
PLACEHOLDERS = {"", "Unknown artist", "Unknown album", "Status", "AirPlay Source"}
COMMANDS = {
    "media_play": "play",
    "media_pause": "pause 1",
    "media_stop": "stop",
    "media_next_track": "next",
    "media_previous_track": "previous",
}


class MoodeError(Exception):
    """moOde did not return a usable reply."""


class MoodeBusyError(MoodeError):
    """A phone or another device controls the playback."""


def _text(value: Any) -> str | None:
    if not isinstance(value, str) or value.strip() in PLACEHOLDERS:
        return None
    return value.strip()


def _seconds(value: Any, divisor: int = 1) -> int | None:
    try:
        seconds = round(float(value) / divisor)
    except TypeError, ValueError, OverflowError:
        return None
    return seconds if seconds > 0 else None


class Moode:
    """Small client for the commands of moOde 8 and later."""

    def __init__(self, session: ClientSession, host: str) -> None:
        """Keep the address."""
        self._session = session
        self._base = f"http://{host}"
        self._renderer: str | None = None

    async def _get(self, path: str) -> dict[str, Any]:
        try:
            async with self._session.get(
                f"{self._base}/{path}", timeout=TIMEOUT, allow_redirects=False
            ) as response:
                response.raise_for_status()
                text = await response.text()
        except (ClientError, TimeoutError, UnicodeDecodeError) as err:
            raise MoodeError(f"moOde does not answer ({type(err).__name__})") from err
        if not text.strip():
            return {}
        try:
            data = json.loads(text)
        except ValueError as err:
            raise MoodeError("Unexpected reply from moOde") from err
        return data if isinstance(data, dict) else {}

    async def _mpd(self, command: str) -> dict[str, str]:
        """Read an MPD reply, which moOde returns as numbered lines."""
        lines = (await self._get(f"command/?cmd={command}")).values()
        pairs = (str(line).split(": ", 1) for line in lines)
        return {pair[0].lower(): pair[1] for pair in pairs if len(pair) == 2}

    def _cover(self, value: Any) -> str | None:
        if not isinstance(value, str) or not value or "notfound" in value:
            return None
        if value.startswith(("http://", "https://")):
            return value
        return f"{self._base}/{value.lstrip('/')}"

    async def read(self) -> Track | None:
        """Return the current track, or None when nothing plays."""
        song = await self._get("command/?cmd=get_currentsong")
        file = song.get("file")
        if isinstance(file, str) and file.endswith(" Active"):
            return await self._read_renderer(file.removesuffix(" Active"), song)
        self._renderer = None
        if "state" not in song:
            # The metadata file is turned off in moOde: ask MPD.
            song = await self._mpd("status") | await self._mpd("currentsong")
            if file := song.get("file"):
                song["coverurl"] = f"coverart.php/{quote(file, safe='')}"
        state = song.get("state")
        if state not in ("play", "pause"):
            return None
        return Track(
            title=_text(song.get("title")) or _text(song.get("name")),
            artist=_text(song.get("artist")),
            album=_text(song.get("album")),
            duration=_seconds(song.get("duration")),
            playing=state == "play",
            paused=state == "pause",
            service="moOde",
            cover=self._cover(song.get("coverurl")),
        )

    async def _read_renderer(self, name: str, song: dict[str, Any]) -> Track:
        self._renderer = name
        details: dict[str, Any] = {}
        for prefix, command in RENDERER_DETAILS.items():
            if name.startswith(prefix):
                details = await self._get(f"command/renderer.php?cmd={command}")
        merged = {**song, **{key: value for key, value in details.items() if value}}
        paused = details.get("playstate") == "Pause"
        return Track(
            title=_text(merged.get("title")),
            artist=_text(merged.get("artist")),
            album=_text(merged.get("album")),
            duration=_seconds(details.get("duration"), 1000),
            playing=not paused and song.get("outrate") != "Not playing",
            paused=paused,
            service=name,
            cover=self._cover(merged.get("cover_url") or merged.get("coverurl")),
        )

    async def command(self, service: str) -> None:
        """Control the library player. AirPlay and Spotify obey the phone only."""
        if self._renderer:
            raise MoodeBusyError(self._renderer)
        await self._get(f"command/?cmd={quote(COMMANDS[service])}")
