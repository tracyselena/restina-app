"""Checks that run without a Mac: python3 -m unittest discover tests"""
import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eyecare


class CoreTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for name, value in {
            'SETTINGS_FILE':      self.dir / 'settings.json',
            'LAUNCH_AGENTS_DIR':  self.dir / 'agents',
            'LAUNCH_PLIST_PATH':  self.dir / 'agents' / 'com.restina.app.plist',
            'INSTANCE_LOCK_FILE': self.dir / 'lock',
        }.items():
            patcher = mock.patch.object(eyecare, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_changing_one_setting_keeps_newer_changes(self):
        eyecare.update_settings(manual_override=False)
        eyecare.update_settings(sound_start='Ping')
        self.assertIs(eyecare.load_settings()['manual_override'], False)

    def test_damaged_file_is_kept(self):
        eyecare.SETTINGS_FILE.write_text('{broken')
        eyecare.update_settings(sound_start='Ping')
        damaged = Path(f'{eyecare.SETTINGS_FILE}.damaged')
        self.assertEqual(damaged.read_text(), '{broken')

    def test_finished_day_is_reported_once_with_its_counts(self):
        eyecare.update_settings(consent=True, device_id='d', breaks_today=7,
                                breaks_today_date='2026-01-01',
                                timer_active_today=True)
        self.assertEqual(eyecare.roll_over_day('2026-01-02'), ('d', 7, True))
        self.assertIsNone(eyecare.roll_over_day('2026-01-02'))
        self.assertEqual(eyecare.load_settings()['breaks_today'], 0)

    def test_no_report_without_consent(self):
        eyecare.update_settings(device_id='d', breaks_today_date='2026-01-01',
                                timer_active_today=True)
        self.assertIsNone(eyecare.roll_over_day('2026-01-02'))

    def test_launch_at_login_never_calls_launchctl(self):
        with mock.patch.object(eyecare.subprocess, 'run') as run:
            eyecare.enable_launch_at_login()
            with open(eyecare.LAUNCH_PLIST_PATH, 'rb') as fh:
                self.assertEqual(plistlib.load(fh)['Label'], 'com.restina.app')
            eyecare.disable_launch_at_login()
            run.assert_not_called()
        self.assertFalse(eyecare.LAUNCH_PLIST_PATH.exists())

    def detect(self, camera, users, call_tab=False):
        with mock.patch.object(eyecare, 'camera_in_use', return_value=camera), \
             mock.patch.object(eyecare, 'mic_users', return_value=users), \
             mock.patch.object(eyecare, 'browser_has_call_tab',
                               return_value=call_tab):
            return eyecare.active_video_call()

    def test_only_video_calls_count(self):
        self.assertIsNone(self.detect(False, []))
        self.assertIsNone(self.detect(False, ['com.superduper.superwhisper']))
        self.assertIsNone(self.detect(False, ['com.example.showthrough']))
        self.assertEqual(self.detect(False, ['us.zoom.xos']), 'call')
        self.assertEqual(self.detect(False, ['com.microsoft.teams2']), 'call')
        self.assertEqual(self.detect(True, []), 'camera')

    def test_browser_needs_a_call_tab(self):
        chrome = ['com.google.Chrome.helper']
        self.assertIsNone(self.detect(False, chrome, call_tab=False))
        self.assertEqual(self.detect(False, chrome, call_tab=True), 'call')

    def test_which_tabs_are_calls(self):
        def is_call(url):
            return bool(eyecare._CALL_TAB.search(url))
        self.assertTrue(is_call('https://meet.google.com/abc-defg-hij'))
        self.assertFalse(is_call('https://meet.google.com/landing'))
        self.assertFalse(is_call('https://docs.google.com/document/d/1'))

    def test_call_check_names_the_app(self):
        with mock.patch.object(eyecare, 'mic_processes',
                               return_value=[(42, 'com.example.dictate')]), \
             mock.patch.object(eyecare, 'process_name', return_value='Dictate'):
            self.assertEqual(eyecare.describe_mic_processes(),
                             ['Dictate | com.example.dictate | not a call'])

    def test_second_copy_is_refused(self):
        self.assertTrue(eyecare.acquire_single_instance())
        first = eyecare._instance_lock
        self.addCleanup(first.close)
        self.assertFalse(eyecare.acquire_single_instance())


class BreakGateTests(unittest.TestCase):
    """The app checks every 5 seconds. DUE is when the countdown hits zero."""
    DUE = 1200

    def first_start(self, usage_at, until=3 * 3600):
        gate = eyecare.BreakGate()
        for now in range(0, until, 5):
            if gate.due(now, self.DUE, lambda: usage_at(now)):
                return now
        return None

    def test_break_starts_on_time_without_a_call(self):
        self.assertEqual(self.first_start(lambda t: None), self.DUE)

    def test_call_before_the_due_time_changes_nothing(self):
        self.assertEqual(
            self.first_start(lambda t: 'call' if t < 600 else None), self.DUE)

    def test_long_call_is_not_interrupted(self):
        end = self.DUE + 3600
        self.assertEqual(
            self.first_start(lambda t: 'call' if t < end else None), end + 10)

    def test_next_countdown_starts_clean(self):
        gate = eyecare.BreakGate()
        self.assertFalse(gate.allows(self.DUE, 'call'))
        self.assertFalse(gate.due(self.DUE + 5, self.DUE + 1205, lambda: 'call'))
        self.assertIsNone(gate.waiting)
        self.assertTrue(gate.due(self.DUE + 1205, self.DUE + 1205, lambda: None))


    def test_menu_bar_icons_ship_with_the_app(self):
        setup_py = Path(eyecare.__file__).with_name('setup.py').read_text()
        for breaks_on in (True, False):
            name = eyecare.menubar_icon_name(breaks_on)
            self.assertTrue(Path(eyecare.resource_path(name)).exists())
            self.assertIn(name, setup_py)
    def test_about_page_ships_with_the_app(self):
        setup_py = Path(eyecare.__file__).with_name('setup.py').read_text()
        self.assertTrue(Path(eyecare.resource_path('about.html')).exists())
        self.assertIn('about.html', setup_py)

if __name__ == '__main__':
    unittest.main()
