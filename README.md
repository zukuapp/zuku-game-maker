# ZUKU

별을 모으거나 장애물을 피하는 게임을 만들어 보세요. 바로 해 볼 파일과 직접 고칠 수 있는 소스를 받을 수 있어요.

[플러그인 받기](https://github.com/zukuapp/zuku-game-maker/releases/latest) · [처음 사용하기](GUIDE.ko.md) · [도움말](SUPPORT.md) · [English](README.en.md)

> 별빛 산책이라는 게임을 만들어 줘. 화면을 눌러 두 줄을 오가며 별을 세 개 받으면 성공이야. 천천히 시작하고 싶어. 수정할 소스와 검사한 ZUKU용 파일을 줘.

## 어떤 파일을 받으면 될까요?

| 하고 싶은 일 | 필요한 파일 |
| --- | --- |
| 채팅에서 게임 만들기 | [ZUKU 플러그인](https://github.com/zukuapp/zuku-game-maker/releases/latest) · 아래 설치 안내 참고 |
| 내 컴퓨터에서 직접 개발하기 | [ZUKU CLI 스킬](plugins/zuku-game-maker/skills/zuku-cli/SKILL.md) · `zuku-cli-skill.zip` |
| 기존 HTML·ZIP·ZWF2 고치기 | [파일 편집과 변환 스킬](plugins/zuku-game-maker/skills/zuku-zwf/SKILL.md) · `zuku-zwf-skill.zip` |
| 설치 전에 한 판 해 보기 | [달빛 언덕 웹 ZIP](https://github.com/zukuapp/zuku-game-maker/releases/download/v1.3.1/sky-jump.zip) · 압축을 풀고 `index.html` 열기 |

채팅에서 바로 만드는 게임은 점프, 별 받기, 장애물 피하기 세 가지입니다. 속도·목표·색상·언어를 바꿀 수 있어요. [원격 도구 4개](server/README.md)는 로그인 없이 작동합니다. 다운로드 링크를 가진 사람은 누구나 파일을 받을 수 있고 생성 후 15분이 지나면 만료됩니다. 내 컴퓨터에 저장한 파일은 계속 사용할 수 있어요.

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

설치 후 새 대화에서 **ZUKU**를 선택하세요. CLI 스킬만 쓸 때는 [최신 릴리스](https://github.com/zukuapp/zuku-game-maker/releases/latest)에서 `zuku-cli-skill.zip`을 받아 압축을 푸세요. 프로젝트의 `.agents/skills/zuku-cli/SKILL.md`가 보이도록 폴더를 복사하고 새 대화에서 `$zuku-cli`로 시작하세요.

일반 플러그인 ZIP을 지원하는 앱에는 `ZUKU-1.3.1.zip`을 사용하세요. `ZUKU-ChatGPT-1.3.1.zip`은 OpenAI 제출용입니다. 두 파일에 같은 원격 도구와 스킬이 들어 있습니다. GitHub 공개와 ChatGPT 디렉터리 등재는 별도 절차입니다.

## ZUKU CLI로 시작하기

Python 3.10 이상과 Node.js 22.15 이상이 설치된 컴퓨터에서 저장소 루트를 열고 실행하세요. 처음 한 번 공식 CLI 0.4.2를 내려받아 확인합니다. 전역 설치는 필요 없어요.

```sh
CLI=plugins/zuku-game-maker/skills/zuku-cli/scripts/cli.py
python3 -IBS "$CLI" setup
python3 -IBS "$CLI" create lantern
python3 -IBS "$CLI" validate lantern
python3 -IBS "$CLI" package lantern --format zwf
python3 -IBS "$CLI" validate lantern/dist/lantern-0.1.0.zwf
```

[계정 없이 AIST 게임 만들어 보기](plugins/zuku-game-maker/skills/zuku-cli/references/commands.md) · [초안과 공개 구분하기](plugins/zuku-game-maker/skills/zuku-cli/references/publishing.md)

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

### ChatGPT 제출 파일 검사

제출할 버전을 체크아웃하고 아래 두 명령으로 확인하세요. 파일 이름은 대상 버전에 맞춥니다.

```sh
python3 -IBS qa/contract/test_review.py
python3 -IBS qa/package.py --verify dist/ZUKU-ChatGPT-1.3.1.zip
```

이 검사는 ZIP 안에 있는 실제 `plugin.json`과 `mcp.json`을 읽습니다. 운영 서버 한 곳에 연결되는지, 정상 사례 5개와 거절 사례 3개가 올바른 위치에 있는지, 네 도구를 모두 다루는지 확인합니다. 원격 동작은 [실제 서버 테스트](server/README.md)로 따로 확인하세요. [OpenAI 심사 안내](https://developers.openai.com/plugins/deploy/submission#testing)에 따라 사례를 바꿀 때는 새 ZIP을 올려 주세요.
