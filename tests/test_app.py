import unittest
from unittest.mock import patch

import yt_dlp

from app import app


VIDEO_ID = "dQw4w9WgXcQ"
WATCH_URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"


class SoundGrabTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def preview(self, url=WATCH_URL):
        return self.client.get("/metadata", query_string={"url": url})

    @patch("app.yt_dlp.YoutubeDL")
    def test_preview_canonicalizes_supported_links_and_only_returns_display_fields(self, downloader):
        extract = downloader.return_value.__enter__.return_value.extract_info
        extract.return_value = {
            "id": VIDEO_ID, "title": "<Video>", "channel": "  Kanal  ",
            "duration": 125.8, "thumbnail": "https://invalid.example/other",
            "formats": [{"url": "https://invalid.example/media"}],
        }
        for url in (
            WATCH_URL + "&list=PL123",
            f"https://youtu.be/{VIDEO_ID}?si=share",
            f"https://m.youtube.com/shorts/{VIDEO_ID}",
            f"https://www.youtube.com/live/{VIDEO_ID}",
            f"https://music.youtube.com/watch?v={VIDEO_ID}",
        ):
            with self.subTest(url=url):
                response = self.preview(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json, {
                    "title": "<Video>", "channel": "Kanal", "duration": 125,
                    "thumbnail": f"https://i.ytimg.com/vi/{VIDEO_ID}/hqdefault.jpg",
                })
                extract.assert_called_with(WATCH_URL, download=False)
        self.assertTrue(downloader.call_args.args[0]["skip_download"])

    @patch("app.yt_dlp.YoutubeDL")
    def test_invalid_urls_never_reach_the_extractor(self, downloader):
        for url in (
            "", f"http://youtu.be/{VIDEO_ID}", f"https://youtu.be.evil.example/{VIDEO_ID}",
            f"https://example.com@youtu.be/{VIDEO_ID}", f"https://youtu.be:443/{VIDEO_ID}",
            f"https://youtu.be/{VIDEO_ID}/extra", "https://youtu.be/short",
            WATCH_URL + f"&v={VIDEO_ID}", "https://www.youtube.com/playlist?list=PL123",
            "https://[broken", WATCH_URL + "&x=" + "x" * 2048,
        ):
            with self.subTest(url=url):
                response = self.preview(url)
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json)
        downloader.assert_not_called()

    @patch("app.yt_dlp.YoutubeDL")
    def test_missing_duration_and_upstream_failures(self, downloader):
        extract = downloader.return_value.__enter__.return_value.extract_info
        extract.return_value = {"id": VIDEO_ID, "title": "Video", "uploader": "Kanal"}
        response = self.preview()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["channel"], "Kanal")
        self.assertIsNone(response.json["duration"])

        extract.return_value = {"id": "differentId", "title": "Video"}
        self.assertEqual(self.preview().status_code, 502)
        extract.side_effect = yt_dlp.utils.DownloadError("internal detail")
        response = self.preview()
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("internal detail", response.get_data(as_text=True))

    @patch("app.yt_dlp.YoutubeDL")
    @patch("app.shutil.which", return_value="ffmpeg")
    def test_download_requires_permission_and_keeps_mp3_response(self, ffmpeg, downloader):
        self.assertEqual(self.client.post("/download", data={"url": WATCH_URL}).status_code, 400)
        downloader.assert_not_called()

        from pathlib import Path

        def extract(url, download):
            self.assertEqual(url, WATCH_URL)
            self.assertTrue(download)
            Path(downloader.call_args.args[0]["outtmpl"]).with_suffix(".mp3").write_bytes(b"test mp3")
            return {"title": "Test"}

        downloader.return_value.__enter__.return_value.extract_info.side_effect = extract
        response = self.client.post("/download", data={"url": WATCH_URL, "permission": "on", "quality": "320"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "audio/mpeg")
        self.assertEqual(response.data, b"test mp3")
        self.assertIn("Test.mp3", response.headers["Content-Disposition"])
        response.close()

    def test_home_contains_version_and_preview(self):
        response = self.client.get("/")
        self.assertIn(b"v0.4", response.data)
        self.assertIn(b'id="video-preview" hidden', response.data)
        self.assertIn(b'id="download-progress"', response.data)

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.shutil.which", return_value="ffmpeg")
    @patch("app.convert_to_mp3")
    def test_progress_job_and_mp3_response(self, convert, ffmpeg, thread, jobs):
        form = {"url": WATCH_URL, "permission": "on", "quality": "320"}
        response = self.client.post("/downloads", json=form)
        self.assertEqual(response.status_code, 202)
        path = f"/downloads/{response.json['id']}"
        self.assertEqual(self.client.get(path).json["stage"], "preparing")
        self.assertEqual(self.client.get(path + "/file").status_code, 409)

        def convert_with_progress(video_id, quality, hooks):
            self.assertEqual((video_id, quality), (VIDEO_ID, "320"))
            update = hooks[0]
            update({"status": "downloading", "downloaded_bytes": 20})
            self.assertIsNone(self.client.get(path).json["percent"])
            update({"status": "downloading", "downloaded_bytes": 50, "total_bytes_estimate": 100})
            self.assertEqual(self.client.get(path).json["percent"], 50)
            update({"status": "finished"})
            self.assertEqual(self.client.get(path).json["stage"], "converting")
            return b"test mp3", "Test.mp3"

        convert.side_effect = convert_with_progress
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
        self.assertEqual(self.client.get(path).json["stage"], "ready")
        response = self.client.get(path + "/file")
        self.assertEqual(response.data, b"test mp3")
        self.assertIn("Test.mp3", response.headers["Content-Disposition"])
        response.close()

        next_job = self.client.post("/downloads", json=form).json["id"]
        worker = thread.call_args.kwargs
        convert.side_effect = ValueError("internal detail")
        worker["target"](*worker["args"])
        failed = self.client.get(f"/downloads/{next_job}")
        self.assertEqual(failed.json["stage"], "failed")
        self.assertNotIn("internal detail", failed.get_data(as_text=True))

        with patch("app.monotonic", return_value=jobs[next_job]["expires"]):
            self.assertEqual(self.client.get(f"/downloads/{next_job}").status_code, 404)
