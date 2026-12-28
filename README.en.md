# ZUKU

Describe a game, try it, and share it with your own ZUKU account. You can start with an idea, an HTML game, a ZIP, or an existing ZWF2 game.

[Download](https://github.com/zukuapp/zuku-game-maker/releases/latest) · [한국어](README.md) · [Help](SUPPORT.md)

```sh
codex plugin marketplace add zukuapp/zuku-game-maker
codex plugin add zuku-game-maker@zuku
```

In a new conversation, choose ZUKU. Try “Make a 30-second meteor dodge game for touch and arrow keys. Give me a playable file first.” The example [Moon Garden](plugins/zuku-game-maker/skills/zuku-zwf/assets/index.html) works in a browser. Select a moon to flip it and its neighbors. Light all nine moons to finish a level.

The four [remote game tools](server/README.md) let you make a jump, catch or dodge game, check file names and get source, ZWF2 and web ZIP files. Save downloads within 15 minutes. Anyone with a link can download its file until expiry. Use a fictional name and keep private files local.

For a dedicated [ZUKU CLI skill](plugins/zuku-game-maker/skills/zuku-cli/SKILL.md), unzip `zuku-cli-skill.zip` under your agent’s skills directory. The installer uses Python 3.10+ and Node.js 22.15+. From this repository, run `python3 -IBS plugins/zuku-game-maker/skills/zuku-cli/scripts/cli.py setup` to verify and install version 0.4.2. Then replace `setup` with `aist demo --out starlight` for an offline example.

The ZUKU plugin is free. The additional local ZWF editing skill runs with Python 3.9+. No account is needed to check files. For an upload, decide between a draft and a public game. Confirm the account and permissions on the official ZUKU site. Keep passwords and credentials out of messages. Use device approval in a private, compatible environment or [upload the checked file](https://zuku.kr/w/upload) in your browser. Drafts send the game to ZUKU and are unsuitable for secret material.

If an upload is interrupted, check the status of the existing game before trying again. Use the [account connection page](https://zuku.kr/oauth/device) to revoke access. Revoking access leaves published games in place.

See the [privacy policy](https://zuku.kr/w/privacy), [terms](https://zuku.kr/w/terms), [license](LICENSE) and [notice](NOTICE).

## Check a ChatGPT submission

From the matching Git tag, run `python3 -IBS qa/contract/test_review.py` and `python3 -IBS qa/package.py --verify dist/ZUKU-ChatGPT-1.3.1.zip`. The second command reopens the submission ZIP and checks its contents against the checkout. Five positive cases cover all four tools. Three negative cases cover unsupported purchases, private drafts and shell access. The [live tool checks](server/README.md) and [review in ChatGPT](https://developers.openai.com/plugins/deploy/submission#testing) are separate steps.
