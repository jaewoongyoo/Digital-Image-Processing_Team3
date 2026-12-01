# Hand Beat

OpenCV와 MediaPipe를 활용한 웹캠 기반 비접촉식 4레인 리듬게임입니다.

별도의 입력 장치나 색상 마커 없이 사용자의 손 위치와 제스처를 인식하여 플레이할 수 있습니다. 음원 분석 기반 자동 채보 생성, 입력 싱크 보정, 양손 추적 및 실시간 게임 UI를 지원합니다.

## 관련 문서

- [자동 채보 도구 README](tools/README.md)
- [싱크 보정 README](README.sync.md)
- [팀 협업 가이드](README.collaboration.md)

## 주요 기능

### 영상처리 및 제스처 인식

- OpenCV 기반 실시간 웹캠 영상 처리
- MediaPipe 기반 손 관절 및 랜드마크 추적
- 왼손과 오른손의 독립적인 추적
- 손 위치 및 형태 기반 제스처 인식
- 양손 동시 입력 지원
- 손 추적 위치 및 관절 시각화

### 게임 시스템

- 4레인 기반 TAP / HOLD 노트
- PERFECT / GOOD / MISS 타이밍 판정
- 점수, 콤보 및 최대 콤보 집계
- 서로 다른 레인의 동시 TAP 및 HOLD 지원
- HOLD 중 일시적인 추적 누락 허용
- 카운트다운, 결과 화면 및 재시작 기능
- 키보드 기반 플레이 및 테스트 모드

### 게임 UI

- 레인별 판정 패드
- TAP / HOLD 노트의 차별화된 디자인
- 타격 및 HOLD 유지에 따른 실시간 발광 효과
- 웹캠 영상과 게임 화면 합성
- 양손 추적 위치 표시
- 게임 창 크기 조절

### 자동 채보 생성

- WAV / MP3 음원 분석
- 주파수 대역별 스펙트럼 변화 기반 Onset 검출
- 자기상관 기반 BPM 추정 및 신뢰도 평가
- 박자 그리드 기반 노트 타이밍 보정
- Easy / Normal / Hard 난이도 지원
- 음원 특징 기반 노트 밀도 및 레인 배치
- 선택적 HOLD 노트 생성
- JSON 채보 및 분석 진단 데이터 출력

### 싱크 보정

- 키보드 입력 기반 오디오 싱크 캘리브레이션
- 측정된 보정값의 로컬 저장 및 자동 적용
- 실행 인자를 통한 수동 오프셋 설정

## 개발 환경

Python 3.12 64bit 환경을 권장합니다.

| 라이브러리 | 사용 목적 | 요구 버전 |
| --- | --- | --- |
| NumPy | 배열 연산 및 신호처리 | >=1.26, <2 |
| OpenCV Contrib | 영상처리 및 UI 렌더링 | >=4.8, <4.12 |
| MediaPipe | 손 관절 및 제스처 추적 | 0.10.21 |
| Pygame | 음원 재생 및 키보드 입력 | >=2.5, <3 |

MediaPipe의 기존 Hands API와 호환성을 유지하기 위해 관련 패키지 버전을 제한하고 있습니다.

Python 최신 버전에서는 일부 의존성의 설치가 실패할 수 있으므로 Python 3.12 환경에서 실행하는 것을 권장합니다.

## 설치 및 실행

Windows PowerShell 기준으로 프로젝트 루트에서 실행합니다.

### 가상환경 생성

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\Activate.ps1
```

PowerShell 실행 정책으로 가상환경 활성화가 제한되는 경우 현재 터미널에 한하여 실행 정책을 변경할 수 있습니다.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### 의존성 설치

```powershell
python -m pip install -r requirements.txt
```

사전 빌드된 패키지만 설치하려면 다음 명령어를 사용합니다.

```powershell
python -m pip install --only-binary=:all: -r requirements.txt
```

### 게임 실행

```powershell
# 웹캠 모드
python main.py

# 키보드 모드
python main.py --keyboard

# 다른 카메라 사용
python main.py --camera 1

# 특정 채보 실행
python main.py --chart charts/auto_v3_quatre.json

# 특정 채보를 키보드 모드로 실행
python main.py --keyboard --chart charts/auto_v3_quatre.json
```

기본 채보는 `charts/test_music.json`이며, 테스트 음원인 `assets/demo.wav`는 첫 실행 시 자동으로 생성됩니다.

## 조작 방법

### 공통 조작

| 입력 | 동작 |
| --- | --- |
| SPACE | 3초 카운트다운 후 게임 시작 |
| R | 게임 초기화 및 재시작 대기 |
| ESC | 게임 종료 |

### 키보드 모드

| 입력 | 동작 |
| --- | --- |
| D | 0번 레인 |
| F | 1번 레인 |
| J | 2번 레인 |
| K | 3번 레인 |
| 키 유지 | HOLD 노트 처리 |

키보드 플레이 시 별도의 Keyboard input 창을 클릭하여 입력 포커스를 설정합니다.

### 웹캠 모드

웹캠 영상은 좌우 반전하여 표시되며, 화면을 4개의 레인으로 분할합니다.

MediaPipe를 이용해 양손의 중심 위치와 형태를 추적하고, 각 손이 위치한 레인에 제스처 입력을 전달합니다.

현재 통합 버전에서는 다음과 같은 임시 제스처 판정 방식을 사용합니다.

| 동작 | 판정 |
| --- | --- |
| 손을 펼친 상태에서 주먹 쥐기 | TAP |
| 주먹을 쥔 상태 유지 | HOLD |

손의 중심이 화면상의 판정선에 직접 닿을 필요는 없습니다. 해당 레인에서 노트의 타이밍에 맞추어 제스처를 수행하면 됩니다.

내려치기 기반 TAP 판정과 개선된 손 모양 인식 알고리즘은 별도로 개발 중이며, 추후 통합될 예정입니다.

## 영상처리 및 화면 설정

| 항목 | 설정값 |
| --- | --- |
| 내부 영상처리 해상도 | 640 × 480 |
| 기본 게임 창 크기 | 960 × 720 |
| 화면 비율 | 4:3 |
| 레인 수 | 4 |
| 레인 너비 | 160px |
| 노트 판정선 위치 | Y=425 |
| 최대 추적 손 개수 | 2 |
| HOLD 유지 허용 공백 | 약 0.2초 |

화면 표시 크기 및 주요 좌표 설정은 `settings.py`에서 관리합니다.

현재 판정선은 노트의 타이밍을 표시하는 시각적 기준으로 사용되며, 손의 Y축 위치를 직접적인 타격 조건으로 사용하지 않습니다.

안정적인 손 추적을 위해 다음 환경을 권장합니다.

- 사용자의 양손이 카메라 화면 안에 들어오는 환경
- 일정한 조명과 충분한 밝기
- 손의 형태를 명확히 구분할 수 있는 카메라 배치
- 과도한 움직임이나 가림 현상이 적은 환경

## 자동 채보 생성

음원 파일을 분석하여 Hand Beat에서 사용할 수 있는 JSON 채보를 생성합니다.

```powershell
python tools/auto_chart.py "assets/Quatre sur le sol.mp3" -o charts/custom.json --difficulty normal
```

HOLD 노트를 포함하여 생성할 수도 있습니다.

```powershell
python tools/auto_chart.py "assets/Quatre sur le sol.mp3" -o charts/custom_hold.json --difficulty hard --enable-hold
```

분석 진단 데이터를 함께 출력하려면 다음과 같이 실행합니다.

```powershell
python tools/auto_chart.py "assets/Quatre sur le sol.mp3" -o charts/custom_debug.json --difficulty normal --diagnostics tools/diagnostics/custom.json
```

### 난이도 설정

| 난이도 | 기본 최소 노트 간격 | 목표 분당 노트 수 |
| --- | ---: | ---: |
| Easy | 0.360초 | 75 |
| Normal | 0.250초 | 141 |
| Hard | 0.135초 | 228 |

실제 생성되는 노트 수는 음원의 리듬, 타격 강도 및 분석 결과에 따라 달라집니다.

세부 분석 알고리즘 및 옵션은 [자동 채보 도구 README](tools/README.md)를 참고합니다.

## 싱크 보정

다음 명령어를 실행하여 입력 싱크를 보정할 수 있습니다.

```powershell
python main.py --calibrate
```

120 BPM 테스트 음원의 박자에 맞추어 SPACE를 입력하면 측정된 시간 차이를 기반으로 보정값을 계산합니다.

측정 결과는 `.sync-calibration.json`에 저장되며, 이후 게임 실행 시 자동 적용됩니다.

수동 보정값을 지정할 수도 있습니다.

```powershell
python main.py --audio-offset-ms 65
```

양수는 채보 시계를 늦추며, 음수는 채보 시계를 앞당깁니다.

현재 싱크 보정은 키보드 입력을 기준으로 측정하므로 웹캠 영상처리 및 제스처 인식 지연은 별도로 고려해야 합니다.

자세한 내용은 [싱크 보정 README](README.sync.md)를 참고합니다.

## 채보 데이터 구조

채보는 JSON 형식으로 관리합니다.

```json
{
  "title": "Example Song",
  "audio": "../assets/song.mp3",
  "notes": [
    {
      "id": 1,
      "type": "tap",
      "lane": 0,
      "time": 2.0
    },
    {
      "id": 2,
      "type": "hold",
      "lane": 1,
      "time": 4.0,
      "duration": 2.0
    }
  ]
}
```

| 필드 | 설명 |
| --- | --- |
| title | 음원 제목 |
| audio | 음원 파일 경로 |
| id | 노트 고유 식별자 |
| type | tap 또는 hold |
| lane | 레인 번호, 0~3 |
| time | 음악 시작 기준 타격 시각(초) |
| duration | HOLD 유지 시간(초) |

음원 경로는 채보 파일이 위치한 폴더를 기준으로 설정합니다.

서로 다른 레인의 동시 노트를 지원하지만, 같은 레인의 노트는 서로 겹칠 수 없습니다. 웹캠 플레이에서는 사용자가 양손으로 처리할 수 있는 범위 내에서 채보를 구성해야 합니다.

## 프로젝트 구조

```text
Hand Beat/
├── main.py
├── settings.py
├── requirements.txt
├── assets/
├── charts/
├── vision/
│   ├── webcam.py
│   ├── hand_tracker.py
│   └── image_processing.py
├── gesture/
│   ├── gesture_detector.py
│   └── judgement.py
├── game/
│   ├── session.py
│   ├── game_manager.py
│   ├── note_manager.py
│   └── sync_offset.py
├── interface/
│   ├── game_ui.py
│   ├── keyboard_input.py
│   ├── audio_manager.py
│   └── calibration.py
├── tools/
│   ├── auto_chart.py
│   ├── beat_timing.py
│   └── diagnostics/
├── tests/
│   ├── test_core.py
│   └── test_auto_chart.py
├── test_cam.py
└── test_hand_shape.py
```

### 모듈별 역할

| 모듈 | 역할 |
| --- | --- |
| vision | 웹캠 입력, 영상처리 및 손 추적 |
| gesture | 제스처 관련 로직 및 타이밍 판정 |
| game | 게임 상태, 채보 관리, 점수 및 콤보 처리 |
| interface | 게임 UI, 오디오, 키보드 입력 및 싱크 보정 |
| tools | 음원 분석 및 자동 채보 생성 |
| tests | 핵심 로직 및 자동 채보 테스트 |
| settings.py | 공통 화면 설정 |

현재 통합 버전의 실제 손 제스처 입력 처리는 `game/session.py`에 구현되어 있습니다. 향후 제스처 판정 모듈과 게임 엔진 간의 인터페이스를 분리할 예정입니다.

## 테스트

```powershell
python -m unittest discover -s tests -v
```

주요 테스트 대상은 다음과 같습니다.

- 타이밍 판정 경계값
- TAP 중복 판정 방지
- HOLD 성공 및 실패 처리
- 다중 HOLD 독립 판정
- 채보 유효성 검증
- 자동 채보 생성
- BPM 및 박자 분석

`test_cam.py`와 `test_hand_shape.py`는 제스처 인식 개발을 위한 독립 실험 스크립트입니다.

`test_cam.py`는 이전 단일 좌표 기반 인터페이스를 사용하므로 현재 웹캠 모듈과의 호환성 수정이 필요합니다.

실제 웹캠 인식률, 입력 지연 및 플레이 안정성은 별도로 검증해야 합니다.

## 브랜치 구성

| 브랜치 | 역할 |
| --- | --- |
| main | 기본 프로젝트 및 통합 대상 |
| add-func | 자동 채보 및 싱크 보정 기능 |
| add-HandMotion | 손 추적 및 제스처 인식 개발 |
| feature/down_board | 게임 UI 개발 |
| feature/motion-integration | 자동 채보, 최신 UI 및 손 인식 기능 통합 |

## 향후 개발 계획

- [ ] 내려치기 기반 TAP 제스처 적용
- [ ] 손 모양 인식 안정성 개선
- [ ] 제스처 입력 인터페이스 표준화
- [ ] 양손 입력 및 HOLD 안정성 검증
- [ ] 게임 세션 통합 테스트 보강
- [ ] 추가 영상처리 기반 게임 기능 개발
- [ ] 사용자 환경별 인식률 및 입력 지연 측정
- [ ] 자동 채보 알고리즘 개선

## 현재 제한사항

- 손의 가림, 카메라 각도 및 조명에 따라 인식률이 달라질 수 있습니다.
- 현재 제스처 판정 방식은 개발 중인 임시 구현입니다.
- 자동 채보는 단일 BPM을 기준으로 분석하며, 곡의 구간별 템포 변화에 대한 완전한 대응은 지원하지 않습니다.
- 장시간 음원 재생 중 발생하는 오디오 드리프트 자동 보정은 구현되지 않았습니다.
- 키보드 기반 싱크 보정에는 웹캠 추적 지연이 포함되지 않습니다.

## 협업 및 개발 규칙

- 기능별 브랜치에서 독립적으로 작업합니다.
- 변경 목적에 따라 커밋을 구분합니다.
- 기존 기능에 대한 호환성을 확인한 뒤 브랜치를 통합합니다.
- 가상환경, 캐시, 로컬 싱크 보정값 및 자동 생성 음원은 커밋하지 않습니다.
- 외부 음원은 사용 및 공유가 허용된 라이선스를 확인한 뒤 사용합니다.

자세한 협업 방식은 [팀 협업 가이드](README.collaboration.md)를 참고합니다.
