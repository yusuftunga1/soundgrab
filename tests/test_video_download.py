from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from video_download import VideoDownloadError, download_video, subtitle_choices, video_choices


VIDEO_ID = "aqz-KE-bpKQ"
FORMATS = [
    {"format_id": "a", "ext": "m4a", "vcodec": "none", "acodec": "mp4a", "protocol": "https", "filesize": 30},
    {"format_id": "v", "ext": "mp4", "width": 1280, "height": 720, "fps": 60,
     "vcodec": "avc1", "acodec": "none", "protocol": "https", "filesize": 70},
]


class VideoDownloadTests(unittest.TestCase):
    @patch("video_download.yt_dlp.YoutubeDL")
    def test_missing_quality_fails_without_replacing_it(self, downloader):
        def extract(url, download):
            options = downloader.call_args.args[0]
            return list(options["format"]({"formats": FORMATS}))

        downloader.return_value.__enter__.return_value.extract_info.side_effect = extract
        with self.assertRaisesRegex(VideoDownloadError, "artık kullanılamıyor"):
            download_video(VIDEO_ID, "mp4", "720:30")

    @patch("video_download.cover_bytes", return_value=b"cover")
    @patch("video_download.yt_dlp.YoutubeDL")
    def test_zip_packages_video_and_cover_and_reports_combined_progress(self, downloader, cover):
        events = []

        def extract(url, download):
            options = downloader.call_args.args[0]
            selection, = options["format"]({"formats": FORMATS})
            self.assertEqual(selection["format_id"], "v+a")
            hook = options["progress_hooks"][0]
            hook({"status": "finished", "filename": "video", "downloaded_bytes": 70})
            hook({"status": "downloading", "filename": "audio", "downloaded_bytes": 15})
            hook({"status": "finished", "filename": "audio", "downloaded_bytes": 30})
            options["postprocessor_hooks"][0]({"postprocessor": "Merger", "status": "started"})
            Path(options["outtmpl"]).with_suffix(".mp4").write_bytes(b"MP4 data")
            return {"title": "Video"}

        downloader.return_value.__enter__.return_value.extract_info.side_effect = extract
        file, name, mimetype = download_video(VIDEO_ID, "video_zip", "720:60", [events.append])
        with file:
            file.seek(0)
            with ZipFile(BytesIO(file.read())) as archive:
                self.assertEqual(archive.read("video.mp4"), b"MP4 data")
                self.assertEqual(archive.read("kapak.jpg"), b"cover")
        self.assertEqual((name, mimetype), ("Video.zip", "application/zip"))
        self.assertEqual([event["downloaded_bytes"] for event in events[:3]], [70, 85, 100])
        self.assertEqual([event["status"] for event in events],
                         ["downloading", "downloading", "finished", "merging", "packaging"])

    def test_drm_streams_are_excluded_and_portrait_uses_short_edge(self):
        portrait = {**FORMATS[1], "width": 720, "height": 1280, "fps": 29.97}
        protected = {**FORMATS[1], "width": 3840, "height": 2160, "has_drm": True}
        self.assertEqual(list(video_choices([FORMATS[0], portrait, protected])), ["720:29.97"])

    @patch("video_download.yt_dlp.YoutubeDL")
    def test_video_beyond_old_size_limit_reaches_completion(self, downloader):
        large_size = 700 * 1024 * 1024
        events = []
        source = []

        def extract(url, download):
            options = downloader.call_args.args[0]
            self.assertNotIn("max_filesize", options)
            self.assertEqual(options["concurrent_fragment_downloads"], 3)
            list(options["format"]({"formats": [FORMATS[0], {**FORMATS[1], "filesize": large_size}]}))
            hook = options["progress_hooks"][0]
            hook({"status": "finished", "filename": "video", "downloaded_bytes": large_size})
            hook({"status": "finished", "filename": "audio", "downloaded_bytes": 30})
            source.append(Path(options["outtmpl"]).with_suffix(".mp4"))
            source[0].write_bytes(b"MP4 data")
            return {"title": "Movie"}

        downloader.return_value.__enter__.return_value.extract_info.side_effect = extract
        file, name, mimetype = download_video(VIDEO_ID, "mp4", "720:60", [events.append])
        with file:
            self.assertEqual(Path(file.name), source[0])
            file.seek(0)
            self.assertEqual(file.read(), b"MP4 data")
        self.assertFalse(source[0].parent.exists())
        self.assertEqual(events[-1]["downloaded_bytes"], large_size + 30)
        self.assertEqual(events[-1]["status"], "finished")

    def test_subtitle_choices_label_original_automatic_tracks_and_omit_translations(self):
        manual = {"ext": "vtt", "name": "Türkçe"}
        original = {"ext": "vtt", "name": "English (Original)", "url": "https://example.com/?kind=asr"}
        translated = {"ext": "vtt", "url": "https://example.com/?kind=asr&tlang=fr"}
        self.assertEqual(subtitle_choices({
            "subtitles": {"tr": [manual], "live_chat": [{"ext": "json"}]},
            "automatic_captions": {"en-orig": [original], "en": [original], "fr": [translated]},
        }), [
            {"key": "manual:tr", "name": "Türkçe", "automatic": False},
            {"key": "auto:en-orig", "name": "English", "automatic": True},
        ])

    @patch("video_download.yt_dlp.YoutubeDL")
    def test_subtitles_use_exact_language_and_do_not_fetch_video(self, downloader):
        def extract(url, download):
            options = downloader.call_args.args[0]
            self.assertEqual(options["subtitleslangs"], ["^en\\-orig$"])
            self.assertTrue(options["writeautomaticsub"])
            self.assertTrue(options["skip_download"])
            Path(options["outtmpl"]).with_suffix(".en-orig.srt").write_bytes(b"subtitle data")
            return {"title": "Movie"}

        downloader.return_value.__enter__.return_value.extract_info.side_effect = extract
        self.assertEqual(download_video(VIDEO_ID, "srt", "auto:en-orig"),
                         (b"subtitle data", "Movie.en-orig.srt", "application/x-subrip"))

    @patch("video_download.yt_dlp.YoutubeDL")
    def test_instagram_video_keeps_the_native_progressive_mp4(self, downloader):
        ydl = downloader.return_value.__enter__.return_value
        source = "https://www.instagram.com/reel/CFixture123/"
        ydl.extract_info.return_value = {"id": "123"}

        def process(info, download):
            options = downloader.call_args.args[0]
            stream = {"format_id": "progressive", "ext": "mp4", "protocol": "https"}
            selection, = options["format"]({"formats": [stream, {**stream, "protocol": "http"}]})
            self.assertEqual(selection, stream)
            Path(options["outtmpl"]).with_suffix(".mp4").write_bytes(b"MP4 data")
            return {"title": "Reel"}

        ydl.process_ie_result.side_effect = process
        file, name, mime = download_video(source, "mp4", "source")
        with file:
            self.assertEqual(file.read(), b"MP4 data")
        self.assertEqual((name, mime), ("Reel.mp4", "video/mp4"))
        ydl.extract_info.assert_called_once_with(source, download=False, process=False, ie_key="Instagram")
