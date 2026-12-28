# ZUKU

만들고 싶은 게임을 말해 주세요. 직접 플레이해 보고, 내 ZUKU 계정으로 올릴 수 있어요.

[플러그인 받기](https://github.com/zukuapp/zuku-game-maker/releases/latest) · [처음 사용하기](GUIDE.ko.md) · [도움말](SUPPORT.md) · [English](README.en.md)

> 밤하늘에서 떨어지는 별을 피하는 게임을 만들어 줘. 휴대폰은 한 손으로, PC는 방향키로 조작하게 해 줘. 한 판은 30초야. 일단 파일로 받아 볼게.

## 바로 해 보기

1. [달의 정원 소스](plugins/zuku-game-maker/skills/zuku-zwf/assets/index.html)를 내려받아 브라우저로 열어 보세요. 선택한 달과 상하좌우의 달이 함께 바뀝니다. 아홉 칸을 모두 보름달로 채우면 다음 밤으로 넘어갑니다.
2. 아래 방법으로 플러그인을 설치하고 “달의 정원에 움직인 횟수로 별점을 주는 규칙을 추가해 줘”라고 부탁해 보세요.
3. 새 파일로 한 판을 마치고, 다시 시작할 때 횟수가 초기화되는지 확인하세요. 마음에 들면 초안으로 저장하거나 공개할 수 있어요.

## 설치

**Codex**에서 터미널로 설치하려면 다음 두 줄을 실행하세요.

```sh
codex plugin marketplace add zukuapp/zuku-game-maker
codex plugin add zuku-game-maker@zuku
```

설치 후 새 대화에서 **ZUKU**를 선택하세요. 스킬 한 개만 쓰려면 [최신 릴리스](https://github.com/zukuapp/zuku-game-maker/releases/latest)의 `zuku-zwf-skill.zip`을 풀고 `zuku-zwf` 폴더를 에이전트의 스킬 폴더에 넣으세요. Codex 프로젝트에서는 `.agents/skills/zuku-zwf/SKILL.md`가 보여야 합니다.

**플러그인 ZIP을 지원하는 도구**에서는 릴리스의 `ZUKU-1.2.1.zip`을 선택하세요. ZIP 설치와 Python 실행 지원 여부는 사용하는 앱에서 확인하세요.

## 계정과 공개 범위

| 하고 싶은 일 | 이렇게 말해 보세요 |
| --- | --- |
| 게임 파일만 받기 | 게임을 직접 플레이할 수 있게 만들고 ZUKU용 파일로 줘. |
| 기존 게임 고치기 | 이 ZIP을 열면 배경이 비어 있어. 경로를 고쳐서 새 파일로 줘. |
| 초안 저장 | 내 ZUKU 계정에 초안만 저장해 줘. |
| 공개 | 내가 확인한 이 게임을 내 계정으로 지금 공개하고 작품 링크를 알려 줘. |

파일 제작과 검사에는 계정이 필요 없어요. 업로드할 때는 ZUKU 공식 화면에서 직접 로그인하고 계정과 요청 내용을 확인하세요. 초안도 서버에 파일이 전송됩니다. 개인 자료는 게임에 넣지 마세요. 기기 연결을 사용할 수 없으면 [바로 올리기](https://zuku.kr/w/upload)에서 검사한 파일을 선택하세요.

## 직접 파일 만들기

저장소 루트에서 Python 3.9 이상으로 실행합니다. 외부 패키지 없이 동작합니다. 폴더나 ZIP은 `index.html`과 필요한 그림, 소리, 스크립트만 담아 주세요.

```sh
SKILL=plugins/zuku-game-maker/skills/zuku-zwf
python3 -IBS "$SKILL/scripts/zwf.py" pack "$SKILL/assets/index.html" moon.zwf --title "달의 정원"
python3 -IBS "$SKILL/scripts/zwf.py" check moon.zwf
python3 -IBS "$SKILL/scripts/zwf.py" unpack moon.zwf playable
```

[패키지 형식과 문제 해결](plugins/zuku-game-maker/skills/zuku-zwf/references/jump.md) · [계정 연결과 해제](plugins/zuku-game-maker/skills/zuku-zwf/references/account.md) · [더 많은 게임 제작 스킬](https://github.com/zukuapp/zuku-agent-skills)

## 기여하기

`python3 -IBS qa/contract/test_account.py`로 계정 연결과 파일 검사 동작을 오프라인에서 확인합니다. `python3 -IBS qa/package.py dist`로 새 ZIP을 만듭니다. [Apache-2.0](LICENSE) · [표기 안내](NOTICE)
