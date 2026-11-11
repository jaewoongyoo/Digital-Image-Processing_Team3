"""Keyboard-only development entry point; no camera or HSV windows."""
from main import main


if __name__ == '__main__':
    raise SystemExit(main(keyboard=True))
