from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from game.sync_offset import calculate_offset, record_tap, save_offset
from main import main


class SyncOffsetTests(unittest.TestCase):
    def test_offset_is_applied_unless_explicitly_overridden(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            profile = root / '.sync-calibration.json'
            with patch('main.ROOT', root), patch('game.session.run', return_value=0) as run:
                with patch('sys.argv', ['main.py']):
                    self.assertEqual(main(), 0)
                run.assert_called_once_with(
                    root / 'charts/test_music.json', False, 0, 0.0, root / 'assets/demo.wav',
                )

                samples = {}
                for beat in range(4, 16):
                    record_tap(samples, beat * 0.5 + 0.065)
                save_offset(profile, calculate_offset(samples))

                for args, expected in (([], 65.0), (['--audio-offset-ms', '0'], 0.0)):
                    with self.subTest(args=args), patch('sys.argv', ['main.py', '--keyboard', *args]):
                        run.reset_mock()
                        self.assertEqual(main(), 0)
                        run.assert_called_once_with(
                            root / 'charts/test_music.json', True, 0, expected, root / 'assets/demo.wav',
                        )

    def test_calibrate_routes_to_keyboard_sync_tool(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with patch('main.ROOT', root), patch('sys.argv', ['main.py', '--calibrate']), \
                 patch('interface.calibration.run_calibration', return_value=0) as calibrate, \
                 patch('game.session.run') as run:
                self.assertEqual(main(), 0)
            calibrate.assert_called_once_with(root / 'assets/demo.wav', root / '.sync-calibration.json')
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
