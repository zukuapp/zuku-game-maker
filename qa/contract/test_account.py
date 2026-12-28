"""Offline protocol checks. Run with python3 -IBS qa/contract/test_account.py."""
from collections import deque
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugins" / "zuku-game-maker" / "skills" / "zuku-zwf" / "scripts"))
import account
import publish
import zwf

# Synthetic credentials only. Never include wire values in diagnostics.
DEVICE = "zuku_od_" + "d" * 64
ACCESS, REFRESH = "zuku_oa_" + "a" * 64, "zuku_or_" + "b" * 64
NEXT_ACCESS, NEXT_REFRESH = "zuku_oa_" + "c" * 64, "zuku_or_" + "e" * 64
SECRETS = (DEVICE, ACCESS, REFRESH, NEXT_ACCESS, NEXT_REFRESH, "synthetic-private-note")
CLIENT = "zuku-game-maker"
SCOPE = "games:upload games:create games:publish"
CODE = "19AD-3F8E-9012"
VERIFY = "https://zuku.kr/oauth/device"
USER = "usr_123"
CONTENT = "cnt_" + "7" * 32
UPLOAD = "/uploads/2026-12/fixture_1.zwf"
STAMP = "2026-12-28T12:00:00+09:00"
AUTH = "/oauth/device/authorization"
TOKEN = "/oauth/token"
ME = "/oauth/me"
QUOTA = "/oauth/deploy-quota"
PUBLISH = "/contents/" + CONTENT + "/publish"
MISSING = (404, {"success": False, "error": {"code": "CONTENT_NOT_FOUND"}})


def device(**extra):
    return dict(dict(device_code=DEVICE, user_code=CODE, verification_uri=VERIFY,
                     verification_uri_complete=VERIFY + "?user_code=" + CODE,
                     interval=5, expires_in=600), **extra)


def tokens(**extra):
    return dict(dict(token_type="Bearer", scope=SCOPE, access_token=ACCESS,
                     refresh_token=REFRESH, expires_in=900), **extra)


def profile(**extra):
    return dict(dict(client_id=CLIENT, scopes=SCOPE.split(), expires_at="2026-12-28T18:00:00Z",
                     user={"id": USER, "handle": "초록별"}, private=SECRETS[-1]), **extra)


def quota(**extra):
    return dict(dict(limit=3, used=1, pending=1, remaining=1, reset_at=STAMP,
                     window_seconds=21600, retry_after=0), **extra)


def ok(data, status=200):
    return status, {"success": True, "data": data, "private": SECRETS[-1]}


def package(label):
    return zwf.encode({"index.html": b'<!doctype html><script src="game.js"></script>',
                       "game.js": b"document.title = 'game';",
                       "data.bin": bytes(range(256))}, "index.html", label)


class Clock:
    def __init__(self):
        self.now = 1798416000

    def time(self):
        return self.now

    monotonic = time

    def sleep(self, delay):
        if not 0 < delay <= 900:
            raise AssertionError("invalid polling delay")
        self.now += delay


class AccountContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One self-contained tree, including the real vault files and lock.
        tmp = TemporaryDirectory(prefix=".local-account-", dir=Path(__file__).resolve().parent)
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        cls.blob = package("별빛")
        cls.sha = hashlib.sha256(cls.blob).hexdigest()

    def setUp(self):
        self.home = self.root / self._testMethodName
        self.home.mkdir(mode=0o700)
        old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        if old is None:
            self.addCleanup(os.environ.pop, "HOME", None)
        else:
            self.addCleanup(os.environ.__setitem__, "HOME", old)
        self.assertEqual(Path.home(), self.home)
        self.clock = Clock()
        self.script, self.calls = deque(), []
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(account, "transport", self.exchange))
        stack.enter_context(patch.object(account, "time", self.clock))
        self.log = io.StringIO()
        stack.enter_context(redirect_stdout(self.log))
        stack.enter_context(redirect_stderr(self.log))
        self.store = stack.enter_context(account.vault())
        self.file = self.home / "local.zwf"
        self.file.write_bytes(self.blob)

    def tearDown(self):
        self.assertFalse(self.script, "expected exchange did not occur")
        self.public(self.log.getvalue())

    def public(self, value):
        self.assertFalse(any(s in repr(value) for s in SECRETS), "private material in public result")
        return value

    def fails(self, expected, fn, *args, **kwargs):
        with self.assertRaises(account.Failure) as failure:
            fn(*args, **kwargs)
        self.public(failure.exception.args)
        self.assertEqual(failure.exception.args, (expected,))

    def expect(self, path, response, method="GET"):
        self.script.append((method, path, response))

    def exchange(self, method, path, payload=b"", content_type="", bearer="", key=""):
        # No default/fallback handler. One queue entry authorizes exactly one local exchange.
        if not self.script:
            self.fail("unexpected transport call")
        expected, endpoint, response = self.script.popleft()
        self.assertTrue((method, path) == (expected, endpoint), "unexpected request method or destination")
        if path in (AUTH, TOKEN, "/oauth/revoke"):
            self.assertFalse(bool(bearer or key), "unexpected authorization header on a form")
            self.assertEqual(content_type, "application/x-www-form-urlencoded")
            fields = parse_qsl(payload.decode("ascii"), strict_parsing=True)
            self.assertEqual(len(fields), len(dict(fields)))
            self.assertTrue(dict(fields).get("client_id") == CLIENT)
        else:
            self.assertTrue(bearer in (ACCESS, NEXT_ACCESS), "missing test access token")
            self.public(payload)
            if method == "GET":
                self.assertFalse(bool(key or content_type or payload))
        self.calls.append(SimpleNamespace(path=path, method=method, body=payload, mime=content_type,
                                          bearer=bearer, key=key, at=self.clock.now))
        if isinstance(response, Exception):
            raise response
        return response

    def requests(self, path):
        return [call for call in self.calls if call.path == path]

    def form(self, path):
        return dict(parse_qsl(self.requests(path)[-1].body.decode("ascii")))

    def start(self, **extra):
        self.expect(AUTH, (200, device(**extra)), "POST")
        return self.public(account.login(self.store))

    def connect(self):
        self.start()
        self.expect(TOKEN, (200, tokens()), "POST")
        self.expect(ME, ok(profile()))
        self.expect(QUOTA, ok(quota()))
        return self.public(account.finish(self.store, wait=5))

    def test_device_approval_uses_real_private_vault_and_explicit_revocation(self):
        result = self.connect()
        self.assertEqual(result, dict(status="connected", account={"id": USER, "handle": "초록별"}, quota=quota()))
        self.assertTrue(self.form(AUTH) == {"client_id": CLIENT, "scope": SCOPE})
        self.assertTrue(self.form(TOKEN) == {"client_id": CLIENT, "device_code": DEVICE,
                                             "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        self.assertIsNone(self.store.get("pending"))
        directory = self.home / ".zuku-game-maker"
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((directory / "credentials").stat().st_mode), 0o600)
        self.fails("ALREADY_CONNECTED", account.login, self.store)
        self.expect("/oauth/revoke", (200, {}), "POST")
        self.assertEqual(self.public(account.logout(self.store)), dict(status="signed_out", revocation_requested=True))
        self.assertTrue(self.form("/oauth/revoke") == {"client_id": CLIENT, "token": REFRESH,
                                                       "token_type_hint": "refresh_token"})
        self.assertIsNone(self.store.get("credentials"))
        self.assertFalse(account.logout(self.store)["revocation_requested"])
        self.fails("LOGIN_REQUIRED", account.status, self.store)

    def test_pending_device_is_reused_and_logout_cancels_local_approval(self):
        result = self.start()
        self.assertEqual(result, dict(status="approve_in_browser", user_code=CODE,
                                      url=VERIFY + "?user_code=" + CODE, seconds_left=600))
        self.assertEqual(account.login(self.store), result)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(account.logout(self.store)["revocation_requested"])
        self.assertIsNone(self.store.get("pending"))
        self.fails("LOGIN_REQUIRED", account.finish, self.store)

    def test_rejects_alternate_approval_addresses_and_malformed_device_data(self):
        for change in [{"verification_uri": "https://zuku.kr.example.invalid/oauth/device"},
                       {"verification_uri_complete": VERIFY + "?user_code=" + CODE + "&next=//example.invalid"},
                       {"device_code": "bad"}, {"user_code": CODE.lower()}, {"interval": 4},
                       {"expires_in": True}, {"expires_in": 901}]:
            self.fails("INVALID_RESPONSE", self.start, **change)
            self.assertIsNone(self.store.get("pending"))

    def test_poll_schedule_survives_separate_invocations_and_slow_down(self):
        start = self.clock.now
        self.start()
        self.assertEqual(account.finish(self.store)["status"], "waiting")
        self.expect(TOKEN, (400, {"error": "authorization_pending"}), "POST")
        self.expect(TOKEN, (429, {"error": "slow_down"}), "POST")
        self.assertEqual(account.finish(self.store, wait=10)["status"], "waiting")
        self.assertEqual(self.store.get("pending")["wait"], 10)
        self.clock.sleep(9)
        self.assertEqual(account.finish(self.store)["status"], "waiting")
        self.expect(TOKEN, (200, tokens()), "POST")
        self.expect(ME, ok(profile()))
        self.expect(QUOTA, ok(quota()))
        self.assertEqual(self.public(account.finish(self.store, wait=1))["status"], "connected")
        self.assertEqual([row.at - start for row in self.requests(TOKEN)], [5, 10, 20])

    def test_failed_poll_backs_off_and_does_not_replay_immediately(self):
        self.start()
        self.expect(TOKEN, account.Failure("NETWORK"), "POST")
        self.fails("NETWORK", account.finish, self.store, 5)
        self.assertEqual(account.finish(self.store, wait=9)["status"], "waiting")
        self.assertEqual(self.store.get("pending")["next"], self.clock.now + 10)
        self.assertEqual(len(self.requests(TOKEN)), 1)

    def test_denial_and_expiry_clear_pending_without_importing_any_secret(self):
        for reason in ("access_denied", "expired_token", "invalid_scope"):
            self.start()
            self.expect(TOKEN, (400, {"error": reason, "error_description": ACCESS}), "POST")
            self.fails(reason, account.finish, self.store, 5)
            self.assertIsNone(self.store.get("pending"))
            self.assertIsNone(self.store.get("credentials"))
        self.start(expires_in=5)
        self.clock.sleep(5)
        self.fails("expired_token", account.finish, self.store)
        self.assertIsNone(self.store.get("pending"))

    def test_token_scope_type_or_lifetime_cannot_be_changed_by_the_reply(self):
        self.start()
        for change in [{"scope": "games:create"}, {"scope": SCOPE + " admin"}, {"scope": SCOPE + " games:upload"},
                       {"token_type": "Basic"}, {"expires_in": True}, {"expires_in": 901},
                       {"access_token": REFRESH}, {"refresh_token": ACCESS}]:
            self.expect(TOKEN, (200, tokens(**change)), "POST")
            self.fails("INVALID_RESPONSE", account.finish, self.store, 5)
            self.assertIsNone(self.store.get("credentials"))

    def test_identity_checks_consumer_permissions_and_user(self):
        self.connect()
        for change in [{"scopes": ["games:create"]}, {"scopes": SCOPE.split() + ["admin"]},
                       {"client_id": "other"}, {"expires_at": "no timezone"},
                       {"user": {"id": "usr_0", "handle": "other"}},
                       {"user": {"id": USER, "handle": "name\n" + DEVICE}}]:
            self.expect(ME, ok(profile(**change)))
            self.fails("INVALID_RESPONSE", account.status, self.store)
        for status, reason in [(401, "LOGIN_REQUIRED"), (403, "OAUTH_SCOPE_DENIED"),
                               (403, "POLICY_CONSENT_REQUIRED"), (403, "ACCOUNT_SUSPENDED")]:
            self.expect(ME, (status, {"error": {"code": reason, "message": ACCESS}}))
            self.fails(reason, account.status, self.store)

    def test_quota_counts_reservations_and_checks_retry_window(self):
        for change in [{"pending": 2}, {"remaining": True}, {"limit": 4}, {"window_seconds": 3600},
                       {"retry_after": 1}, {"remaining": 0, "pending": 2, "retry_after": 0},
                       {"reset_at": "2026-12-01T00:00:00"}]:
            self.expect(QUOTA, ok(quota(**change)))
            self.fails("INVALID_RESPONSE", account.quota, ACCESS)
        for valid in [quota(used=0, pending=0, remaining=3, reset_at=None),
                      quota(used=2, pending=1, remaining=0, retry_after=21600)]:
            self.expect(QUOTA, ok(valid))
            self.assertEqual(account.quota(ACCESS), valid)

    def test_refresh_rotates_both_values_and_authenticates_with_new_access(self):
        self.connect()
        self.clock.sleep(870)
        self.expect(TOKEN, (200, tokens(access_token=NEXT_ACCESS, refresh_token=NEXT_REFRESH)), "POST")
        self.expect(ME, ok(profile()))
        self.expect(QUOTA, ok(quota()))
        self.public(account.status(self.store))
        self.assertTrue(self.form(TOKEN) == {"client_id": CLIENT, "grant_type": "refresh_token", "refresh_token": REFRESH})
        self.assertTrue(self.requests(ME)[-1].bearer == NEXT_ACCESS)
        self.assertTrue(self.requests(QUOTA)[-1].bearer == NEXT_ACCESS)
        self.assertTrue(self.store.get("credentials")["refresh"] == NEXT_REFRESH)

    def test_lost_refresh_is_not_replayed_and_failed_revocation_erases_local_tokens(self):
        self.connect()
        self.clock.sleep(900)
        self.expect(TOKEN, account.Failure("NETWORK"), "POST")
        self.fails("NETWORK", account.status, self.store)
        self.assertIs(self.store.get("credentials")["rotating"], True)
        self.fails("REFRESH_UNCERTAIN", account.status, self.store)
        self.fails("REFRESH_UNCERTAIN", account.finish, self.store)
        self.assertEqual(len(self.requests(TOKEN)), 2)
        self.expect("/oauth/revoke", account.Failure("NETWORK"), "POST")
        self.fails("REVOKE_UNCERTAIN", account.logout, self.store)
        self.assertIsNone(self.store.get("credentials"))

    def test_invalid_refresh_scope_neither_installs_new_tokens_nor_resends_old_ones(self):
        self.connect()
        self.clock.sleep(900)
        response = tokens(access_token=NEXT_ACCESS, refresh_token=NEXT_REFRESH, scope=SCOPE + " extra")
        self.expect(TOKEN, (200, response), "POST")
        self.fails("INVALID_RESPONSE", account.status, self.store)
        saved = self.store.get("credentials")
        self.assertTrue(saved["refresh"] == REFRESH and saved["access"] == ACCESS)
        self.fails("REFRESH_UNCERTAIN", account.identity, self.store)
        self.assertEqual(len(self.requests(TOKEN)), 2)
        self.expect("/oauth/revoke", (200, {}), "POST")
        self.fails("REVOKE_UNCERTAIN", account.logout, self.store)
        self.assertIsNone(self.store.get("credentials"))

    def test_expired_browser_code_is_replaced_without_polling_the_old_one(self):
        self.start(expires_in=5)
        self.clock.sleep(6)
        code = "E30F-49B1-DECA"
        result = self.start(user_code=code, verification_uri_complete=VERIFY + "?user_code=" + code)
        self.assertEqual(result["user_code"], code)
        self.assertEqual(result["url"], VERIFY + "?user_code=" + code)
        self.assertEqual(len(self.requests(AUTH)), 2)
        self.assertFalse(self.requests(TOKEN))

    def test_vault_enforces_lock_private_storage_and_safe_names(self):
        with self.assertRaisesRegex(account.Failure, "^BUSY$"):
            with account.vault():
                self.fail("second writer accepted")
        self.fails("UNSAFE_STORAGE", self.store.put, "../credentials", {})
        self.store.put("pending", {"placeholder": True})
        saved = self.home / ".zuku-game-maker" / "pending"
        saved.chmod(0o644)
        self.fails("UNSAFE_STORAGE", self.store.get, "pending")
        saved.chmod(0o600)
        os.link(saved, self.home / "linked")
        self.fails("UNSAFE_STORAGE", self.store.get, "pending")

    def test_only_an_explicit_missing_deployment_allows_a_fresh_attempt(self):
        for status, data, code in [(404, {"error": {"code": "CONTENT_NOT_FOUND"}}, "CONTENT_NOT_FOUND"),
                                   (404, {"error": {"code": "NOT_FOUND"}}, "HTTP_404"),
                                   (404, {"error": SECRETS[-1]}, "HTTP_404"),
                                   (500, {"error": "CONTENT_NOT_FOUND"}, "HTTP_500"),
                                   (409, {"error": {"code": REFRESH, "message": DEVICE}}, "HTTP_409")]:
            self.fails(code, account.http_error, status, data)

    def test_rejects_duplicate_fields_nonfinite_numbers_and_invalid_json_without_echo(self):
        for data in [b'{"id":1,"id":2}', b'{"a":NaN}', b'{"token":"\xff"}', b'[]', ACCESS.encode("ascii")]:
            self.fails("INVALID_RESPONSE", account.decode, data)

    def args(self, action="draft", cmd="send", **changes):
        values = dict(file=str(self.file), account=USER, title=None, description="별을 찾아요.\n두 번째 줄",
                      tag=["퍼즐", "stars"], genre="puzzle", platform="pc,mobile",
                      age_rating="all", action=action, cmd=cmd, confirm=None)
        args = SimpleNamespace(**dict(values, **changes))
        plan, self.key, blob = publish.prepare(args)
        self.assertTrue(blob == self.blob)
        self.assertRegex(self.key, r"^[a-f0-9]{40}$")
        self.assertRegex(plan["confirm"], r"^[a-f0-9]{64}$")
        args.confirm = plan["confirm"] if cmd == "send" else None
        self.path = "/oauth/games/deployments/" + self.key
        self.name = "receipt-" + self.key
        self.game = plan["game"]
        return args

    def deployment(self, published=False, **changes):
        state = "published" if published else "draft"
        rec = dict(idempotency_key=self.key, content_id=CONTENT, package_sha256=self.sha,
                   size_bytes=len(self.blob), source_verified=True, status=state, content_status=state,
                   reserved_at=STAMP if published else None, completed_at=STAMP if published else None,
                   url="https://untrusted.invalid/" + SECRETS[-1], private=NEXT_REFRESH)
        return ok({"deployment": dict(rec, **changes)})

    def uploaded(self, **changes):
        data = dict(sha256=self.sha, kind="zwf", mime="application/zwf", size=len(self.blob), url=UPLOAD,
                    package=dict(format="zwf", scan="clean", entry_point="index.html", file_count=3))
        return ok({"upload": dict(data, **changes)}, 201)

    def begin(self, before=MISSING):
        self.expect(ME, ok(profile()))
        self.expect(self.path, before)

    def allow(self):
        self.expect(QUOTA, ok(quota()))

    def create(self):
        self.expect("/uploads", self.uploaded(), "POST")
        self.expect("/contents", ok({"content": {"id": CONTENT, "jump": {"status": "draft"}}}, 201), "POST")
        self.expect(self.path, self.deployment())

    def promote(self):
        self.expect(PUBLISH, self.deployment(True), "POST")
        self.expect(self.path, self.deployment(True))

    def submit(self, args):
        result = self.public(publish.run(self.store, args))
        self.public(self.store.get(self.name))
        return result

    def test_preparation_binds_account_file_and_visibility_but_reuses_the_draft_key(self):
        draft = self.args()
        key = self.key
        self.assertEqual(self.game["sha256"], self.sha)
        self.assertEqual(self.game["title"], "별빛")
        self.assertEqual(self.game["files"], 3)
        self.assertTrue(self.blob.startswith(b"ZWF2"))
        public = self.args("public", platform="mobile,pc")
        self.assertEqual(key, self.key)
        self.assertNotEqual(draft.confirm, public.confirm)
        copy = self.home / "other.zwf"
        copy.write_bytes(self.blob)
        self.assertEqual(draft.confirm, self.args(file=copy).confirm)
        self.assertEqual(self.key, key)
        self.args(account="usr_456")
        self.assertNotEqual(self.key, key)
        self.assertFalse(self.calls)

    def test_approval_changes_fail_before_any_exchange_even_for_a_valid_new_package(self):
        original = self.args()
        for change in [dict(account="usr_456"), dict(action="public"), dict(title="수정"), dict(tag=["추가"]),
                       dict(description="다른 내용"), dict(platform="pc"), dict(genre="action"),
                       dict(age_rating="12"), dict(confirm=""), dict(confirm="0" * 64)]:
            changed = SimpleNamespace(**dict(vars(original), **change))
            self.fails("APPROVAL_MISMATCH", publish.run, self.store, changed)
        self.file.write_bytes(package("수정됨"))
        self.fails("APPROVAL_MISMATCH", publish.run, self.store, original)
        self.file.write_bytes(self.blob[:-1])
        self.fails("CHECK_FILE", publish.run, self.store, original)
        self.assertFalse(self.calls)

    def test_check_prevents_unknown_commands_links_external_assets_and_invalid_metadata(self):
        args = self.args()
        for change, reason in [
            ({"cmd": "plan"}, "CHECK_ARGUMENTS"), ({"cmd": ""}, "CHECK_ARGUMENTS"),
            ({"account": "usr_123/../other"}, "CHECK_ACCOUNT"), ({"action": "all"}, "CHECK_ACTION"),
            ({"genre": "invalid/genre"}, "CHECK_GENRE"), ({"platform": "pc,pc"}, "CHECK_PLATFORM"),
            ({"tag": ["game", "game"]}, "CHECK_TAGS"), ({"description": "\x00"}, "CHECK_DESCRIPTION"),
            ({"title": "🎮" * 51}, "CHECK_TITLE"), ({"age_rating": "19"}, "CHECK_AGE"),
        ]:
            self.fails(reason, publish.run, self.store, SimpleNamespace(**dict(vars(args), **change)))
        link = self.home / "link.zwf"
        link.symlink_to(self.file)
        self.fails("CHECK_FILE", publish.prepare, SimpleNamespace(**dict(vars(args), file=link)))
        unsafe = zwf.encode({"index.html": b'<img src="https://untrusted.invalid/icon.png">'}, "index.html", "External")
        self.file.write_bytes(unsafe)
        self.fails("CHECK_FILE", publish.prepare, args)
        warned = zwf.encode({"index.html": b'<script>localStorage.getItem("score")</script>'},
                            "index.html", "Persistent")
        self.file.write_bytes(warned)
        self.fails("CHECK_ASSETS", publish.prepare, args)

    def test_ready_own_account_uses_status_id_and_does_not_restart_device_authorization(self):
        self.connect()
        self.expect(ME, ok(profile()))
        self.expect(QUOTA, ok(quota()))
        ready = self.public(account.status(self.store))
        self.assertEqual(ready["status"], "connected")
        owner = ready["account"]["id"]
        args = self.args(account=owner)
        # A display handle may change. It is never the identity bound to the plan.
        self.expect(ME, ok(profile(user={"id": owner, "handle": "새이름"})))
        self.expect(self.path, MISSING)
        self.create()
        self.assertEqual(self.submit(args)["status"], "draft")
        self.assertEqual(self.store.get(self.name), {"id": CONTENT, "state": "draft"})
        self.assertEqual([len(self.requests(route)) for route in (AUTH, TOKEN, ME)], [1, 1, 3])
        self.assertFalse(self.requests(PUBLISH))

    def test_refreshed_identity_with_same_handle_cannot_read_or_publish_another_accounts_draft(self):
        ready = self.connect()
        args = self.args("public", account=ready["account"]["id"])
        saved = {"id": CONTENT, "state": "draft"}
        self.store.put(self.name, saved)
        self.clock.sleep(870)
        self.expect(TOKEN, (200, tokens(access_token=NEXT_ACCESS, refresh_token=NEXT_REFRESH)), "POST")
        switched = profile(user={"id": "usr_456", "handle": ready["account"]["handle"]})
        for cmd in ("send", "lookup"):
            self.expect(ME, ok(switched))
            attempt = SimpleNamespace(**dict(vars(args), cmd=cmd))
            self.fails("ACCOUNT_MISMATCH", publish.run, self.store, attempt)
            self.assertTrue(self.requests(ME)[-1].bearer == NEXT_ACCESS)
            self.assertEqual(self.store.get(self.name), saved)
        self.assertEqual(len(self.requests(QUOTA)), 1)  # original login only
        for route in (self.path, "/uploads", "/contents", PUBLISH):
            self.assertFalse(self.requests(route))

    def test_switch_between_approval_and_send_cannot_use_a_different_account(self):
        self.connect()
        args = self.args("public")
        self.expect(ME, ok(profile(user={"id": "usr_456", "handle": "다른계정"})))
        self.fails("ACCOUNT_MISMATCH", publish.run, self.store, args)
        self.assertFalse(self.requests(self.path))
        self.assertIsNone(self.store.get(self.name))

    def test_real_zwf_multipart_draft_and_separate_public_approval_have_one_idempotency_key(self):
        self.connect()
        draft = self.args()
        key = self.key
        self.begin()
        self.create()
        result = self.submit(draft)
        self.assertEqual(result, dict(status="draft", content_id=CONTENT, verified=True, sha256=self.sha, published=False))
        self.assertEqual(self.store.get(self.name), {"state": "draft", "id": CONTENT})
        self.assertEqual(len(self.requests(QUOTA)), 1)  # login status only
        self.assertFalse(self.requests(PUBLISH))
        upload, = self.requests("/uploads")
        self.assertRegex(upload.mime, r"^multipart/form-data; boundary=Zuku[a-f0-9]{36}$")
        boundary = upload.mime.split("=", 1)[1].encode()
        header = (b"--" + boundary + b'\r\nContent-Disposition: form-data; name="file"; filename="game.zwf"\r\n'
                  b"Content-Type: application/zwf\r\n\r\n")
        self.assertTrue(upload.body == header + self.blob + b"\r\n--" + boundary + b"--\r\n")
        request, = self.requests("/contents")
        self.assertEqual(request.key, key)
        self.assertEqual(request.mime, "application/json")
        body = json.loads(request.body)
        self.assertEqual((body["category"], body["type"], body["title"]), ("jump", "game", "별빛"))
        self.assertIs(body["publish_to_thread"], False)
        self.assertEqual(body["media_url"], UPLOAD)
        self.assertEqual(body["jump"]["status"], "draft")
        self.assertEqual(body["jump"]["platform"], {"pc": True, "mobile": True, "tablet": False})
        self.assertEqual(body["jump"]["package"], dict(format="zwf", entry_point="index.html",
                         size_bytes=len(self.blob), hash=self.sha, version="1.0.0", url=UPLOAD))
        self.begin(self.deployment())
        self.assertEqual(self.submit(draft), result)
        public = self.args("public")
        self.assertEqual(self.key, key)
        self.begin(self.deployment())
        self.allow()
        self.promote()
        posted = self.submit(public)
        self.assertEqual(posted, dict(status="published", content_id=CONTENT, verified=True,
                                      sha256=self.sha, published=True, completed_at=STAMP,
                                      url="https://zuku.kr/g/" + CONTENT))
        self.assertEqual(self.store.get(self.name), {"state": "published", "id": CONTENT})
        mutation, = self.requests(PUBLISH)
        self.assertEqual(mutation.key, key)
        self.assertEqual(json.loads(mutation.body), {"mode": "yolo"})
        self.begin(self.deployment(True))
        self.assertEqual(self.submit(public), posted)
        self.assertEqual([len(self.requests(path)) for path in ("/uploads", "/contents", PUBLISH)], [1, 1, 1])

    def test_public_request_checks_quota_then_creates_and_verifies_both_states(self):
        self.connect()
        args = self.args("public")
        self.begin()
        self.allow()
        self.create()
        self.promote()
        self.assertIs(self.submit(args)["published"], True)
        self.assertEqual(len(self.requests(self.path)), 3)
        self.assertEqual(len(self.requests(QUOTA)), 2)

    def test_limit_or_permission_denial_never_starts_an_upload(self):
        self.connect()
        args = self.args("public")
        self.begin()
        self.expect(QUOTA, ok(quota(remaining=0, pending=2, retry_after=120)))
        self.fails("LIMIT_REACHED", publish.run, self.store, args)
        self.begin()
        self.expect(QUOTA, (403, {"error": {"code": "OAUTH_SCOPE_DENIED", "detail": DEVICE}}))
        self.fails("OAUTH_SCOPE_DENIED", publish.run, self.store, args)
        self.assertFalse(self.requests("/uploads"))
        self.assertIsNone(self.store.get(self.name))

    def test_lookup_and_ambiguous_404_never_mutate_a_missing_deployment(self):
        self.connect()
        lookup = self.args("public", "lookup")
        self.begin()
        self.fails("NOT_SENT", publish.run, self.store, lookup)
        self.begin((404, {"error": {"code": "ROUTE_MISSING", "message": SECRETS[-1]}}))
        self.fails("HTTP_404", publish.run, self.store, self.args("public"))
        self.assertIsNone(self.store.get(self.name))
        self.assertFalse(self.requests("/uploads"))

    def test_missing_or_conflicting_receipts_never_rebind_a_known_content_id(self):
        self.connect()
        args = self.args("public")
        self.store.put(self.name, {"id": CONTENT, "state": "draft"})
        for response, reason in [(MISSING, "CONTENT_NOT_FOUND"),
                                 (self.deployment(content_id="cnt_" + "3" * 32), "OUTCOME_UNKNOWN")]:
            self.begin(response)
            self.fails(reason, publish.run, self.store, args)
        self.assertEqual(self.store.get(self.name), {"id": CONTENT, "state": "draft"})
        self.assertFalse(self.requests(PUBLISH))

    def test_explicit_upload_403_allows_a_later_approved_send_after_a_fresh_lookup(self):
        self.connect()
        args = self.args()
        self.begin()
        denied = {"success": False, "error": {"code": "OAUTH_SCOPE_DENIED", "message": REFRESH}}
        self.expect("/uploads", (403, denied), "POST")
        with self.assertRaises(account.Rejected) as rejected:
            publish.run(self.store, args)
        self.assertEqual(self.public(rejected.exception.args), ("OAUTH_SCOPE_DENIED",))
        self.assertIsNone(self.store.get(self.name))
        self.assertEqual(len(self.requests("/uploads")), 1)
        self.assertFalse(self.requests("/contents"))
        # Permission denial must not itself trigger a retry or invalidate approval checks.
        wrong = SimpleNamespace(**dict(vars(args), confirm="0" * 64))
        self.fails("APPROVAL_MISMATCH", publish.run, self.store, wrong)
        self.begin()
        self.create()
        self.assertEqual(self.submit(args)["status"], "draft")
        self.assertEqual(len(self.requests("/uploads")), 2)
        self.assertEqual([row.key for row in self.requests("/contents")], [self.key])
        self.assertFalse(self.requests(PUBLISH))

    def test_explicit_draft_403_rechecks_identity_receipt_and_quota_before_reusing_the_key(self):
        self.connect()
        args = self.args("public")
        self.begin()
        self.allow()
        self.expect("/uploads", self.uploaded(), "POST")
        denied = {"success": False, "error": {"code": "POLICY_CONSENT_REQUIRED", "message": ACCESS}}
        self.expect("/contents", (403, denied), "POST")
        with self.assertRaises(account.Rejected) as rejected:
            publish.run(self.store, args)
        self.assertEqual(self.public(rejected.exception.args), ("POLICY_CONSENT_REQUIRED",))
        self.assertIsNone(self.store.get(self.name))
        self.assertFalse(self.requests(PUBLISH))
        self.expect(ME, ok(profile(user={"id": "usr_456", "handle": "초록별"})))
        self.fails("ACCOUNT_MISMATCH", publish.run, self.store, args)
        self.begin()
        self.expect(QUOTA, ok(quota(remaining=0, pending=2, retry_after=100)))
        self.fails("LIMIT_REACHED", publish.run, self.store, args)
        self.assertEqual(len(self.requests("/uploads")), 1)
        self.begin()
        self.allow()
        self.create()
        self.promote()
        self.assertIs(self.submit(args)["published"], True)
        self.assertEqual([row.key for row in self.requests("/contents")], [self.key, self.key])
        self.assertEqual([row.key for row in self.requests(PUBLISH)], [self.key])
        self.assertEqual(self.store.get(self.name), {"id": CONTENT, "state": "published"})

    def test_malformed_403_or_server_failure_cannot_clear_an_uncertain_attempt(self):
        self.connect()
        for index, (route, status, response, reason) in enumerate([
            ("/uploads", 403, {"error": {"code": "OAUTH_SCOPE_DENIED"}}, "OAUTH_SCOPE_DENIED"),
            ("/contents", 403, {"success": False, "error": "POLICY_CONSENT_REQUIRED"}, "POLICY_CONSENT_REQUIRED"),
            ("/contents", 403, {"success": False, "error": {"code": ACCESS}}, "HTTP_403"),
            ("/uploads", 503, {"success": False, "error": {"code": "UNAVAILABLE"}}, "HTTP_503"),
        ]):
            with self.subTest(route=route, status=status, case=index):
                args = self.args(title="독립 요청 " + str(index))
                self.begin()
                if route == "/contents":
                    self.expect("/uploads", self.uploaded(), "POST")
                self.expect(route, (status, response), "POST")
                self.fails(reason, publish.run, self.store, args)
                state = "draft_requested" if route == "/contents" else "upload_requested"
                self.assertEqual(self.store.get(self.name), {"state": state})
                before = len(self.requests("/uploads"))
                self.begin()
                self.fails("OUTCOME_UNKNOWN", publish.run, self.store, args)
                self.assertEqual(len(self.requests("/uploads")), before)
                self.assertEqual(self.store.get(self.name), {"state": state})

    def test_upload_response_loss_does_not_repeat_the_binary_post(self):
        self.connect()
        args = self.args()
        self.begin()
        self.expect("/uploads", account.Failure("NETWORK"), "POST")
        self.fails("NETWORK", publish.run, self.store, args)
        self.assertEqual(self.store.get(self.name), {"state": "upload_requested"})
        self.begin()
        self.fails("OUTCOME_UNKNOWN", publish.run, self.store, args)
        self.assertEqual(len(self.requests("/uploads")), 1)
        self.assertFalse(self.requests("/contents"))

    def test_lost_draft_response_can_be_recovered_without_a_second_upload_or_create(self):
        self.connect()
        args = self.args()
        self.begin()
        self.expect("/uploads", self.uploaded(), "POST")
        self.expect("/contents", account.Failure("NETWORK"), "POST")
        self.fails("NETWORK", publish.run, self.store, args)
        self.assertEqual(self.store.get(self.name), {"state": "draft_requested"})
        self.begin(self.deployment())
        self.assertEqual(self.submit(self.args(cmd="lookup"))["status"], "draft")
        self.assertEqual(len(self.requests("/uploads")), 1)
        self.assertEqual(len(self.requests("/contents")), 1)

    def test_lost_publish_response_is_resolved_from_the_receipt_without_a_second_post(self):
        self.connect()
        args = self.args("public")
        self.begin(self.deployment())
        self.allow()
        self.expect(PUBLISH, account.Failure("NETWORK"), "POST")
        self.fails("NETWORK", publish.run, self.store, args)
        self.assertEqual(self.store.get(self.name), {"state": "publish_requested", "id": CONTENT})
        self.begin(self.deployment(True))
        self.assertIs(self.submit(args)["published"], True)
        self.assertEqual(len(self.requests(PUBLISH)), 1)

    def test_unsettled_publish_requires_explicit_lookup_before_repeating_the_public_action(self):
        self.connect()
        args = self.args("public")
        self.begin(self.deployment())
        self.allow()
        self.expect(PUBLISH, account.Failure("NETWORK"), "POST")
        self.fails("NETWORK", publish.run, self.store, args)
        self.begin(self.deployment())
        self.allow()
        self.fails("CHECK_RECEIPT_FIRST", publish.run, self.store, args)
        self.assertEqual(len(self.requests(PUBLISH)), 1)
        self.begin(self.deployment())
        self.assertIs(self.submit(self.args("public", "lookup"))["published"], False)
        self.begin(self.deployment())
        self.allow()
        self.promote()
        self.assertIs(self.submit(args)["published"], True)
        self.assertEqual([req.key for req in self.requests(PUBLISH)], [self.key, self.key])

    def test_rejects_upload_address_injection_and_unverified_package_metadata(self):
        self.args()
        for address in ["https://untrusted.invalid/demo.zwf", "//untrusted.invalid/game.zwf",
                        "/uploads/2026-12/../game.zwf", UPLOAD + "?token=" + DEVICE,
                        UPLOAD + "#fragment", UPLOAD + "\r\nX-Extra: 1",
                        "/uploads/2026-12/%2e%2e%2fgame.zwf", "/uploads/2026-12/name.html"]:
            self.expect("/uploads", self.uploaded(url=address), "POST")
            self.fails("UPLOAD_UNVERIFIED", publish.upload, ACCESS, self.blob, self.game)
        package_info = self.uploaded()[1]["data"]["upload"]["package"]
        for change in [{"sha256": "0" * 64}, {"size": len(self.blob) - 1}, {"mime": "application/zip"},
                       {"kind": "other"}, {"package": None},
                       *({"package": dict(package_info, **row)} for row in [
                           {"entry_point": "../index.html"}, {"format": "zip"},
                           {"file_count": 4}, {"scan": "pending"}])]:
            self.expect("/uploads", self.uploaded(**change), "POST")
            self.fails("UPLOAD_UNVERIFIED", publish.upload, ACCESS, self.blob, self.game)
        self.assertFalse(self.requests("/contents"))

    def test_invalid_created_content_id_is_not_interpolated_into_publish_endpoint(self):
        self.connect()
        args = self.args("public")
        self.begin()
        self.allow()
        self.expect("/uploads", self.uploaded(), "POST")
        malicious = {"id": CONTENT + "/../../oauth/token", "jump": {"status": "draft"}}
        self.expect("/contents", ok({"content": malicious}, 201), "POST")
        self.fails("OUTCOME_UNKNOWN", publish.run, self.store, args)
        self.assertEqual(self.store.get(self.name), {"state": "draft_requested"})
        self.assertFalse(self.requests(PUBLISH))

    def test_unverified_receipts_never_report_success_or_expand_their_own_url(self):
        self.args("public")
        verified = self.deployment(True)[1]["data"]["deployment"]
        for change in [{"idempotency_key": "a" * 40}, {"content_id": CONTENT + "?next=//untrusted.invalid"},
                       {"package_sha256": "bad"}, {"size_bytes": len(self.blob) + 1},
                       {"source_verified": 1}, {"content_status": "draft"}, {"status": "hidden"},
                       {"completed_at": None}, {"reserved_at": "2026-12-28T00:00:00"}]:
            self.fails("OUTCOME_UNKNOWN", publish.verify, {"deployment": dict(verified, **change)},
                       self.key, self.game)
        missing = {k: v for k, v in verified.items() if k not in ("status", "content_status")}
        self.fails("OUTCOME_UNKNOWN", publish.verify, {"deployment": missing}, self.key, self.game)
        result = self.public(publish.verify({"deployment": verified}, self.key, self.game))
        self.assertEqual(result["url"], "https://zuku.kr/g/" + CONTENT)

    def test_publishing_requires_community_permission_even_when_the_quota_is_open(self):
        self.connect()
        args = self.args("public")
        self.begin(self.deployment())
        self.allow()
        denied = {"error": {"code": "POLICY_CONSENT_REQUIRED", "detail": NEXT_ACCESS}}
        self.expect(PUBLISH, (403, denied), "POST")
        self.fails("POLICY_CONSENT_REQUIRED", publish.run, self.store, args)
        self.begin(self.deployment())
        self.assertEqual(self.submit(self.args("public", "lookup"))["status"], "draft")
        self.assertEqual(len(self.requests(PUBLISH)), 1)
        self.assertFalse(self.requests("/uploads"))

    def test_a_draft_command_rejects_a_creation_reply_that_claims_publication(self):
        self.connect()
        args = self.args()
        self.begin()
        self.expect("/uploads", self.uploaded(), "POST")
        wrong = {"id": CONTENT, "jump": {"status": "published"}}
        self.expect("/contents", ok({"content": wrong}, 201), "POST")
        self.fails("OUTCOME_UNKNOWN", publish.run, self.store, args)
        self.assertFalse(self.requests(PUBLISH))

    def test_successful_mutation_without_independent_public_readback_stays_uncertain(self):
        self.connect()
        args = self.args("public")
        self.begin(self.deployment())
        self.allow()
        self.expect(PUBLISH, self.deployment(True), "POST")
        self.expect(self.path, self.deployment())
        self.fails("OUTCOME_UNKNOWN", publish.run, self.store, args)
        self.assertEqual(self.store.get(self.name), {"state": "publish_requested", "id": CONTENT})
        self.begin(self.deployment(True))
        self.assertIs(self.submit(self.args("public", "lookup"))["published"], True)
        self.assertEqual(len(self.requests(PUBLISH)), 1)


    def test_contradictory_not_found_is_never_permission_to_start_upload(self):
        self.connect()
        for body in [
            {"success": True, "error": {"code": "CONTENT_NOT_FOUND"}},
            {"success": False, "error": "CONTENT_NOT_FOUND"},
            {"success": False, "error": {"code": "CONTENT_NOT_FOUND"}, "data": {}},
            {"error": {"code": "CONTENT_NOT_FOUND"}},
        ]:
            args = self.args()
            self.begin((404, body))
            self.fails("HTTP_404", publish.run, self.store, args)
            self.assertFalse(self.requests("/uploads"))
            self.assertIsNone(self.store.get(self.name))

    def test_conflicting_error_payload_cannot_allow_resubmission(self):
        self.connect()
        args = self.args()
        self.begin()
        self.expect("/uploads", (403, {"success": False, "error": {"code": "OAUTH_SCOPE_DENIED"},
                                       "data": {"upload": {}}}), "POST")
        self.fails("OAUTH_SCOPE_DENIED", publish.run, self.store, args)
        self.assertEqual(self.store.get(self.name), {"state": "upload_requested"})
        self.begin()
        self.fails("OUTCOME_UNKNOWN", publish.run, self.store, args)
        self.assertEqual(len(self.requests("/uploads")), 1)

    def test_draft_send_does_not_unlock_an_unconfirmed_publication(self):
        self.connect()
        public = self.args("public")
        self.begin(self.deployment())
        self.allow()
        self.expect(PUBLISH, account.Failure("NETWORK"), "POST")
        self.fails("NETWORK", publish.run, self.store, public)
        self.begin(self.deployment())
        self.assertEqual(self.submit(self.args("draft"))["status"], "draft")
        self.assertEqual(self.store.get(self.name), {"state": "publish_requested", "id": CONTENT})
        self.begin(self.deployment())
        self.allow()
        self.fails("CHECK_RECEIPT_FIRST", publish.run, self.store, public)
        self.assertEqual(len(self.requests(PUBLISH)), 1)
        self.begin(self.deployment())
        self.submit(self.args("public", "lookup"))
        self.assertEqual(self.store.get(self.name), {"state": "draft", "id": CONTENT})

    def test_unchanged_refresh_credential_is_never_replayed(self):
        self.connect()
        self.clock.sleep(900)
        self.expect(TOKEN, (200, tokens(access_token=NEXT_ACCESS)), "POST")
        self.fails("REFRESH_UNCERTAIN", account.identity, self.store)
        self.fails("REFRESH_UNCERTAIN", account.identity, self.store)
        self.assertEqual(len(self.requests(TOKEN)), 2)
        self.assertEqual(len(self.requests(ME)), 1)
        self.assertIs(self.store.get("credentials").get("rotating"), True)

    def test_rejects_finite_literal_overflow_and_contradictory_success(self):
        self.fails("INVALID_RESPONSE", account.decode, b'{"interval":1e999}')
        self.expect(QUOTA, (200, {"success": True, "data": quota(), "error": {"code": "CONFLICT"}}))
        self.fails("INVALID_RESPONSE", account.quota, ACCESS)

    def test_reference_diagnostics_discard_remote_addresses_and_parameters(self):
        note = SECRETS[-1]
        for src in ("https://assets.invalid/"+note, "missing.png?id="+note,
                    "missing.png#"+note, "../outside.png?key="+note, "bad.png%3Fuid="+note):
            with self.assertRaises(ValueError) as error:
                zwf.check_refs({"index.html": '<img src="'+src+'">'}, {"index.html"}, "index.html")
            self.public(str(error.exception))
        warnings = zwf.check_refs({"index.html": '<script type="module">import "game.js?key='+note+'"</script>',
                                   "game.js": ""}, {"index.html", "game.js"}, "index.html")
        self.assertTrue(self.public(warnings))

    def test_packager_never_follows_hard_links_or_a_changed_source(self):
        root = self.home / "build"
        root.mkdir()
        source = root / "index.html"
        source.write_text("local", encoding="utf-8")
        self.assertEqual(zwf.from_folder(root), {"index.html": b"local"})
        other = self.home / "outside.json"
        other.write_text("synthetic", encoding="utf-8")
        linked = root / "resource.json"
        os.link(other, linked)
        with self.assertRaises(ValueError):
            zwf.from_folder(root)
        linked.unlink()
        linked.symlink_to(other)
        with self.assertRaises(ValueError):
            zwf.read_local(linked, 2048)
        linked.unlink()
        original_open = os.open
        def replace_then_open(path, flags, *args, **kwargs):
            if Path(path) == source:
                os.replace(other, source)
            return original_open(path, flags, *args, **kwargs)
        with patch.object(zwf.os, "open", replace_then_open):
            with self.assertRaises(ValueError):
                zwf.read_local(source, 2048)

    def test_html_parser_assertion_is_redacted_if_the_runtime_raises_one(self):
        # HTMLParser versions differ in how they handle malformed declarations.
        # Simulate the exceptional path, independent of the runtime's grammar.
        import refs
        args = self.args()
        with patch.object(refs._Page, "feed", side_effect=AssertionError(SECRETS[-1])):
            self.fails("CHECK_FILE", publish.prepare, args)

    def test_empty_title_and_nonfinite_metadata_are_invalid_before_planning(self):
        original = zwf.encode({"index.html": b"<p>game</p>"}, "index.html", "abc")
        magic, version, flags, meta_size, zip_size = zwf.HEADER.unpack_from(original)
        meta = original[16:16+meta_size]
        for changed in (meta.replace(b'"abc"', b'"   "'), meta[:-1] + b',"value":NaN}',
                        meta[:-1] + b',"value":1e999}'):
            blob = zwf.HEADER.pack(magic, version, flags, len(changed), zip_size) + changed + original[16+meta_size:]
            with self.assertRaises(ValueError):
                zwf.decode(blob)

    def test_receipt_byte_count_is_an_integer_not_a_coerced_number(self):
        self.args()
        untrusted = self.deployment(size_bytes=float(len(self.blob)))[1]["data"]
        self.fails("OUTCOME_UNKNOWN", publish.verify, untrusted, self.key, self.game)

    def test_rotation_also_requires_different_access_credential(self):
        self.connect()
        self.clock.sleep(900)
        self.expect(TOKEN, (200, tokens(refresh_token=NEXT_REFRESH)), "POST")
        self.fails("REFRESH_UNCERTAIN", account.identity, self.store)
        self.fails("REFRESH_UNCERTAIN", account.identity, self.store)
        self.assertEqual(len(self.requests(ME)), 1)
        self.assertEqual(len(self.requests(TOKEN)), 2)


if __name__ == "__main__":
    unittest.main()
