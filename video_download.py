"""Select and prepare downloadable YouTube video and cover files."""

from contextlib import ExitStack
from http.client import HTTPSConnection, HTTPException
from io import BufferedReader
from pathlib import Path
import re
import tempfile
from threading import Lock
from urllib.parse import parse_qs, urlsplit
from zipfile import ZIP_STORED, ZipFile

import yt_dlp
from media_source import INSTAGRAM_URL, extract_media, instagram_format_selector


MAX_COVER_SIZE = 2 * 1024 * 1024
MAX_SUBTITLE_SIZE = 10 * 1024 * 1024
CONCURRENT_FRAGMENTS = 3
VIDEO_FORMATS = {"mp4", "video_zip", "jpg", "srt"}
QUALITY_KEY = re.compile(r"[1-9][0-9]{0,3}:(?:0|[1-9][0-9]{0,2}(?:\.[0-9]{1,3})?)")
LANGUAGE_KEY = re.compile(r"[A-Za-z0-9_-]{1,40}")
SUBTITLE_KEY = re.compile(r"(?:manual|auto):[A-Za-z0-9_-]{1,40}")


class VideoDownloadError(ValueError):
    """A user-facing video or cover preparation error."""


class PreparedMP4(BufferedReader):
    workspace = None

    def close(self):
        try:
            super().close()
        finally:
            if self.workspace is not None:
                cleanup, self.workspace = self.workspace, None
                cleanup.close()


def positive_size(value):
    return value if type(value) is int and value > 0 else None


def video_choices(formats):
    formats = [item for item in formats if isinstance(item, dict) and not item.get("has_drm")]
    audio = next((item for item in reversed(formats)
                  if item.get("ext") == "m4a" and item.get("vcodec") == "none"
                  and str(item.get("acodec", "")).startswith(("mp4a", "aac"))), None)
    choices = {}
    for stream in reversed(formats):
        codec = stream.get("vcodec")
        if stream.get("ext") != "mp4" or not isinstance(codec, str) or codec in ("", "none"):
            continue
        width, height = stream.get("width"), stream.get("height")
        if not all(type(value) is int and value > 0 for value in (width, height)):
            continue
        fps = stream.get("fps")
        fps = round(fps, 3) if type(fps) in (int, float) and 0 < fps < 1000 else 0
        resolution = min(width, height)
        key = f"{resolution}:{fps:g}"
        if not QUALITY_KEY.fullmatch(key):
            continue
        embedded_audio = str(stream.get("acodec", "")).startswith(("mp4a", "aac"))
        if not embedded_audio and (stream.get("acodec") != "none" or audio is None):
            continue
        h264 = codec.startswith(("avc1", "h264"))
        if key in choices and (not h264 or choices[key][3]):
            continue

        streams = [stream] if embedded_audio else [stream, audio]
        sizes = [positive_size(item.get("filesize")) or positive_size(item.get("filesize_approx"))
                 for item in streams]
        size = sum(sizes) if all(sizes) else None
        exact = len(streams) == 1 and positive_size(stream.get("filesize")) is not None
        choices[key] = ({
            "key": key, "resolution": resolution, "fps": fps or None, "size": size,
            "estimated": size is not None and not exact,
        }, stream, None if embedded_audio else audio, h264)
    return choices


def subtitle_choices(info):
    choices = []
    for kind, field in (("manual", "subtitles"), ("auto", "automatic_captions")):
        tracks = info.get(field)
        if not isinstance(tracks, dict):
            continue
        for language, streams in tracks.items():
            if not isinstance(language, str) or not LANGUAGE_KEY.fullmatch(language) or not isinstance(streams, list):
                continue
            stream = next((item for item in streams if isinstance(item, dict)
                           and item.get("ext") in {"srt", "vtt"}), None)
            if stream is None:
                continue
            if kind == "auto" and not language.endswith("-orig"):
                if f"{language}-orig" in tracks or not isinstance(stream.get("url"), str):
                    continue
                try:
                    query = parse_qs(urlsplit(stream["url"]).query)
                except ValueError:
                    continue
                if query.get("kind") != ["asr"] or "tlang" in query:
                    continue
            choices.append({
                "key": f"{kind}:{language}",
                "name": str(stream.get("name") or language).removesuffix(" (Original)")[:80],
                "automatic": kind == "auto",
            })
    return choices


def cover_bytes(video_id):
    connection = HTTPSConnection("i.ytimg.com", timeout=10)
    try:
        connection.request("GET", f"/vi/{video_id}/hqdefault.jpg")
        with connection.getresponse() as response:
            data = response.read(MAX_COVER_SIZE + 1) if response.status == 200 else b""
    except (OSError, HTTPException):
        data = b""
    finally:
        connection.close()
    if not 4 <= len(data) <= MAX_COVER_SIZE or not data.startswith(b"\xff\xd8\xff"):
        raise VideoDownloadError("Kapak fotoğrafı alınamadı. Yalnızca MP4 olarak tekrar deneyebilirsin.")
    return data


def safe_title(info, video_id):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", str(info.get("title") or video_id))
    return name.strip(" .")[:145] or video_id


def download_subtitles(video_id, quality, progress_hooks):
    kind, language = quality.split(":", 1)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        with yt_dlp.YoutubeDL({
            "outtmpl": str(folder / "subtitle.%(ext)s"), "noplaylist": True,
            "skip_download": True, "ignore_no_formats_error": True, "socket_timeout": 15,
            "writesubtitles": kind == "manual", "writeautomaticsub": kind == "auto",
            "subtitleslangs": [f"^{re.escape(language)}$"], "subtitlesformat": "srt/vtt",
            "progress_hooks": list(progress_hooks),
            "postprocessors": [{"key": "FFmpegSubtitlesConvertor", "format": "srt", "when": "before_dl"}],
        }) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=True)
        subtitle = folder / f"subtitle.{language}.srt"
        if not subtitle.is_file() or not 0 < subtitle.stat().st_size <= MAX_SUBTITLE_SIZE:
            raise VideoDownloadError("Seçilen altyazı hazırlanamadı. Önizlemeyi yenileyip başka bir dil seçebilirsin.")
        return subtitle.read_bytes(), f"{safe_title(info, video_id)}.{language}.srt", "application/x-subrip"


def download_video(video_id, output_format, quality, progress_hooks=()):
    if output_format == "jpg":
        return cover_bytes(video_id), f"{video_id}-kapak.jpg", "image/jpeg"
    if output_format == "srt":
        return download_subtitles(video_id, quality, progress_hooks)

    expected_size = None
    expected_streams = 1
    received = {}
    finished = set()
    progress_lock = Lock()

    def select(context):
        nonlocal expected_size, expected_streams
        if video_id.startswith(INSTAGRAM_URL):
            yield from instagram_format_selector(context)
            return
        choice = video_choices(context["formats"]).get(quality)
        if choice is None:
            raise VideoDownloadError("Seçtiğin kalite artık kullanılamıyor. Önizlemeyi yenile ve bir kalite seç.")
        metadata, video, audio, _ = choice
        expected_size = metadata["size"]
        expected_streams = 1 if audio is None else 2
        if audio is None:
            yield video
        else:
            yield {
                "format_id": f"{video['format_id']}+{audio['format_id']}",
                "ext": "mp4",
                "requested_formats": [video, audio],
                "protocol": f"{video['protocol']}+{audio['protocol']}",
            }

    def reject_live(info, *, incomplete=False):
        if info.get("is_live") or info.get("live_status") in {"is_live", "is_upcoming"}:
            raise VideoDownloadError("Canlı yayın tamamlandıktan sonra videoyu indirebilirsin.")
        return None

    def report_progress(event):
        if event.get("status") not in {"downloading", "finished"}:
            return
        with progress_lock:
            filename = event.get("filename")
            received[filename] = max(received.get(filename, 0), event.get("downloaded_bytes") or 0)
            total = sum(received.values())
            if event["status"] == "finished":
                finished.add(filename)
            status = "finished" if len(finished) >= expected_streams else "downloading"
            speed = event.get("speed")
            total_size = expected_size
            if total_size is None and expected_streams == 1:
                total_size = event.get("total_bytes") or event.get("total_bytes_estimate")
            eta = max(0, (total_size - total) / speed) if total_size and speed and speed > 0 else None
            for hook in progress_hooks:
                hook({"status": status, "downloaded_bytes": total, "total_bytes_estimate": total_size,
                      "speed": speed, "eta": eta})

    def report_merger(event):
        if event.get("postprocessor") == "Merger" and event.get("status") == "started":
            for hook in progress_hooks:
                hook({"status": "merging"})

    with ExitStack() as workspace:
        folder = Path(workspace.enter_context(tempfile.TemporaryDirectory()))
        with yt_dlp.YoutubeDL({
            "format": select, "merge_output_format": "mp4",
            "outtmpl": str(folder / "video.%(ext)s"), "noplaylist": True,
            "match_filter": reject_live, "progress_hooks": [report_progress],
            "postprocessor_hooks": [report_merger],
            "socket_timeout": 30, "concurrent_fragment_downloads": CONCURRENT_FRAGMENTS,
        }) as ydl:
            info = extract_media(ydl, video_id, download=True)
        video_path = folder / "video.mp4"
        if not video_path.is_file():
            raise VideoDownloadError("MP4 dosyası hazırlanamadı. Önizlemeyi yenileyip tekrar dene.")
        name = safe_title(info, video_id.rstrip("/").rsplit("/", 1)[-1])
        if output_format == "mp4":
            video_file = PreparedMP4(video_path.open("rb", buffering=0))
            video_file.workspace = workspace.pop_all()
            return video_file, f"{name}.mp4", "video/mp4"

        for hook in progress_hooks:
            hook({"status": "packaging"})
        cover = cover_bytes(video_id)
        result = tempfile.TemporaryFile()
        try:
            with ZipFile(result, "w", compression=ZIP_STORED) as archive:
                archive.write(video_path, "video.mp4")
                archive.writestr("kapak.jpg", cover)
            return result, f"{name}.zip", "application/zip"
        except BaseException:
            result.close()
            raise
