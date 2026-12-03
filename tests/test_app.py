import tempfile
import unittest
from io import BytesIO
import os
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import yt_dlp

from app import AudioTooLarge, DISK_FULL, JOB_RETENTION, app, configure_temp_folder
from local_files import choose_output_folder, output_folder


VIDEO_ID = "dQw4w9WgXcQ"
WATCH_URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"


class SoundGrabTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.client.environ_base["HTTP_X_SOUNDGRAB_TOKEN"] = app.config["DOWNLOAD_TOKEN"]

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
    def test_metadata_accepts_link_in_post_body(self, downloader):
        extract = downloader.return_value.__enter__.return_value.extract_info
        extract.return_value = {"id": VIDEO_ID, "title": "Video"}
        response = self.client.post("/metadata", json={"url": WATCH_URL + "&si=tracking"})
        self.assertEqual(response.status_code, 200)
        extract.assert_called_once_with(WATCH_URL, download=False)
        self.assertEqual(self.client.post("/metadata", json={"url": []}).status_code, 400)

    @patch("app.yt_dlp.YoutubeDL")
    def test_instagram_preview_canonicalizes_reels_and_offers_native_mp4(self, downloader):
        ydl = downloader.return_value.__enter__.return_value
        ydl.extract_info.return_value = {"id": "123", "formats": []}
        ydl.process_ie_result.return_value = {
            "id": "123", "title": "Reel", "thumbnail": "https://scontent.cdninstagram.com/preview.jpg",
            "formats": [{"ext": "mp4", "protocol": "https", "filesize": 123}],
        }
        response = self.client.post("/metadata", json={
            "url": "https://instagram.com/reels/CFixture123/?igsh=tracking", "mode": "video",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["platform"], "instagram")
        self.assertEqual(response.json["qualities"][0]["key"], "source")
        ydl.extract_info.assert_called_once_with(
            "https://www.instagram.com/reel/CFixture123/", download=False, process=False, ie_key="Instagram",
        )
        ydl.process_ie_result.assert_called_once_with(ydl.extract_info.return_value, download=False)

    @patch("app.yt_dlp.YoutubeDL")
    def test_instagram_rejects_other_hosts_and_carousels(self, downloader):
        response = self.client.post("/metadata", json={"url": "https://instagram.com.example.test/reel/CFixture123/"})
        self.assertEqual(response.status_code, 400)
        downloader.assert_not_called()
        ydl = downloader.return_value.__enter__.return_value
        ydl.extract_info.return_value = {"_type": "playlist", "entries": [{"id": "123"}]}
        response = self.client.post("/metadata", json={"url": "https://www.instagram.com/p/CFixture123/"})
        self.assertEqual(response.status_code, 400)
        ydl.process_ie_result.assert_not_called()

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.shutil.which", return_value="ffmpeg")
    def test_instagram_job_uses_only_explicit_native_quality(self, ffmpeg, thread, jobs):
        settings = {"url": "https://instagram.com/p/CFixture123/?igsh=test", "permission": "on", "format": "mp4"}
        for fmt, quality in (("mp4", "720:60"), ("video_zip", "source"), ("srt", "manual:en")):
            self.assertEqual(self.client.post("/downloads", json={**settings, "format": fmt, "quality": quality}).status_code, 400)
        response = self.client.post("/downloads", json={**settings, "quality": "source"})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json["url"], "https://www.instagram.com/p/CFixture123/")
        thread.assert_called_once()

    @patch("app.yt_dlp.YoutubeDL")
    def test_video_metadata_only_exposes_usable_quality_choices(self, downloader):
        extract = downloader.return_value.__enter__.return_value.extract_info
        extract.return_value = {"id": VIDEO_ID, "title": "Video", "formats": [
            {"ext": "mp4", "width": 1280, "height": 720, "fps": 60,
             "vcodec": "avc1", "acodec": "none", "filesize": 100},
            {"ext": "m4a", "vcodec": "none", "acodec": "mp4a", "filesize": 25},
            {"ext": "webm", "width": 1920, "height": 1080, "fps": 60,
             "vcodec": "vp9", "acodec": "opus", "filesize": 200, "url": "https://private.example/media"},
        ]}
        response = self.client.post("/metadata", json={"url": WATCH_URL, "mode": "video"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["qualities"], [
            {"key": "720:60", "resolution": 720, "fps": 60, "size": 125, "estimated": True},
        ])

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
        self.assertIn(b"v1.8", response.data)
        self.assertIn(b"/static/app.js?v=1.8", response.data)
        self.assertIn(b"/static/style.css?v=1.8", response.data)
        self.assertIn(b'id="save-subtitle"', response.data)
        self.assertIn(b'id="choose-output-folder"', response.data)
        self.assertIn(b'id="video-settings"', response.data)
        self.assertIn(b'name="download_token"', response.data)
        self.assertIn(b'id="video-preview" hidden', response.data)
        self.assertIn(b'id="download-queue"', response.data)
        self.assertIn(b'id="recent-downloads"', response.data)
        self.assertIn(b'id="batch-links"', response.data)
        self.assertIn(b'id="pause-queue"', response.data)
        self.assertIn(b'id="restore-permission"', response.data)
        self.assertIn(b'id="clear-local-data"', response.data)
        self.assertIn(b'id="save-queue-archive"', response.data)
        self.assertNotIn("Set-Cookie", response.headers)

    def test_health_identifies_local_installation_and_active_jobs(self):
        from launcher import INSTALL_ID

        with patch("app.downloads", {"working": {}, "completed": {"expires": 1}}):
            response = self.client.get("/health")
        self.assertEqual(response.json["install"], INSTALL_ID)
        self.assertEqual(response.json["active"], 1)
        self.assertEqual(response.json["version"], "1.8")
        self.assertTrue(response.cache_control.no_store)

    def test_custom_temp_folder_is_used_if_writable(self):
        with tempfile.TemporaryDirectory() as folder, patch("app.pathlib.Path.read_text", return_value=folder):
            with patch("app.tempfile.tempdir", None):
                configure_temp_folder()
                self.assertEqual(tempfile.tempdir, folder)

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.shutil.which", return_value="ffmpeg")
    @patch("app.download_video", side_effect=yt_dlp.utils.DownloadError(
        "ERROR: unable to write data: [Errno 28] No space left on device"
    ))
    def test_disk_full_is_reported_instead_of_an_access_error(self, convert, ffmpeg, thread, jobs):
        start = self.client.post("/downloads", json={
            "url": WATCH_URL, "permission": "on", "format": "mp4", "quality": "720:60",
        })
        self.assertEqual(start.status_code, 202)
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
        status = self.client.get(f"/downloads/{start.json['id']}").json
        self.assertEqual(status["stage"], "failed")
        self.assertEqual(status["error"], DISK_FULL)
        self.assertTrue(status["retryable"])

    @patch("app.yt_dlp.YoutubeDL")
    def test_download_api_requires_permission_before_starting(self, downloader):
        for permission in (None, False, "off"):
            response = self.client.post("/downloads", json={
                "url": WATCH_URL, "format": "mp3", "permission": permission,
            })
            self.assertEqual(response.status_code, 400)
        downloader.assert_not_called()

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.shutil.which", return_value="ffmpeg")
    @patch("app.convert_audio")
    def test_progress_job_and_wav_response(self, convert, ffmpeg, thread, jobs):
        form = {"url": WATCH_URL, "permission": "on", "format": "wav"}
        response = self.client.post("/downloads", json=form)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json["url"], WATCH_URL)
        path = f"/downloads/{response.json['id']}"
        self.assertEqual(self.client.get(path).json["stage"], "preparing")
        self.assertEqual(self.client.get(path + "/file").status_code, 409)

        def convert_with_progress(video_id, audio_format, quality, progress_hooks):
            self.assertEqual((video_id, audio_format, quality), (VIDEO_ID, "wav", None))
            update = progress_hooks[0]
            update({"status": "downloading", "downloaded_bytes": 20})
            self.assertIsNone(self.client.get(path).json["percent"])
            update({"status": "downloading", "downloaded_bytes": 50, "total_bytes_estimate": 100,
                    "speed": 1024.4, "eta": 3.2})
            progress = self.client.get(path).json
            self.assertEqual((progress["percent"], progress["speed"], progress["eta"]), (50, 1024, 4))
            update({"status": "finished"})
            self.assertEqual(self.client.get(path).json["stage"], "converting")
            update({"status": "merging"})
            merging = self.client.get(path).json
            self.assertEqual(merging["stage"], "merging")
            self.assertIsNone(merging["speed"])
            self.assertIsNone(merging["eta"])
            return b"test wav", "Test.wav", "audio/wav"

        convert.side_effect = convert_with_progress
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
        self.assertEqual(self.client.get(path).json["stage"], "ready")
        self.assertEqual(self.client.get(path).json["filename"], "Test.wav")
        response = self.client.get(path + "/file")
        self.assertEqual(response.data, b"test wav")
        self.assertEqual(response.mimetype, "audio/wav")
        self.assertIn("Test.wav", response.headers["Content-Disposition"])
        response.close()

        next_job = self.client.post("/downloads", json=form).json["id"]
        worker = thread.call_args.kwargs
        convert.side_effect = ValueError("internal detail")
        worker["target"](*worker["args"])
        failed = self.client.get(f"/downloads/{next_job}")
        self.assertEqual(failed.json["stage"], "failed")
        self.assertTrue(failed.json["retryable"])
        self.assertNotIn("internal detail", failed.get_data(as_text=True))

        with patch("app.monotonic", return_value=jobs[next_job]["expires"] + JOB_RETENTION):
            self.assertEqual(self.client.get(f"/downloads/{next_job}").status_code, 404)
            self.assertEqual(self.client.get(path + "/file").status_code, 404)

    def test_downloads_reject_requests_without_token_or_from_another_origin(self):
        form = {"url": WATCH_URL, "permission": "on", "format": "mp3"}
        untrusted = app.test_client()
        self.assertEqual(untrusted.post("/downloads", json=form).status_code, 403)
        self.assertEqual(untrusted.post("/download", data=form).status_code, 403)
        self.assertEqual(self.client.post(
            "/downloads", json=form, headers={"Origin": "https://example.com"},
        ).status_code, 403)
        self.assertEqual(self.client.get(
            "/downloads/unknown/file", headers={"Sec-Fetch-Site": "cross-site"},
        ).status_code, 403)

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.Timer")
    @patch("app.shutil.which", return_value="ffmpeg")
    @patch("app.convert_audio", return_value=(b"audio", "Test.mp3", "audio/mpeg"))
    def test_same_id_starts_one_job_and_ready_file_survives_new_jobs(self, convert, ffmpeg, timer, thread, jobs):
        job_id = "a" * 32
        form = {"id": job_id, "url": WATCH_URL, "permission": "on", "format": "mp3"}
        for _ in range(2):
            self.assertEqual(self.client.post("/downloads", json=form).json["id"], job_id)
        thread.assert_called_once()
        response = self.client.post("/downloads", json={**form, "format": "wav"})
        self.assertEqual(response.status_code, 409)
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
        path = f"/downloads/{job_id}"
        status = self.client.get(path)
        self.assertEqual(status.json["stage"], "ready")
        self.assertGreater(status.json["remaining"], 295)
        for index in range(3):
            response = self.client.post("/downloads", json={**form, "id": str(index) * 32})
            self.assertEqual(response.status_code, 202)
        file = self.client.get(path + "/file")
        self.assertEqual(file.data, b"audio")
        file.close()
        with patch("app.monotonic", return_value=jobs[job_id]["expires"]):
            self.assertEqual(self.client.get(path + "/file").status_code, 410)
            self.assertEqual(self.client.get(path).json["stage"], "expired")
            self.assertEqual(self.client.post("/downloads", json=form).status_code, 202)
        self.assertEqual(thread.call_count, 4)

    def test_zip_contains_only_ready_files_and_gives_duplicate_names_suffixes(self):
        first, second, expired, pending = (character * 32 for character in "abcd")
        jobs = {
            first: dict(stage="ready", expires=200, file=(BytesIO(b"one"), "../Demo.mp3", "audio/mpeg"),
                        options=(VIDEO_ID, "mp3", "192")),
            second: dict(stage="ready", expires=200, file=(BytesIO(b"two"), "..\\demo.mp3", "audio/mpeg"),
                         options=(VIDEO_ID, "mp3", "192")),
            expired: dict(stage="ready", expires=50, file=(BytesIO(b"old"), "Old.wav", "audio/wav"),
                          options=(VIDEO_ID, "wav", None)),
            pending: dict(stage="preparing"),
        }
        query = [("job", key) for key in (first, second, expired, pending, first)]
        with patch("app.downloads", jobs), patch("app.monotonic", return_value=100):
            response = self.client.get("/downloads/archive", query_string=query)
            try:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "application/zip")
                self.assertIn("SoundGrab.zip", response.headers["Content-Disposition"])
                with ZipFile(BytesIO(response.data)) as archive:
                    self.assertEqual(archive.namelist(), ["_Demo.mp3", "_demo (2).mp3"])
                    self.assertEqual(archive.read("_Demo.mp3"), b"one")
                    self.assertEqual(archive.read("_demo (2).mp3"), b"two")
                self.assertTrue(response.cache_control.no_store)
                busy = self.client.get("/downloads/archive", query_string=query)
                self.assertEqual(busy.status_code, 503)
            finally:
                response.close()
            response = self.client.get("/downloads/archive", query_string=query)
            self.assertEqual(response.status_code, 200)
            response.close()
            self.assertEqual(self.client.get(
                "/downloads/archive", query_string={"job": expired},
            ).status_code, 410)

    def test_zip_rejects_invalid_selection_and_cross_site_requests(self):
        self.assertEqual(self.client.get("/downloads/archive").status_code, 400)
        self.assertEqual(self.client.get("/downloads/archive?job=invalid").status_code, 400)
        self.assertEqual(self.client.get(
            "/downloads/archive", headers={"Sec-Fetch-Site": "cross-site"},
        ).status_code, 403)

    @patch("app.choose_output_folder")
    def test_folder_picker_requires_channel_token_and_returns_selected_path(self, picker):
        picker.return_value = Path.cwd()
        self.assertEqual(app.test_client().post("/downloads/folder").status_code, 403)
        self.assertEqual(self.client.post(
            "/downloads/folder", headers={"Origin": "https://example.com"},
        ).status_code, 403)
        picker.assert_not_called()
        response = self.client.post("/downloads/folder")
        self.assertEqual(response.json, {"folder": str(Path.cwd())})
        picker.assert_called_once()

    @unittest.skipUnless(os.name == "nt", "Windows folder picker")
    @patch("local_files.subprocess.run")
    def test_windows_folder_selection_is_persisted(self, powershell):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            powershell.return_value.stdout = str(folder).encode("utf-8")
            setting = folder / ".output-setting"
            with patch("local_files.FOLDER_SETTING", setting):
                self.assertEqual(choose_output_folder(), folder)
                self.assertEqual(output_folder(), folder)
                self.assertIn("-STA", powershell.call_args.args[0])

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.Timer")
    @patch("app.shutil.which", return_value="ffmpeg")
    @patch("app.download_video")
    def test_download_goes_directly_to_chosen_folder_and_preserves_existing_file(self, convert, ffmpeg, timer, thread, jobs):
        convert.return_value = BytesIO(b"new"), "movie.mp4", "video/mp4"
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "movie.mp4").write_bytes(b"existing")
            with patch("app.output_folder", return_value=folder):
                result = self.client.post("/downloads", json={
                    "url": WATCH_URL, "permission": "on", "format": "mp4", "quality": "720:60",
                })
            worker = thread.call_args.kwargs
            worker["target"](*worker["args"])
            job_id = result.json["id"]
            try:
                status = self.client.get(f"/downloads/{job_id}").json
                self.assertEqual(status["saved_name"], "movie (2).mp4")
                self.assertIsNone(status["save_error"])
                self.assertEqual((folder / "movie.mp4").read_bytes(), b"existing")
                self.assertEqual((folder / "movie (2).mp4").read_bytes(), b"new")
                self.assertEqual(list(folder.glob("*.part")), [])
                with patch("app.output_folder", return_value=folder):
                    archive = self.client.post("/downloads/archive", json={"jobs": [job_id]})
                self.assertEqual(archive.json, {"saved_name": "SoundGrab.zip"})
                with ZipFile(folder / "SoundGrab.zip") as result_zip:
                    self.assertEqual(result_zip.read("movie.mp4"), b"new")
            finally:
                convert.return_value[0].close()

    def test_zip_can_stream_entries_that_need_zip64(self):
        job_id = "a" * 32
        payload = b"video" * 30
        with BytesIO(payload) as media:
            job = dict(stage="ready", expires=200, file=(media, "video.mp4", "video/mp4"),
                       options=(VIDEO_ID, "mp4", "720:60"))
            with patch("app.downloads", {job_id: job}), patch("app.monotonic", return_value=100), patch("zipfile.ZIP64_LIMIT", 100):
                response = self.client.get("/downloads/archive", query_string={"job": job_id})
                try:
                    self.assertEqual(response.status_code, 200)
                    with ZipFile(BytesIO(response.data)) as archive:
                        self.assertEqual(archive.read("video.mp4"), payload)
                finally:
                    response.close()

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.shutil.which", return_value="ffmpeg")
    @patch("app.convert_audio", side_effect=AudioTooLarge)
    def test_size_limit_explains_failure_and_disables_retry(self, convert, ffmpeg, thread, jobs):
        form = {"url": WATCH_URL, "permission": "on", "format": "wav"}
        self.assertEqual(self.client.post("/download", data=form).status_code, 413)
        start = self.client.post("/downloads", json=form)
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
        result = self.client.get(f"/downloads/{start.json['id']}").json
        self.assertEqual(result["stage"], "failed")
        self.assertFalse(result["retryable"])
        self.assertIn("100 MiB", result["error"])

    @patch("app.yt_dlp.YoutubeDL")
    @patch("app.shutil.which", return_value="ffmpeg")
    def test_format_selects_codec_extension_and_mimetype(self, ffmpeg, downloader):
        def extract(url, download):
            options = downloader.call_args.args[0]
            codec = options["postprocessors"][0]["preferredcodec"]
            Path(options["outtmpl"]).with_suffix(f".{codec}").write_bytes(b"audio")
            return {"title": "Test"}

        downloader.return_value.__enter__.return_value.extract_info.side_effect = extract
        for audio_format, mimetype in (
            ("m4a", "audio/mp4"), ("flac", "audio/flac"), ("wav", "audio/wav"),
        ):
            with self.subTest(audio_format=audio_format):
                response = self.client.post("/download", data={
                    "url": WATCH_URL, "permission": "on", "format": audio_format,
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, mimetype)
                self.assertIn(f"Test.{audio_format}", response.headers["Content-Disposition"])
                postprocessor = downloader.call_args.args[0]["postprocessors"][0]
                self.assertEqual(postprocessor["preferredcodec"], audio_format)
                self.assertNotIn("preferredquality", postprocessor)
                response.close()

    @patch("app.yt_dlp.YoutubeDL")
    def test_rejects_unsupported_format_and_invalid_mp3_quality(self, downloader):
        for fields in ({"format": "exe"}, {"format": []}, {"format": "mp3", "quality": "17"}):
            response = self.client.post("/downloads", json={
                "url": WATCH_URL, "permission": "on", **fields,
            })
            self.assertEqual(response.status_code, 400)
        downloader.assert_not_called()

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.Timer")
    @patch("app.shutil.which", return_value="ffmpeg")
    @patch("app.download_video")
    def test_video_queue_preserves_quality_and_serves_streaming_mp4(self, convert, ffmpeg, timer, thread, jobs):
        form = {"url": WATCH_URL, "permission": "on", "format": "mp4"}
        self.assertEqual(self.client.post("/downloads", json={**form, "quality": "720p"}).status_code, 400)
        self.assertEqual(self.client.post("/downloads", json={**form, "permission": "off", "quality": "720:60"}).status_code, 400)
        convert.return_value = (BytesIO(b"video"), "test.mp4", "video/mp4")
        start = self.client.post("/downloads", json={**form, "quality": "720:60"})
        self.assertEqual(start.status_code, 202)
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
        self.assertEqual(convert.call_args.args, (VIDEO_ID, "mp4", "720:60"))
        url = f"/downloads/{start.json['id']}"
        self.assertEqual(self.client.get(url).json["quality"], "720:60")
        response = self.client.get(url + "/file", buffered=False)
        self.assertEqual(response.mimetype, "video/mp4")
        self.assertEqual(response.content_length, 5)
        try:
            with patch("app.monotonic", return_value=jobs[start.json["id"]]["expires"]):
                self.assertEqual(self.client.get(url + "/file").status_code, 410)
                self.assertEqual(response.data, b"video")
                self.assertEqual(jobs[start.json["id"]]["readers"], 0)
        finally:
            response.close()
        self.assertTrue(convert.return_value[0].closed)

    @patch("app.downloads", new_callable=dict)
    @patch("app.Thread")
    @patch("app.Timer")
    @patch("app.shutil.which", return_value=None)
    @patch("video_download.cover_bytes", return_value=b"\xff\xd8\xff\xd9")
    def test_cover_only_download_does_not_require_ffmpeg(self, cover, ffmpeg, timer, thread, jobs):
        start = self.client.post("/downloads", json={"url": WATCH_URL, "permission": "on", "format": "jpg"})
        self.assertEqual(start.status_code, 202)
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
        response = self.client.get(f"/downloads/{start.json['id']}/file")
        try:
            self.assertEqual(response.mimetype, "image/jpeg")
            self.assertEqual(response.data, cover.return_value)
        finally:
            response.close()
            jobs[start.json["id"]]["file"][0].close()
        cover.assert_called_once_with(VIDEO_ID)

    @patch("app.yt_dlp.YoutubeDL")
    def test_batch_validates_lines_canonicalizes_aliases_and_preserves_order(self, downloader):
        second = "aqz-KE-bpKQ"
        response = self.client.post("/downloads/validate", json={"links": "\r\n".join([
            WATCH_URL + "&t=30",
            "",
            "https://example.com/video",
            f"https://youtu.be/{VIDEO_ID}",
            f"https://m.youtube.com/shorts/{second}",
        ])})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {
            "urls": [WATCH_URL, f"https://www.youtube.com/watch?v={second}"],
            "invalid": [2],
            "duplicates": 1,
        })
        downloader.assert_not_called()

    def test_batch_rejects_empty_or_oversized_lists(self):
        for links in ("  \n\t", [WATCH_URL], "x" * 20_001, (WATCH_URL + "\n") * 51):
            with self.subTest(links_type=type(links), length=len(links)):
                response = self.client.post("/downloads/validate", json={"links": links})
                self.assertEqual(response.status_code, 400)
