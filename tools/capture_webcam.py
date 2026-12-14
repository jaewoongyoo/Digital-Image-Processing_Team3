"""Save camera frames before mirroring, tracking or game rendering."""
import argparse
from datetime import datetime
from math import ceil
from pathlib import Path
import time

import cv2


OUTPUT = Path(__file__).resolve().parents[1] / "captures"
WINDOW = "Hand Beat - Webcam"


def save_frame(frame):
    OUTPUT.mkdir(exist_ok=True)
    path = OUTPUT / f"webcam_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
    ok, png = cv2.imencode(".png", frame)
    if not ok:
        raise RuntimeError("PNG 변환에 실패했습니다.")
    with path.open("xb") as file:
        file.write(png.tobytes())
    print(f"저장 완료 ({frame.shape[1]}×{frame.shape[0]})  {path}")


def main():
    parser = argparse.ArgumentParser(description="웹캠에서 읽은 프레임을 PNG로 저장합니다.")
    parser.add_argument("--camera", type=int, default=0, help="웹캠 번호 (기본 0)")
    args = parser.parse_args()
    camera = cv2.VideoCapture(args.camera)
    try:
        if not camera.isOpened():
            raise RuntimeError("웹캠을 열 수 없습니다. 카메라를 사용하는 앱을 닫거나 --camera 1을 시도하세요.")
        # Request the same capture settings as the game. Keep the actual frame size.
        camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        camera.set(cv2.CAP_PROP_FPS, 30)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        print("미리보기 창에서 Space를 누르면 3초 후 촬영합니다. Esc로 종료합니다.")
        deadline = None
        saved_until = 0
        while True:
            ok, frame = camera.read()
            if not ok or frame is None:
                raise RuntimeError("웹캠에서 영상을 읽지 못했습니다.")
            now = time.monotonic()
            if deadline is not None and now >= deadline:
                save_frame(frame)
                deadline = None
                saved_until = now + 1.5

            preview = frame.copy()
            message = "SPACE: 3s timer    ESC: exit"
            if deadline is not None:
                message = f"Capture in {ceil(deadline - now)}..."
            elif now < saved_until:
                message = "Saved!"
            cv2.putText(preview, message, (12, 32), cv2.FONT_HERSHEY_SIMPLEX, .7, (0, 0, 0), 4)
            cv2.putText(preview, message, (12, 32), cv2.FONT_HERSHEY_SIMPLEX, .7, (255, 255, 255), 1)
            cv2.imshow(WINDOW, preview)
            key = cv2.waitKey(1) & 0xff
            if key == 27 or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key == 32 and deadline is None:
                deadline = time.monotonic() + 3
    finally:
        camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, cv2.error) as exc:
        raise SystemExit(str(exc)) from exc
