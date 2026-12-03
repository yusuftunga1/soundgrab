import unittest
from unittest.mock import patch

import launcher


class LauncherTests(unittest.TestCase):
    @patch("launcher.webbrowser.open", return_value=True)
    @patch("launcher.start_server")
    @patch("launcher.update_available", return_value=True)
    @patch("launcher.server_status", return_value={"active": 1})
    def test_active_download_defers_update_and_opens_existing_instance(self, status, update, start, browser):
        launcher.open_soundgrab()
        start.assert_not_called()
        browser.assert_called_once_with(launcher.URL + "/")

    @patch("launcher.webbrowser.open", return_value=True)
    @patch("launcher.start_server")
    @patch("launcher.subprocess.run")
    @patch("launcher.stop_idle_server", return_value=True)
    @patch("builtins.input", return_value="e")
    @patch("launcher.update_available", return_value=True)
    @patch("launcher.server_status", return_value={"active": 0})
    def test_confirmed_update_runs_before_start_and_open(self, status, update, answer, stop, command, start, browser):
        command.return_value.returncode = 0
        launcher.open_soundgrab()
        answer.assert_called_once()
        stop.assert_called_once()
        command.assert_called_once_with(launcher.run_batch("GUNCELLE.bat"), cwd=launcher.ROOT)
        start.assert_called_once()
        browser.assert_called_once_with(launcher.URL + "/")

    @patch("launcher.update_available")
    @patch("launcher.port_in_use", return_value=True)
    @patch("launcher.server_status", return_value=None)
    def test_does_not_replace_an_unrecognized_local_server(self, status, port, update):
        with self.assertRaises(RuntimeError):
            launcher.open_soundgrab()
        update.assert_not_called()
