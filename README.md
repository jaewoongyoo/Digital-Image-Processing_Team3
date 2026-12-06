# Hand Beat

OpenCV와 MediaPipe로 웹캠에서 최대 두 손을 추적하는 4레인 리듬게임입니다. 편 손바닥을 내려쳐 단타(**HIT**)를 맞히고, 같은 손으로 주먹을 유지해 롱노트(**HOLD**)를 완료합니다.

## 주요 기능

- MediaPipe 손 관절 추적과 주먹 인식
- 메인 게임 AR: 인물 분리 + 네온 무대 배경 + 관절을 따라 움직이는 가상 장갑
- TAP/HOLD/CHORD 판정과 PERFECT·GOOD·MISS, 점수·콤보 표시
- WAV·MP3 자동 채보 생성, 로컬 음원 재생, 싱크 보정값 저장
- 카운트다운, 결과 화면, 재시작 및 키보드 테스트 모드
- 첫 실행 시 생성되는 20초 길이의 120 BPM 테스트 음원

## 요구사항 및 권장 환경

- **Python 3.12 권장**: Python 3.14 환경에서 pygame 설치 실패가 발생했으므로 팀 개발 환경은 3.12로 맞춥니다.
- Windows PowerShell 기준으로 아래 설치 명령을 안내합니다.
- 패키지: NumPy, opencv-contrib-python, MediaPipe, pygame (`requirements.txt` 참고)
- 화면 출력이 가능한 데스크톱 환경과 오디오 출력 장치가 필요합니다.
- 웹캠 모드에는 웹캠이 필요합니다. 키보드 모드는 웹캠 없이 실행할 수 있습니다.

## 설치 및 실행

Python 3.12를 설치한 뒤 프로젝트 루트에서 실행합니다.

```powershell
# 가상환경 생성 및 활성화
py -3.12 -m venv .venv312
.\.venv312\Scripts\Activate.ps1

# 패키지 설치
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 키보드로 먼저 테스트
python main.py --keyboard
# 또는 python keyboard_main.py

# 웹캠으로 플레이
python main.py

# AR 없이 원본 캠으로 비교 플레이
python main.py --no-ar
```

실행 후 타이틀에서 `SPACE`로 진행하고, 방향키로 곡과 난이도를 고른 뒤
`SPACE` 또는 `Enter`로 확정합니다. 카메라에서는 손을 좌우로 움직여 선택하고
편 손에서 주먹으로 바꿔 유지하면 확정합니다. 곡 선택이 끝나면 3초 카운트다운과
`START` 표시 후 네온 원근 트랙으로 플레이합니다.

`python main.py --keyboard`와 `python keyboard_main.py`는 같은 네온 화면을
사용합니다. `python test.py`는 카메라 없이 단일 Pygame 창에서 실행하는
별도의 간단한 키보드 테스트 화면입니다.

`py -3.12`에서 런타임을 찾지 못하면 Python 3.12를 먼저 설치해야 합니다. VS Code의 Python 인터프리터는 `.venv312\Scripts\python.exe`로 선택합니다.

### MediaPipe가 존재하는 파일을 찾지 못할 때

Windows에서 가상환경의 전체 경로에 한글 등 비ASCII 문자가 있으면 MediaPipe
0.10.21이 `hand_landmark_tracking_cpu.binarypb` 파일이 있어도
`The path does not exist` 오류를 낼 수 있습니다.
([관련 MediaPipe 이슈](https://github.com/google-ai-edge/mediapipe/issues/4364))
프로젝트를 옮기거나 패키지 내부를 수정할 필요 없이 **가상환경을 영문 경로에 생성**합니다.
아래 경로는 Windows 사용자 이름도 영문일 때 사용할 수 있습니다. 사용자 이름에도
한글이 있다면 전체 경로가 ASCII인 다른 쓰기 가능한 폴더를 지정합니다.

프로젝트 루트에서 실행합니다.

```powershell
$handBeatEnv = "$env:USERPROFILE\.venvs\handbeat312"
py -3.12 -m venv $handBeatEnv
& "$handBeatEnv\Scripts\python.exe" -m pip install -r requirements.txt
& "$handBeatEnv\Scripts\python.exe" main.py
```

VS Code에서도 해당 외부 환경의 `Scripts\python.exe`를 인터프리터로 선택합니다.
기존 프로젝트 내부 `.venv312`를 활성화한 채 `python main.py`를 실행하면
여전히 이전 환경을 사용하므로, 위처럼 실행 파일의 전체 경로를 지정합니다.

### AR 게임과 원본 손동작 테스트

메인 `main.py`는 기본적으로 MediaPipe Selfie Segmentation으로 인물 전경을
분리하고 네온 무대와 합성합니다. 상체가 카메라 안에 잡히도록 앉아 플레이합니다.
몸의 아래쪽은 무대에 자연스럽게 페이드되며, 추적된 실제 손 영역을 가린 뒤
같은 관절 좌표에 네온 장갑을 그립니다. 판정 좌표와 제스처 로직은 바꾸지 않습니다.

```powershell
$handBeatPython = "$env:USERPROFILE\.venvs\handbeat312\Scripts\python.exe"
& $handBeatPython main.py                         # AR 게임
& $handBeatPython main.py --no-ar                 # 원본 캠 게임
& $handBeatPython -m tools.preview_gestures       # 원본 캠 + 관절 + 입력 확인
```

테스트용 `tools.preview_gestures`는 AR 모델을 초기화하지 않고 기존 원본 영상과
관절 표시를 유지합니다. 기존 `requirements.txt`의 MediaPipe 0.10.21에 분리 모델이
포함돼 있어 추가 패키지나 배경 이미지 다운로드는 필요하지 않습니다.
AR 초기화/추론 오류가 발생하면 터미널에 이유를 표시하고 원본 캠으로 돌아갑니다.
키보드 전용 모드에서는 카메라와 AR 모델을 사용하지 않습니다.

머리카락·빠른 움직임·손 가림·배경과 비슷한 옷 색에 따라 분리 경계가 흔들릴 수
있으며, 손 추적이 사라지면 가상 손도 숨깁니다. 완전한 전신 포즈 추정이나 정확한
허리선 검출은 하지 않습니다. 성능/인식 비교는 `--no-ar`로 확인합니다.

PowerShell에서 가상환경 활성화가 차단되면 현재 터미널에 한해 아래 명령을 실행한 뒤 다시 활성화합니다.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## 조작 방법

| 입력 | 동작 |
| --- | --- |
| `SPACE` | 3초 카운트다운 후 시작 |
| `D` / `F` / `J` / `K` | 왼쪽부터 4개 레인 타격 |
| 키를 계속 누르기 | 키보드 모드에서 HOLD 유지 |
| HOLD 키를 누른 채 다른 레인의 키 누르기 | HOLD를 유지하면서 단타 타격 |
| 연결된 두 레인의 키를 함께 누르기 | 키보드 CHORD 타격 |
| `R` | 초기화 후 시작 대기 |
| `ESC` | 종료 |

키보드 플레이 시 별도의 **Keyboard input** 창을 클릭해 포커스를 둡니다. 카메라가 정상 작동할 때는 손동작으로 노트를 판정합니다. 게임 화면에서도 시작·초기화·종료 키를 사용할 수 있습니다.

- **HIT**는 편 손을 준비선(y=345) 위로 올린 뒤 청록색 `TAP INPUT` 선(y=365)까지만 내립니다. 손이 아래 패드(y=425)에 닿을 필요는 없습니다. **노트가 아래 패드에 도착할 때 손은 위쪽 청록선을 통과**하도록 맞춥니다. 중지 뿌리 관절(MediaPipe 랜드마크 9번)이 입력선을 통과하고 최근 120ms 내 내려치기 속도가 240px/s 이상이면 단타 입력으로 처리합니다. 연속 관측 간격은 최대 150ms이며, 그 안의 짧은 검출 누락은 준비 상태를 유지합니다.
- **HOLD**는 롱노트가 패드에 닿을 때 해당 레인의 HOLD 영역에서 주먹을 쥡니다. 시작한 손을 같은 레인에서 노트 끝까지 유지하면 점수가 올라갑니다. 유지하는 동안 반대편 손으로 다른 레인의 단타를 맞힐 수 있습니다.
- **CHORD**는 연결선으로 묶인 보라색 노트 두 개를 서로 다른 두 손의 HIT로 맞힙니다. 웹캠 손 입력은 두 타격 간격 160ms, 키보드는 100ms까지 허용하며 한 콤보와 함께 PERFECT 600점 또는 GOOD 200점을 받습니다.
- **손 입력 판정 여유:** 웹캠을 사용하는 세션에서는 손 입력의 GOOD 범위를 기존 ±200ms에서 **±300ms**로 늘립니다. 늦은 입력을 받기 위해 MISS 확정도 100ms 늦추며, 조금 빠른 입력에도 같은 여유를 적용합니다. PERFECT는 ±100ms를 유지합니다. 키보드 입력은 웹캠 모드에서도 기존 ±200ms만 인정하며, 키보드 전용 세션의 MISS 확정 시점도 그대로입니다. 잘못된 레인/노트 종류, 같은 손의 CHORD, HOLD 중 손 교체는 여전히 인정하지 않습니다.
- 손 옆의 `Left`/`Right`, `OPEN`/`FIST`, 레인 번호로 인식 상태를 확인할 수 있습니다. 노트 판정에 성공하면 해당 패드가 빛납니다.

카메라를 열거나 프레임을 읽지 못하면 화면에 `Camera unavailable`이 표시되며 키보드로 플레이할 수 있습니다.

## 사용 권장사항

- 카메라는 사용자 정면에 두고 손가락이 잘 보이도록 조명을 조절합니다.
- 게임 창은 기본 960×720으로 표시되며 창 크기를 조절할 수 있습니다. 화면 비율은 4:3을 유지합니다.
- 판정 바는 레인별로 분리된 4개의 둥근 패드로 표시됩니다.
- 처리 좌표는 640×480 기준이며, HIT 준비선은 y=345, 실제 TAP 입력선은 y=365, 시각적 노트 도착 패드는 y=425, HOLD 영역은 y=350~479입니다. `settings.py`의 `TAP_INPUT_Y`, `HAND_TIMING_GRACE`, `HAND_CHORD_WINDOW`에서 손 입력 위치와 여유를 조정할 수 있습니다.
- HOLD 중 시작한 손의 검출 누락은 최대 약 0.2초까지 허용합니다. 해당 손이 검출된 상태에서 펴거나 영역을 벗어나면 HOLD는 실패합니다.
- 손 모양은 팀원의 `test_hand_shape.py`(`26d912e`)를 바탕으로 안정화합니다. 주먹 진입은 60ms, 펴짐은 100ms 확인하므로 동작 반영에 해당 지연과 프레임 간격이 더해질 수 있습니다. 빠르게 내려치는 중에는 새 FIST 진입을 막고, 이미 유지 중인 주먹에는 완화된 유지 기준을 적용합니다. 가능하면 3D 월드 관절을 사용해 손을 눕힐 때의 투영 영향을 줄입니다.
- 화면의 Left/Right는 처음 감지한 좌우 분류에서 시작하는 **안정화된 손 식별 슬롯**입니다. 이후 짧은 이동 경로를 연결하므로 순간적인 좌우 오분류가 바로 손 교체로 처리되지 않습니다. 손이 겹쳐 구분이 애매하면 관측을 잠시 보류하고, 200ms 넘게 사라지면 새로 식별합니다. 완전한 가림이나 급격한 교차까지 항상 동일 손을 보장하지는 않습니다.
- 실제 웹캠 인식률, FPS, 오디오 지연은 장치별 확인이 필요합니다. 장시간 오디오 드리프트 자동 보정은 아직 구현하지 않았습니다.

```powershell
# 다른 카메라 사용
python main.py --camera 1

# 차트 시계를 음원 재생 호출보다 100ms 늦춤
python main.py --audio-offset-ms 100

# 다른 채보 사용
python main.py --chart charts/my_song.json
```

## 싱크 보정

```powershell
python main.py --calibrate
```

`Space`로 120 BPM 데모를 시작합니다. 처음 네 박을 들은 뒤 소리에 맞춰 `Space`를 누릅니다. 결과에서 `Enter`를 누르면 보정값이 `.sync-calibration.json`에 저장됩니다. `R`은 다시 측정하고 `Esc`는 보정 창을 닫습니다.

다음 실행부터 저장값을 적용합니다. `--audio-offset-ms 0`처럼 명시적으로 값을 주면 해당 실행에 그 값을 적용합니다. 보정은 소리를 듣고 키보드를 누르는 시차를 측정하므로 웹캠 인식 지연은 별도로 확인합니다.

## 음원 및 채보

기본 채보는 `charts/test_music.json`이며, 테스트 음원 `music/demo.wav`는 첫 실행 시 자동 생성됩니다. 다른 MP3/WAV 파일을 사용하려면 채보의 `audio`와 `notes`를 수정합니다. 음원 경로는 **채보 파일이 있는 폴더 기준**입니다.

```json
{
  "title": "My Song",
  "audio": "../music/my_song.wav",
  "notes": [
    {"id": 1, "type": "tap", "lane": 0, "time": 2.0},
    {"id": 2, "type": "hold", "lane": 1, "time": 4.0, "duration": 2.0},
    {"id": 3, "type": "chord", "lanes": [0, 3], "time": 7.0}
  ]
}
```

`lane`은 왼쪽부터 0~3, `time`은 음악 시작 기준 타격 시각(초), `duration`은 HOLD 길이(초)입니다. 동시 타격은 `type: "chord"`에 서로 다른 두 레인을 `lanes`로 지정합니다. 각 노트의 ID는 고유해야 합니다. HOLD 구간에는 다른 레인의 단타를 함께 배치할 수 있습니다. CHORD와 추가 HOLD는 HOLD 구간 밖에 배치합니다. 외부 음원은 사용·공유 가능한 라이선스를 확인합니다.

### 자동 채보 만들기

프로젝트 루트에서 아래 예시의 음원 경로를 사용할 WAV 또는 MP3로 바꿔 실행합니다.

```powershell
python -m tools.auto_chart "music/my_song.wav" --output charts/my_song_auto.json --difficulty normal
python main.py --chart charts/my_song_auto.json
```

난이도는 `easy`, `normal`, `hard` 중에서 고릅니다. 기본 출력은 TAP 채보이며 `--enable-hold`를 추가하면 조건에 맞는 지속음을 HOLD로 배치합니다. CHORD는 위 JSON 예시처럼 채보에 직접 추가합니다. 생성할 채보 경로에는 새 파일명을 사용합니다.

## 프로젝트 구조

```text
main.py         전체 실행 및 모듈 연결
vision/         웹캠 영상처리와 손 추적
gesture/       TAP 검출과 타이밍 판정
game/          채보 로드, 노트 상태, 점수·콤보
interface/     음원 재생과 화면 출력
charts/        JSON 채보
tests/         핵심 로직 테스트
tools/         웹캠 손동작 미리보기와 자동 채보 생성
```

## 테스트 및 협업

```powershell
python -m unittest discover -s tests -v
```

테스트는 노트 판정, 손 추적 누락, 자동 채보 생성과 싱크 보정값 적용을 확인합니다. 웹캠과 오디오의 실제 동작은 별도로 확인해야 합니다.

손동작을 웹캠으로 직접 확인하려면 프로젝트 루트에서 아래 명령을 실행합니다. 게임과 같은 손동작 판정기로 좌우 손, HIT·HOLD 상태와 레인을 표시합니다. `Esc`를 누르면 종료됩니다.

```powershell
python -m tools.preview_gestures
```

기능별 브랜치에서 작업하고, 변경사항을 확인한 뒤 `main`에 병합합니다. 가상환경 폴더와 자동 생성 음원은 `.gitignore`에 따라 커밋하지 않습니다.
