from flask import Flask, request, send_file, render_template
from urllib.parse import urlparse
import tempfile, pathlib, shutil, io
import yt_dlp
app=Flask(__name__)
@app.get('/')
def home(): return render_template("index.html")
@app.post('/download')
def download():
    url=request.form.get('url','').strip(); quality=request.form.get('quality','192')
    try: p=urlparse(url)
    except ValueError: return render_template("index.html",error='Geçersiz bağlantı.'),400
    if p.scheme!='https' or p.netloc.lower() not in ('youtube.com','www.youtube.com','m.youtube.com','youtu.be','music.youtube.com') or quality not in ('128','192','320') or not request.form.get('permission'):
        return render_template("index.html",error='Geçerli bir YouTube bağlantısı ve izin onayı gerekli.'),400
    if not shutil.which('ffmpeg'): return render_template("index.html",error='FFmpeg kurulu değil.'),500
    with tempfile.TemporaryDirectory() as folder:
        try:
            with yt_dlp.YoutubeDL({'format':'bestaudio/best','noplaylist':True,'outtmpl':str(pathlib.Path(folder)/'audio.%(ext)s'),'postprocessors':[{'key':'FFmpegExtractAudio','preferredcodec':'mp3','preferredquality':quality}],'socket_timeout':30,'max_filesize':100*1024*1024}) as ydl:
                info=ydl.extract_info(url,download=True)
            data=io.BytesIO((pathlib.Path(folder)/'audio.mp3').read_bytes())
            name=''.join(c for c in info.get('title','audio') if c not in '/\\:*?"<>|\r\n')[:150] or 'audio'
            return send_file(data,mimetype='audio/mpeg',as_attachment=True,download_name=name+'.mp3')
        except Exception:
            return render_template("index.html",error='İndirme başarısız. Bağlantıyı ve erişim izinlerini kontrol et.'),502
if __name__=='__main__': app.run(host='127.0.0.1',port=5000)
