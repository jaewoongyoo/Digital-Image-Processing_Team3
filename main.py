"""Run Hand Beat with MediaPipe hand tracking or keyboard input."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(keyboard=False, *, keyboard_test=False):
    parser = argparse.ArgumentParser(description='Hand Beat prototype')
    if not keyboard_test:
        parser.add_argument('--keyboard', action='store_true', default=keyboard,
                            help='Use keyboard simulation instead of webcam')
        parser.add_argument('--camera', type=int, default=0, help='Webcam device index (default: 0)')
        parser.add_argument('--no-ar', action='store_true',
                            help='Show the raw camera instead of AR compositing')
        parser.add_argument('--calibrate', action='store_true',
                            help='Tap along to the demo and save a sync offset')
    parser.add_argument('--chart', type=Path, default=ROOT / 'charts/test_music.json')
    parser.add_argument('--audio-offset-ms', type=float,
                        help='Override saved calibration. Positive values delay the chart clock '
                             'relative to audio play()')
    args = parser.parse_args()

    demo_path = ROOT / 'music/demo.wav'
    profile = ROOT / '.sync-calibration.json'
    if not keyboard_test and args.calibrate:
        from interface.calibration import run_calibration

        return run_calibration(demo_path, profile)

    from game.sync_offset import load_offset
    offset = args.audio_offset_ms
    if offset is None:
        offset = load_offset(profile)
    if keyboard_test:
        from game.keyboard_session import run

        return run(args.chart, offset, demo_path)

    from game.session import run

    options = {'ar': False} if args.no_ar else {}
    return run(args.chart, args.keyboard, args.camera, offset, demo_path, **options)


if __name__ == '__main__':
    raise SystemExit(main())
