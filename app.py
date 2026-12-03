from flask import Flask, jsonify, request, send_file, render_template
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit
import tempfile, pathlib, shutil, io
import re
import yt_dlp
app=Flask(__name__)

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
preview_slots = BoundedSemaphore(2)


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


def youtube_watch_url(video_id):
    return f"https://www.youtube.com/watch?v={video_id}"


@app.get("/metadata")
def metadata():
    video_id = youtube_video_id(request.args.get("url", "").strip())
    if not video_id:
        return jsonify(error="Geçerli bir YouTube video bağlantısı gir."), 400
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
            info = ydl.extract_info(youtube_watch_url(video_id), download=False)
    except yt_dlp.utils.DownloadError:
        return jsonify(error="Video bilgileri alınamadı. Bağlantıyı ve videonun erişilebilirliğini kontrol et."), 502
    except Exception:
        app.logger.exception("YouTube metadata lookup failed")
        return jsonify(error="Önizleme yüklenemedi. Biraz sonra tekrar dene."), 500
    finally:
        preview_slots.release()

    if (not isinstance(info, dict) or info.get("id") != video_id
            or not isinstance(info.get("title"), str) or not info["title"].strip()):
        return jsonify(error="YouTube geçerli video bilgisi döndürmedi."), 502

    channel = info.get("channel") or info.get("uploader")
    duration = info.get("duration")
    return jsonify(
        title=info["title"].strip()[:500],
        channel=channel.strip()[:300] if isinstance(channel, str) else "",
        duration=int(duration) if type(duration) in (int, float) and 0 <= duration <= 2**53 - 1 else None,
        thumbnail=f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
    )


@app.get('/')
def home(): return render_template("index.html")
@app.post('/download')
def download():
    url=request.form.get('url','').strip(); quality=request.form.get('quality','192')
    video_id = youtube_video_id(url)
    if not video_id or quality not in ('128','192','320') or not request.form.get('permission'):
        return render_template("index.html",error='Geçerli bir YouTube bağlantısı ve izin onayı gerekli.'),400
    if not shutil.which('ffmpeg'): return render_template("index.html",error='FFmpeg kurulu değil.'),500
    with tempfile.TemporaryDirectory() as folder:
        try:
            with yt_dlp.YoutubeDL({'format':'bestaudio/best','noplaylist':True,'outtmpl':str(pathlib.Path(folder)/'audio.%(ext)s'),'postprocessors':[{'key':'FFmpegExtractAudio','preferredcodec':'mp3','preferredquality':quality}],'socket_timeout':30,'max_filesize':100*1024*1024}) as ydl:
                info=ydl.extract_info(youtube_watch_url(video_id),download=True)
            data=io.BytesIO((pathlib.Path(folder)/'audio.mp3').read_bytes())
            name=''.join(c for c in info.get('title','audio') if c not in '/\\:*?"<>|\r\n')[:150] or 'audio'
            return send_file(data,mimetype='audio/mpeg',as_attachment=True,download_name=name+'.mp3')
        except Exception:
            return render_template("index.html",error='İndirme başarısız. Bağlantıyı ve erişim izinlerini kontrol et.'),502
if __name__=='__main__': app.run(host='127.0.0.1',port=5000)
