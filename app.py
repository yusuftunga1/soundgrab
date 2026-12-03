from flask import Flask, jsonify, request, send_file, render_template
from errno import ENOSPC
import hashlib
import math
import os
from secrets import compare_digest, token_urlsafe
from threading import BoundedSemaphore, Lock, Thread, Timer
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
from zipfile import ZIP_STORED, ZipFile, ZipInfo
import tempfile, pathlib, shutil, io
import re
from subprocess import SubprocessError
import yt_dlp
from local_files import choose_output_folder, output_folder, save_output, unique_file_name
from media_source import (
    INSTAGRAM_URL, InstagramError, extract_media, instagram_format_selector, instagram_mp4,
    instagram_thumbnail, instagram_url, media_url,
)
from video_download import (
    QUALITY_KEY, SUBTITLE_KEY, VIDEO_FORMATS, VideoDownloadError, download_video, subtitle_choices, video_choices,
)
app=Flask(__name__)
app.config.update(SOUNDGRAB_VERSION="1.8", TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"])
app.config["DOWNLOAD_TOKEN"] = token_urlsafe(32)

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
preview_slots = BoundedSemaphore(2)
archive_slot = BoundedSemaphore(1)
folder_dialog_slot = BoundedSemaphore(1)
download_lock = Lock()
downloads = {}
direct_downloads = 0
DOWNLOAD_TTL = 300
MAX_DOWNLOADS = 3
MAX_STORED_DOWNLOADS = 10
JOB_RETENTION = 1800
JOB_ID = re.compile(r"[a-f0-9]{32}")
MAX_FILE_SIZE = 100 * 1024 * 1024
DOWNLOAD_ERROR = "İndirme başarısız. Bağlantıyı ve erişim izinlerini kontrol et."
INSTAGRAM_ERROR = "Bu Instagram gönderisinden video alınamadı. Gönderi oturum gerektiriyor veya erişim geçici olarak kısıtlanmış olabilir."
FILE_TOO_LARGE = "Ses dosyası 100 MiB sınırını aşıyor. Daha kısa bir video veya daha küçük bir çıktı biçimi seç."
FILE_EXPIRED = "Dosyanın saklama süresi doldu. Yeniden indirme başlatabilirsin."
DISK_FULL = "Geçici dosyaların yazıldığı sürücüde yeterli boş alan yok. Yer açıp tekrar dene."
OUTPUT_ERROR = "Dosya seçilen klasöre yazılamadı. Klasörü ve yazma iznini kontrol et."
AUDIO_MIMETYPES = {
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "flac": "audio/flac",
    "wav": "audio/wav",
}


class AudioTooLarge(ValueError):
    pass


def configure_temp_folder():
    config = pathlib.Path(__file__).with_name(".soundgrab-temp-dir")
    try:
        value = config.read_text(encoding="utf-8-sig").strip()
        folder = pathlib.Path(value)
        if not folder.is_absolute() or not folder.is_dir():
            raise ValueError("The directory is unavailable.")
        with tempfile.TemporaryFile(dir=folder):
            pass
        tempfile.tempdir = str(folder)
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as error:
        app.logger.warning("Custom temporary directory unavailable; using the system directory (%s)", error)


def disk_space_error(error):
    if getattr(error, "errno", None) == ENOSPC or getattr(error, "winerror", None) == 112:
        return True
    if isinstance(error, yt_dlp.utils.DownloadError):
        message = str(error).lower()
        return any(marker in message for marker in (
            "no space left on device", "not enough space on the disk", "[errno 28]", "[winerror 112]",
        ))
    return False


@app.before_request
def protect_downloads():
    if request.endpoint not in {
        "download", "start_download", "download_status", "download_file", "download_archive", "download_folder",
    }:
        return None
    origin = request.headers.get("Origin")
    site = request.headers.get("Sec-Fetch-Site")
    if ((origin and origin != request.host_url.rstrip("/"))
            or site not in (None, "same-origin", "none")):
        return jsonify(error="İndirmeleri doğrudan yerel SoundGrab sayfasından başlat."), 403
    if request.method == "POST":
        token = request.headers.get("X-SoundGrab-Token") or request.form.get("download_token", "")
        if not compare_digest(token.encode(), app.config["DOWNLOAD_TOKEN"].encode()):
            return jsonify(error="SoundGrab sayfasını yenileyip tekrar dene."), 403
    return None


def youtube_video_id(url):
    if len(url) > 2048 or any(char.isspace() or ord(char) < 32 for char in url):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https":
        return None

    host = parts.netloc.lower()
    path = parts.path.rstrip("/").split("/")
    if host == "youtu.be" and len(path) == 2:
        video_id = path[1]
    elif host in YOUTUBE_HOSTS and parts.path == "/watch":
        ids = parse_qs(parts.query, keep_blank_values=True).get("v", [])
        video_id = ids[0] if len(ids) == 1 else ""
    elif host in YOUTUBE_HOSTS and len(path) == 3 and path[1] in {"shorts", "live", "embed", "v"}:
        video_id = path[2]
    else:
        return None
    return video_id if VIDEO_ID.fullmatch(video_id) else None


def media_source(value):
    if not isinstance(value, str):
        return None
    url = value.strip()
    return youtube_video_id(url) or instagram_url(url)


@app.route("/metadata", methods=["GET", "POST"])
def metadata():
    include_video = False
    if request.method == "POST":
        body = request.get_json(silent=True)
        url = body.get("url") if isinstance(body, dict) else None
        include_video = isinstance(body, dict) and body.get("mode") == "video"
    else:
        url = request.args.get("url")
    video_id = media_source(url)
    if not video_id:
        return jsonify(error="Geçerli bir YouTube veya Instagram video bağlantısı gir."), 400
    instagram = video_id.startswith(INSTAGRAM_URL)
    if not preview_slots.acquire(blocking=False):
        return jsonify(error="Önizleme şu anda meşgul. Biraz sonra tekrar dene."), 503

    try:
        with yt_dlp.YoutubeDL({
            "noplaylist": True,
            "skip_download": True,
            "quiet": True,
            "no_warnings": True,
            "ignore_no_formats_error": True,
            "socket_timeout": 5,
            "retries": 0,
            "extractor_retries": 0,
        }) as ydl:
            info = extract_media(ydl, video_id, download=False)
    except InstagramError as error:
        return jsonify(error=str(error)), 400
    except yt_dlp.utils.DownloadError:
        if instagram:
            return jsonify(error=INSTAGRAM_ERROR), 502
        return jsonify(error="Video bilgileri alınamadı. Bağlantıyı ve videonun erişilebilirliğini kontrol et."), 502
    except Exception:
        app.logger.exception("YouTube metadata lookup failed")
        return jsonify(error="Önizleme yüklenemedi. Biraz sonra tekrar dene."), 500
    finally:
        preview_slots.release()

    if not isinstance(info, dict) or (not instagram and info.get("id") != video_id):
        return jsonify(error="Kaynak geçerli video bilgisi döndürmedi."), 502

    channel = info.get("channel") or info.get("uploader")
    duration = info.get("duration")
    title = info.get("title")
    if not isinstance(title, str) or not title.strip():
        if not instagram:
            return jsonify(error="YouTube geçerli video bilgisi döndürmedi."), 502
        title = "Instagram videosu"
    result = dict(
        title=title.strip()[:500],
        channel=channel.strip()[:300] if isinstance(channel, str) else "",
        duration=int(duration) if type(duration) in (int, float) and 0 <= duration <= 2**53 - 1 else None,
        thumbnail=instagram_thumbnail(info.get("thumbnail")) if instagram
        else f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
    )
    if instagram:
        result["platform"] = "instagram"
    if include_video:
        formats = info.get("formats")
        if instagram:
            stream = instagram_mp4(formats) if isinstance(formats, list) else None
            result["qualities"] = [] if stream is None else [{
                "key": "source", "resolution": None, "fps": None,
                "size": stream.get("filesize") or stream.get("filesize_approx"),
                "estimated": not bool(stream.get("filesize")),
            }]
            result["subtitles"] = []
        else:
            choices = video_choices(formats) if isinstance(formats, list) and not info.get("is_live") else {}
            result["qualities"] = sorted(
                (item[0] for item in choices.values()), key=lambda option: (option["resolution"], option["fps"] or 0)
            )
            result["subtitles"] = subtitle_choices(info)
    return jsonify(result)


@app.get('/')
def home():
    response = app.make_response(render_template("index.html"))
    response.cache_control.no_store = True
    return response


@app.get("/health")
def health():
    location = os.path.normcase(str(pathlib.Path(__file__).resolve().parent))
    with download_lock:
        active = direct_downloads + sum("expires" not in job or bool(job.get("readers")) for job in downloads.values())
    if archive_slot.acquire(blocking=False):
        archive_slot.release()
    else:
        active += 1
    response = jsonify(
        install=hashlib.sha256(location.encode("utf-8")).hexdigest(),
        pid=os.getpid(),
        version=app.config["SOUNDGRAB_VERSION"],
        active=active,
    )
    response.cache_control.no_store = True
    return response


def validate_download(form, allow_video=False):
    url = form.get("url")
    video_id = media_source(url)
    quality = form.get("quality", "192")
    audio_format = form.get("format", "mp3")
    if not video_id or form.get("permission") != "on":
        return None, "Geçerli bir video bağlantısı ve izin onayı gerekli.", 400
    if not isinstance(audio_format, str):
        return None, "Desteklenen bir çıktı biçimi seç.", 400
    if allow_video and audio_format in VIDEO_FORMATS:
        if video_id.startswith(INSTAGRAM_URL):
            if audio_format != "mp4" or quality != "source":
                return None, "Instagram için kaynak kalitesinde MP4 veya bir ses biçimi seç.", 400
            if not shutil.which("ffmpeg"):
                return None, "FFmpeg kurulu değil.", 500
            return (video_id, audio_format, quality), None, 200
        if audio_format == "jpg":
            return (video_id, audio_format, None), None, 200
        key = SUBTITLE_KEY if audio_format == "srt" else QUALITY_KEY
        if not isinstance(quality, str) or not key.fullmatch(quality):
            message = "Bir altyazı dili seç." if audio_format == "srt" else "Önizlemede sunulan video kalitelerinden birini seç."
            return None, message, 400
        if not shutil.which("ffmpeg"):
            return None, "FFmpeg kurulu değil.", 500
        return (video_id, audio_format, quality), None, 200
    if audio_format not in AUDIO_MIMETYPES:
        return None, "Desteklenen bir çıktı biçimi seç.", 400
    if audio_format == "mp3" and quality not in ("128", "192", "320"):
        return None, "Geçerli bir MP3 kalitesi seç.", 400
    if not shutil.which("ffmpeg"):
        return None, "FFmpeg kurulu değil.", 500
    return (video_id, audio_format, quality if audio_format == "mp3" else None), None, 200


def convert_audio(video_id, audio_format, quality, progress_hooks=()):
    postprocessor = {"key": "FFmpegExtractAudio", "preferredcodec": audio_format}
    if quality is not None:
        postprocessor["preferredquality"] = quality
    with tempfile.TemporaryDirectory() as folder:
        folder = pathlib.Path(folder)
        source_format = "bestaudio[ext=m4a]/bestaudio/best" if audio_format == "m4a" else "bestaudio/best"
        if video_id.startswith(INSTAGRAM_URL):
            def source_format(context):
                yield from instagram_format_selector(context, require_audio=True)

        with yt_dlp.YoutubeDL({
            "format": source_format,
            "noplaylist": True,
            "outtmpl": str(folder / "audio.%(ext)s"),
            "postprocessors": [postprocessor],
            "progress_hooks": list(progress_hooks),
            "socket_timeout": 30,
            "max_filesize": MAX_FILE_SIZE,
        }) as ydl:
            info = extract_media(ydl, video_id, download=True)
        file = folder / f"audio.{audio_format}"
        if file.stat().st_size > MAX_FILE_SIZE:
            raise AudioTooLarge
        name = "".join(c for c in info.get("title", "audio") if c not in '/\\:*?"<>|\r\n')[:150] or "audio"
        return file.read_bytes(), f"{name}.{audio_format}", AUDIO_MIMETYPES[audio_format]


def send_audio(data, name, mimetype):
    response = send_file(io.BytesIO(data), mimetype=mimetype, as_attachment=True, download_name=name)
    response.cache_control.no_store = True
    return response


@app.post("/download")
def download():
    global direct_downloads
    options, error, status = validate_download(request.form)
    if error:
        return render_template("index.html", error=error), status
    with download_lock:
        direct_downloads += 1
    try:
        return send_audio(*convert_audio(*options))
    except AudioTooLarge:
        return render_template("index.html", error=FILE_TOO_LARGE), 413
    except Exception as error:
        if disk_space_error(error):
            return render_template("index.html", error=DISK_FULL), 507
        return render_template("index.html", error=DOWNLOAD_ERROR), 502
    finally:
        with download_lock:
            direct_downloads -= 1


def run_download(job, options):
    def update(event):
        with download_lock:
            if event["status"] in {"finished", "merging", "packaging"}:
                stage = "converting" if event["status"] == "finished" else event["status"]
                job.update(stage=stage, percent=None)
            elif event["status"] == "downloading":
                total = event.get("total_bytes") or event.get("total_bytes_estimate")
                downloaded = event.get("downloaded_bytes") or 0
                percent = min(99, max(0, int(downloaded / total * 100))) if total else None
                speed, eta = event.get("speed"), event.get("eta")
                job.update(
                    stage="downloading", percent=percent,
                    speed=round(speed) if type(speed) in (int, float) and math.isfinite(speed) and speed > 0 else None,
                    eta=math.ceil(eta) if type(eta) in (int, float) and math.isfinite(eta) and eta >= 0 else None,
                )

    try:
        convert = download_video if options[1] in VIDEO_FORMATS else convert_audio
        data, name, mimetype = convert(*options, progress_hooks=[update])
        temporary = data
        if isinstance(data, bytes):
            temporary = tempfile.TemporaryFile()
            try:
                temporary.write(data)
            except Exception:
                temporary.close()
                raise
        result = {"stage": "ready", "percent": 100, "file": (temporary, name, mimetype)}
        folder = job.get("output_folder")
        if folder is not None:
            with download_lock:
                job.update(stage="saving", percent=None)
            try:
                result["saved_name"] = save_output(temporary, name, folder)
            except OSError as error:
                result["save_error"] = "Seçilen sürücüde yeterli boş alan yok." if disk_space_error(error) else OUTPUT_ERROR
    except AudioTooLarge:
        result = {"stage": "failed", "percent": None, "error": FILE_TOO_LARGE, "retryable": False}
    except (VideoDownloadError, InstagramError) as error:
        result = {"stage": "failed", "percent": None, "error": str(error), "retryable": False}
    except Exception as error:
        message = DISK_FULL if disk_space_error(error) else (
            INSTAGRAM_ERROR if options[0].startswith(INSTAGRAM_URL) and isinstance(error, yt_dlp.utils.DownloadError)
            else DOWNLOAD_ERROR
        )
        result = {"stage": "failed", "percent": None, "error": message, "retryable": True}
    with download_lock:
        job.update(result, expires=monotonic() + DOWNLOAD_TTL)
    if result["stage"] == "ready":
        cleanup = Timer(DOWNLOAD_TTL, clean_downloads)
        cleanup.daemon = True
        cleanup.start()


def remove_expired_downloads():
    now = monotonic()
    for job_id in list(downloads):
        job = downloads[job_id]
        expires = job.get("expires")
        if expires is not None and expires <= now:
            if job["stage"] == "ready":
                job.update(stage="expired", percent=None, error=FILE_EXPIRED, retryable=False)
                close_expired_file(job)
            if expires + JOB_RETENTION <= now:
                del downloads[job_id]


def close_expired_file(job):
    if job["stage"] == "expired" and not job.get("readers") and "file" in job:
        job.pop("file")[0].close()


class JobFileReader:
    """Read a job file from a private cursor and delay cleanup while it is open."""

    def __init__(self, job):
        self.job = job
        self.file = job["file"][0]
        self.size = self.file.seek(0, os.SEEK_END)
        self.position = 0
        job["readers"] = job.get("readers", 0) + 1

    def read(self, size=-1):
        with download_lock:
            self.file.seek(self.position)
            data = self.file.read(size)
            self.position += len(data)
        if not data:
            self.close()
        return data

    def close(self):
        with download_lock:
            if self.job is not None:
                self.job["readers"] -= 1
                close_expired_file(self.job)
                self.job = None


def clean_downloads():
    with download_lock:
        remove_expired_downloads()


@app.route("/downloads/folder", methods=["GET", "POST"])
def download_folder():
    if request.method == "GET":
        folder = output_folder()
        return jsonify(folder=str(folder) if folder is not None else None)
    if not folder_dialog_slot.acquire(blocking=False):
        return jsonify(error="Klasör seçme penceresi zaten açık."), 409
    try:
        selected = choose_output_folder()
        if selected is None:
            return jsonify(cancelled=True)
        return jsonify(folder=str(selected))
    except (OSError, SubprocessError, UnicodeError):
        return jsonify(error="Klasör seçilemedi. Yazma iznin olan bir Windows klasörü seç."), 500
    finally:
        folder_dialog_slot.release()


@app.post("/downloads/validate")
def validate_download_links():
    if request.content_length is not None and request.content_length > 120_000:
        return jsonify(error="Bağlantı listesi çok uzun."), 413
    body = request.get_json(silent=True)
    text = body.get("links") if isinstance(body, dict) else None
    if not isinstance(text, str) or len(text) > 20_000:
        return jsonify(error="Bağlantı listesi boş veya çok uzun."), 400
    lines = [(index, line.strip()) for index, line in enumerate(text.split("\n")) if line.strip()]
    if not 1 <= len(lines) <= 50:
        return jsonify(error="Her satıra bir bağlantı yazarak 1–50 bağlantı gir."), 400

    video_ids = set()
    urls = []
    invalid = []
    duplicates = 0
    for index, line in lines:
        video_id = media_source(line)
        if not video_id:
            invalid.append(index)
        elif video_id in video_ids:
            duplicates += 1
        else:
            video_ids.add(video_id)
            urls.append(media_url(video_id))
    return jsonify(urls=urls, invalid=invalid, duplicates=duplicates)


@app.post("/downloads")
def start_download():
    form = request.get_json(silent=True)
    if not isinstance(form, dict):
        return jsonify(error="Geçersiz indirme isteği."), 400
    options, error, status = validate_download(form, allow_video=True)
    if error:
        return jsonify(error=error), status

    job_id = form.get("id", uuid4().hex)
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        return jsonify(error="Geçersiz indirme kimliği."), 400

    with download_lock:
        remove_expired_downloads()
        if job_id in downloads:
            if downloads[job_id]["options"] != options:
                return jsonify(error="İndirme kimliği farklı bir dosya için kullanılıyor."), 409
            return jsonify(id=job_id, url=media_url(options[0])), 202
        active = sum("expires" not in item for item in downloads.values())
        ready = sum(item["stage"] == "ready" for item in downloads.values())
        if active >= MAX_DOWNLOADS or active + ready >= MAX_STORED_DOWNLOADS:
            return jsonify(error="İndirme alanı dolu. Yer açıldığında yeniden denenecek."), 503
        job = {"stage": "preparing", "percent": None, "options": options, "output_folder": output_folder()}
        downloads[job_id] = job
        try:
            Thread(target=run_download, args=(job, options), daemon=True).start()
        except RuntimeError:
            del downloads[job_id]
            return jsonify(error="İndirme başlatılamadı. Biraz sonra tekrar dene."), 503
    return jsonify(id=job_id, url=media_url(options[0])), 202


@app.get("/downloads/<job_id>")
def download_status(job_id):
    with download_lock:
        remove_expired_downloads()
        job = downloads.get(job_id)
        if job is None:
            return jsonify(error="İndirme bulunamadı veya süresi doldu."), 404
        video_id, audio_format, quality = job["options"]
        ready = job["stage"] == "ready"
        downloading = job["stage"] == "downloading"
        response = jsonify(stage=job["stage"], percent=job["percent"],
                           speed=job.get("speed") if downloading else None,
                           eta=job.get("eta") if downloading else None,
                           error=job.get("error"), retryable=job.get("retryable"),
                           url=media_url(video_id), format=audio_format, quality=quality,
                           saved_name=job.get("saved_name"), save_error=job.get("save_error"),
                           filename=job["file"][1] if ready else None,
                           remaining=max(0, job["expires"] - monotonic()) if ready else None)
    response.cache_control.no_store = True
    return response


@app.get("/downloads/<job_id>/file")
def download_file(job_id):
    with download_lock:
        remove_expired_downloads()
        job = downloads.get(job_id)
        if job is None:
            return jsonify(error="İndirme bulunamadı veya süresi doldu."), 404
        if job["stage"] == "expired":
            return jsonify(error=FILE_EXPIRED), 410
        if job["stage"] != "ready":
            return jsonify(error="Dosya hazır değil."), 409
        _, name, mimetype = job["file"]
        reader = JobFileReader(job)
    try:
        response = send_file(reader, mimetype=mimetype, as_attachment=True, download_name=name, conditional=False)
    except Exception:
        reader.close()
        raise
    response.content_length = reader.size
    response.cache_control.no_store = True
    response.direct_passthrough = False
    response.call_on_close(reader.close)
    return response


@app.route("/downloads/archive", methods=["GET", "POST"])
def download_archive():
    folder = None
    if request.method == "POST":
        body = request.get_json(silent=True)
        job_ids = body.get("jobs") if isinstance(body, dict) else None
        folder = output_folder()
        if folder is None:
            return jsonify(error="Önce bir indirme klasörü seç."), 409
    else:
        job_ids = request.args.getlist("job")
    if (not isinstance(job_ids, list) or not 1 <= len(job_ids) <= MAX_STORED_DOWNLOADS
            or any(not isinstance(key, str) or not JOB_ID.fullmatch(key) for key in job_ids)):
        return jsonify(error="ZIP için geçerli indirmeler seç."), 400
    if not archive_slot.acquire(blocking=False):
        return jsonify(error="Bir ZIP dosyası hazırlanıyor veya indiriliyor."), 503

    entries = []
    archive = None
    response = None
    try:
        with download_lock:
            remove_expired_downloads()
            for job_id in dict.fromkeys(job_ids):
                job = downloads.get(job_id)
                if job is not None and job["stage"] == "ready":
                    name = job["file"][1]
                    entries.append((JobFileReader(job), name, "zip" if job["options"][1] == "video_zip" else job["options"][1]))
        if not entries:
            return jsonify(error="ZIP’e eklenebilecek hazır dosya kalmadı."), 410

        archive = tempfile.TemporaryFile()
        used_names = set()
        with ZipFile(archive, "w", compression=ZIP_STORED) as output:
            for reader, name, extension in entries:
                entry_info = ZipInfo(unique_file_name(name, extension, used_names))
                entry_info.file_size = reader.size
                with output.open(entry_info, "w") as entry:
                    shutil.copyfileobj(reader, entry, length=1024 * 1024)
        size = archive.tell()
        archive.seek(0)
        if folder is not None:
            return jsonify(saved_name=save_output(archive, "SoundGrab.zip", folder))
        response = send_file(archive, mimetype="application/zip", as_attachment=True, download_name="SoundGrab.zip")
        response.content_length = size
        response.cache_control.no_store = True
        response.direct_passthrough = False
        response.call_on_close(archive_slot.release)
        return response
    except (OSError, ValueError) as error:
        if disk_space_error(error):
            message = "Seçilen sürücüde yeterli boş alan yok." if folder is not None else DISK_FULL
            return jsonify(error=message), 507
        app.logger.exception("Unable to create SoundGrab archive")
        return jsonify(error="ZIP dosyası hazırlanamadı."), 500
    finally:
        for reader, _, _ in entries:
            reader.close()
        if response is None:
            if archive is not None:
                archive.close()
            archive_slot.release()


if __name__ == "__main__":
    configure_temp_folder()
    app.run(host="127.0.0.1", port=5000)
