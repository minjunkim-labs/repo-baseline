"""tools/cross-review의 다른 모델 패밀리 리뷰 작업. 네트워크·gh·CLI는 가짜 runner로 바꾼다."""
import copy
import importlib.util
import json
import os
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
TOOL_DIR = ROOT / "tools" / "cross-review"


def load(name):
    spec = importlib.util.spec_from_file_location(name, TOOL_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cr = load("cross_review")
tr = load("tier_refresh")

TABLE = """# 층 표

## 모델 층

| 도구 | 가벼움 | 보통 | 무거움 | 바꾸는 곳 |
| --- | --- | --- | --- | --- |
| Claude Code | `haiku` | `sonnet` | `opus` | `--model` |
| Codex | `gpt-6.2-luna` | `gpt-6.2-sol` | `gpt-6.2-sol` | `-m` |
| agy | - | - | `gemini-4-hydrogen-<effort>` | `--model` |
| Grok | - | - | - | - |
| Cursor | - | - | `claude-opus-5-5-<effort>` | `--model` |

## effort

| 도구 | 낮음 | 보통 | 높음 | 바꾸는 곳 |
| --- | --- | --- | --- | --- |
| Claude Code | `low` | `medium` | `high` | `--effort` |
| Codex | `low` | `medium` | `high` | `-c` |
| agy | `low` | `medium` | `high` | 모델 ID |
| Cursor | `low` | `medium` | `high` | 모델 ID |

## 출처(2026-11-26 확인)

- https://docs.example/models
"""

HEAD = "a" * 40
BASE = "b" * 40


def config(**over):
    c = json.loads(json.dumps(cr.DEFAULT_CONFIG))
    c.update(over)
    cr.validate_config(c)
    return c


def tiers(text=TABLE):
    return cr.parse_tables(text)


def commit(message, login="someone", kind="User"):
    return {"commit": {"message": message}, "author": {"login": login, "type": kind} if login else None}


class TierTableTests(unittest.TestCase):
    def test_parses_cells_blanks_sources_and_date(self):
        t = tiers()
        self.assertEqual(t["models"]["rows"]["Codex"]["무거움"], "gpt-6.2-sol")
        self.assertIsNone(t["models"]["rows"]["Grok"]["무거움"])
        self.assertEqual(t["efforts"]["rows"]["Claude Code"]["보통"], "medium")
        self.assertEqual(t["sources"], ["https://docs.example/models"])
        self.assertTrue(TABLE.splitlines()[t["date_line"]].startswith("## 출처(2026-11-26"))

    def test_missing_table_is_an_error(self):
        with self.assertRaises(cr.TierError):
            cr.parse_tables("## 모델 층\n\n| 도구 | 무거움 |\n| --- | --- |\n| Codex | `x` |\n")


class ImplementerTests(unittest.TestCase):
    def test_every_signal_family_is_excluded(self):
        pr = {"ref": "codex/fix", "body": ""}
        commits = [commit("x\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")]
        families, _, status = cr.implementer_families(pr, commits, config())
        self.assertEqual((families, status), ({"anthropic", "openai"}, "ok"))

    def test_cursor_trailer_model_names_the_family(self):
        commits = [commit("x\n\nCo-Authored-By: Cursor gpt-6.2-sol <cursoragent@cursor.com>")]
        families, notes, status = cr.implementer_families({"ref": "fix", "body": ""}, commits, config())
        self.assertEqual((families, status), ({"openai"}, "ok"))
        self.assertEqual(notes, [])

    def test_cursor_without_model_is_unknown_not_guessed(self):
        commits = [commit("x\n\nCo-Authored-By: Cursor <cursoragent@cursor.com>")]
        families, notes, status = cr.implementer_families({"ref": "cursor/a", "body": ""}, commits, config())
        self.assertEqual(status, "unknown")
        self.assertIn("Cursor 구현, 모델 미상", notes)

    def test_unsigned_bot_commit_is_unknown_even_beside_a_known_family(self):
        claude = commit("x\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
        mystery = commit("y", "mystery[bot]", "Bot")
        self.assertEqual(cr.implementer_families({"ref": "x", "body": ""}, [claude, mystery], config())[2], "unknown")
        ignored = commit("bump", "dependabot[bot]", "Bot")
        self.assertEqual(cr.implementer_families({"ref": "x", "body": ""}, [claude, ignored], config())[2], "ok")
        signed_bot = commit("z\n\nCo-Authored-By: Claude <noreply@anthropic.com>", "claude[bot]", "Bot")
        self.assertEqual(cr.implementer_families({"ref": "x", "body": ""}, [signed_bot], config()),
                         ({"anthropic"}, [], "ok"))

    def test_human_commits_exclude_nothing(self):
        families, notes, status = cr.implementer_families(
            {"ref": "fix", "body": ""}, [commit("fix"), commit("bump", "dependabot[bot]", "Bot")], config())
        self.assertEqual((families, status), (set(), "ok"))
        self.assertEqual(notes, ["구현자: 에이전트 신호 없음"])

    def test_unknown_author_or_bot_is_unknown(self):
        for c in (commit("fix", login=None), commit("fix", "mystery[bot]", "Bot")):
            self.assertEqual(cr.implementer_families({"ref": "x", "body": ""}, [c], config())[2], "unknown")


class PickTests(unittest.TestCase):
    def test_priority_skips_the_implementer_family(self):
        choices, skipped = cr.plan_tools(tiers(), config(), {"openai"}, {}, "무거움", "보통")
        self.assertEqual([c["tool"] for c in choices], ["agy", "claude", "cursor"])
        self.assertEqual(skipped["codex"], "구현자 패밀리(openai)")
        self.assertEqual(skipped["grok"], "무거움 칸 없음")
        self.assertEqual(choices[0]["model"], "gemini-4-hydrogen-medium")
        self.assertTrue(choices[0]["effort_in_model"])

    def test_claude_implementer_leaves_codex_first_and_cursor_out(self):
        choices, skipped = cr.plan_tools(tiers(), config(), {"anthropic"}, {}, "무거움", "보통")
        self.assertEqual([c["tool"] for c in choices], ["codex", "agy"])
        self.assertEqual((choices[0]["model"], choices[0]["effort"]), ("gpt-6.2-sol", "medium"))
        self.assertEqual(skipped["cursor"], "구현자 패밀리(anthropic)")

    def test_cursor_uses_a_family_row_when_its_default_family_is_excluded(self):
        text = TABLE.replace("| Cursor | - | - | `claude-opus-5-5-<effort>` | `--model` |",
                             "| Cursor | - | - | `claude-opus-5-5-<effort>` | `--model` |\n"
                             "| Cursor·openai | - | - | `gpt-6.2-sol` | `--model` |")
        choice, reason = cr.pick_model("cursor", tiers(text), config(), {"anthropic"}, {}, "무거움", "보통")
        self.assertIsNone(reason)
        self.assertEqual((choice["row"], choice["model"], choice["family"]), ("Cursor·openai", "gpt-6.2-sol", "openai"))

    def test_top_model_and_unranked_series_are_refused(self):
        text = TABLE.replace("| `gpt-6.2-sol` | `-m`", "| `gpt-6.3-astra` | `-m`").replace(
            "`gemini-4-hydrogen-<effort>`", "`gemini-4-neon-<effort>`")
        _, skipped = cr.plan_tools(tiers(text), config(), set(), {}, "무거움", "보통")
        self.assertEqual(skipped["codex"], "최상위 모델")
        self.assertEqual(skipped["agy"], "계열 순위 미상")

    def test_missing_row_is_skipped(self):
        text = TABLE.replace("| Codex | `gpt-6.2-luna` | `gpt-6.2-sol` | `gpt-6.2-sol` | `-m` |\n", "")
        self.assertEqual(cr.pick_model("codex", tiers(text), config(), set(), {})[1], "층 표 행 없음")


class EffortTests(unittest.TestCase):
    def test_choose_effort_never_takes_the_top_level(self):
        c = config()
        self.assertEqual(cr.choose_effort("high", ["low", "medium", "high", "xhigh"], c), ("high", None))
        self.assertIsNone(cr.choose_effort("high", ["low", "medium", "high"], c)[0])
        self.assertEqual(cr.choose_effort("medium", ["low", "high", "xhigh"], c)[0], "high")
        self.assertIsNone(cr.choose_effort("max", None, c)[0])
        self.assertEqual(cr.choose_effort("high", None, c), ("high", None))
        self.assertEqual(cr.choose_effort(None, None, c)[1], "effort 칸 없음")

    def test_levels_come_from_the_cli_lists(self):
        codex = json.dumps({"models": [{"slug": "gpt-6.2-sol", "supported_reasoning_levels": [
            {"effort": e} for e in ("low", "medium", "high", "xhigh", "max", "ultra")]}]})
        lists = {"codex": cr.parse_model_list("codex", codex.encode()),
                 "cursor": cr.parse_model_list("cursor", b"claude-opus-5-5-low\nclaude-opus-5-5-medium\n"
                                                         b"claude-opus-5-5-high - Opus\nclaude-opus-5-5-xhigh\n"
                                                         b"claude-opus-5-5-max\n")}
        self.assertEqual(cr.effort_levels("codex", "gpt-6.2-sol", lists)[-1], "ultra")
        self.assertEqual(cr.effort_levels("cursor", "claude-opus-5-5-<effort>", lists),
                         ["low", "medium", "high", "xhigh", "max"])
        self.assertIsNone(cr.effort_levels("claude", "opus", lists))

    def test_raised_effort_skips_the_tool_when_high_is_the_top(self):
        lists = {"agy": (["gemini-4-hydrogen-low", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-high"], {})}
        choice, reason = cr.pick_model("agy", tiers(), config(), set(), lists, "무거움", "높음")
        self.assertIsNone(choice)  # 보통으로 내리지 않는다
        self.assertIn("최상위 effort", reason)
        lists["agy"][0].append("gemini-4-hydrogen-xhigh")
        choice, _ = cr.pick_model("agy", tiers(), config(), set(), lists, "무거움", "높음")
        self.assertEqual(choice["model"], "gemini-4-hydrogen-high")

    def test_raised_effort_with_missing_high_cell_goes_to_the_next_tool(self):
        text = TABLE.replace("| Codex | `low` | `medium` | `high` | `-c` |", "| Codex | `low` | `medium` | - | `-c` |")
        choices, skipped = cr.plan_tools(tiers(text), config(), {"anthropic"}, {}, "무거움", "높음")
        self.assertEqual([c["tool"] for c in choices], ["agy"])
        self.assertEqual(choices[0]["effort"], "high")
        self.assertIn("effort 칸 없음", skipped["codex"])

    def test_tier_and_effort_never_go_below_the_floor(self):
        easy = {"review_tier": {"model": "보통", "effort": "보통"}, "reasons": []}
        c = config(effort_base="낮음", effort_raised="낮음")
        self.assertEqual(cr.effort_plan(easy, [{"filename": "a.py", "additions": 1}], c), ("무거움", "보통", "base"))
        self.assertEqual(cr.effort_plan(easy, [{"filename": "src/auth.py"}], c)[:2], ("무거움", "보통"))
        self.assertEqual(cr.effort_plan(easy, [{"filename": "src/auth.py"}], config())[:2], ("무거움", "높음"))

    def test_effort_plan_raises_for_risky_paths_or_large_diffs(self):
        c = config()
        report = {"review_tier": {"model": "무거움", "effort": "높음"}, "reasons": ["민감한 파일: .github/workflows/ci.yml"]}
        self.assertEqual(cr.effort_plan(report, [{"filename": "a.py", "additions": 1}], c),
                         ("무거움", "높음", "risk:workflow"))
        plain = {"review_tier": {"model": "무거움"}, "reasons": ["관리 블록: README.md"]}
        self.assertEqual(cr.effort_plan(plain, [{"filename": "a.py", "additions": 3, "deletions": 2}], c),
                         ("무거움", "보통", "base"))
        self.assertEqual(cr.effort_plan(plain, [{"filename": "a.py", "additions": 900, "deletions": 100}], c),
                         ("무거움", "높음", "lines:1000"))
        self.assertEqual(cr.effort_plan(plain, [{"filename": "src/auth/login.py"}], c)[2], "risk:auth")
        self.assertIsNone(cr.effort_plan({"reasons": []}, [], c)[0])


class ModelCheckTests(unittest.TestCase):
    def choice(self, tool, model, effort="medium", in_model=False):
        return {"tool": tool, "model": model, "effort": effort, "effort_in_model": in_model}

    def test_alias_passes_for_same_series_only(self):
        c = config()
        self.assertEqual(cr.model_check(self.choice("claude", "opus"), ["claude-haiku-4-5", "claude-opus-5-5"], c),
                         ("claude-opus-5-5", None))
        self.assertIn("모델 거부/교체", cr.model_check(self.choice("claude", "opus"), ["claude-fable-6"], c)[1])

    def test_model_is_read_only_from_tool_metadata_fields(self):
        c = config()
        spoof = json.dumps({"structured_output": {"findings": [], "model": "claude-opus-5-5"},
                            "response": json.dumps({"model": "claude-opus-5-5"}), "result": {"model": "x"}})
        self.assertEqual(cr.find_models("claude", spoof, c), [])
        self.assertEqual(cr.find_models("cursor", spoof, c), [])
        self.assertEqual(cr.find_models("claude", json.dumps({"modelUsage": {"claude-opus-5-5": {}}}), c),
                         ["claude-opus-5-5"])
        self.assertEqual(cr.find_models("cursor", '{"type":"system","model":"gpt-6.2-sol"}\n', c), ["gpt-6.2-sol"])
        # Codex·agy는 메타데이터 필드가 없다: 출력에 model이 있어도 읽지 않는다
        self.assertEqual(cr.find_models("codex", '{"type":"turn.started","model":"gpt-6.2-sol"}', c), [])
        self.assertEqual(cr.find_models("agy", json.dumps({"model": "gemini-4-hydrogen-medium"}), c), [])
        # 글 속에서 꺼낸 JSON은 봉투가 아니다
        self.assertEqual(cr.find_models("cursor", 'text {"model": "gpt-6.2-sol"} text', c), [])

    def test_swapped_or_unreported_cursor_model_fails(self):
        c = config()
        ch = self.choice("cursor", "claude-opus-5-5-medium", in_model=True)
        self.assertIn("모델 거부/교체", cr.model_check(ch, ["claude-sonnet-5"], c)[1])
        self.assertEqual(cr.model_check(ch, [], c)[1], "실제 모델을 읽지 못함")
        self.assertEqual(cr.model_check(ch, ["claude-opus-5-5"], c), ("claude-opus-5-5", None))
        self.assertEqual(cr.model_check(self.choice("codex", "gpt-6.2-sol"), [], c), (None, None))


class MarkerAndOutputTests(unittest.TestCase):
    def test_marker_round_trip_only_from_own_account(self):
        body = "x\n" + cr.marker(HEAD, "codex", "openai", "done", tier="무거움", why="risk:auth")
        reviews = [{"user": {"login": "me"}, "body": body}, {"user": {"login": "other"}, "body": body.replace("a", "c")}]
        self.assertEqual(cr.reviewed_heads(reviews, "me"), [(HEAD, "done")])
        forged = cr.sanitize(cr.marker("c" * 40, "x", "y", "done"))
        self.assertEqual(cr.reviewed_heads([{"user": {"login": "me"}, "body": forged}], "me"), [])

    def test_sanitize_mentions_commands_links(self):
        text = cr.sanitize("@coderabbitai hi\n/approve\n![x](http://e/i.png) <!-- y")
        self.assertNotIn("@coderabbitai", text)
        self.assertIn("\\/approve", text)
        self.assertIn("`![x](http://e/i.png)`", text)
        self.assertNotIn("<!--", text)

    def test_validate_drops_out_of_range_and_caps(self):
        findings = [{"path": "a.py", "line": 3, "severity": "P2", "axis": "Spec", "text": f"t{i}", "evidence": "불확실"}
                    for i in range(8)]
        findings += [{"path": "a.py", "line": 99, "severity": "P0", "axis": "Spec", "text": "x", "evidence": "재현함"},
                     {"path": "b.py", "line": 1, "severity": "P1", "axis": "보안", "text": "x", "evidence": "재현함"},
                     {"path": "a.py", "line": 1, "severity": "P1", "axis": "Standards", "text": "y", "evidence": "?"}]
        kept, dropped = cr.validate_findings({"findings": findings}, {"a.py": 10}, config())
        self.assertEqual(dropped, 2)
        self.assertEqual([f["severity"] for f in kept], ["P1"] + ["P2"] * 5)
        self.assertEqual(kept[0]["evidence"], "불확실")
        with self.assertRaises(ValueError):
            cr.validate_findings({"x": 1}, {}, config())

    def test_right_lines_and_comment_kinds(self):
        patch = "@@ -1,3 +1,4 @@\n a\n-b\n+c\n+d\n e\n@@ -10,1 +11,1 @@\n-x\n+y"
        right = cr.right_lines(patch)
        self.assertEqual(right, {1, 2, 3, 4, 11})
        comments = cr.build_comments([{"path": "a", "line": 2, "severity": "P1", "axis": "Spec", "text": "t",
                                       "evidence": "재현함"},
                                      {"path": "a", "line": 7, "severity": "P2", "axis": "Spec", "text": "u",
                                       "evidence": "불확실"}], {"a": right}, "tail")
        self.assertEqual((comments[0]["line"], comments[0]["side"]), (2, "RIGHT"))
        self.assertEqual(comments[1]["subject_type"], "file")
        self.assertTrue(comments[1]["body"].startswith("L7: "))


class RunToolTests(unittest.TestCase):
    choice = {"tool": "claude", "model": "opus", "effort": "medium", "effort_in_model": False, "family": "anthropic"}

    def test_parses_structured_output_and_model(self):
        out = json.dumps({"structured_output": {"findings": [], "model": "x"}, "modelUsage": {"claude-opus-5-5": {}}})

        def run(argv, **kw):
            self.assertNotIn("--dangerously-skip-permissions", argv)
            self.assertEqual(set(kw["env"]) - {"PATH", "HOME", "USER", "LANG", "TMPDIR"}, set())
            self.assertEqual(os.listdir(kw["cwd"]), [])
            return 0, out.encode(), b""
        data, actual, problem = cr.run_tool(self.choice, "p", config(), run)
        self.assertEqual((data, actual, problem), ({"findings": [], "model": "x"}, "claude-opus-5-5", None))

    def test_write_attempt_fails(self):
        def run(argv, **kw):
            Path(kw["cwd"], "x").write_text("y")
            return 0, b'{"findings": []}', b""
        self.assertEqual(cr.run_tool(self.choice, "p", config(), run)[2], "실패(쓰기 시도)")

    def test_agy_prompt_over_the_cap_is_skipped_without_running(self):
        choice = {"tool": "agy", "model": "m", "effort": "high", "effort_in_model": True, "family": "google"}
        ran = []
        problem = cr.run_tool(choice, "x" * 300, config(max_agy_prompt_bytes=100), lambda a, **k: ran.append(a))[2]
        self.assertIn("프롬프트가 커서 건너뜀", problem)
        self.assertEqual(ran, [])

    def test_exit_codes_and_bad_json(self):
        self.assertEqual(cr.run_tool(self.choice, "p", config(), lambda a, **k: (3, b"", b"boom"))[2], "종료 코드 3")
        self.assertEqual(cr.run_tool(self.choice, "p", config(), lambda a, **k: (None, b"", b""))[2], "타임아웃")
        self.assertEqual(cr.run_tool(self.choice, "p", config(), lambda a, **k: (0, b"no json", b""))[2],
                         "JSON 검증 실패")


class FakeGH:
    def __init__(self, routes):
        self.routes, self.calls, self.posts = routes, [], []

    def get(self, path, etag=None, raw=False):
        self.calls.append(path)
        value = self.routes[path.split("?")[0]]
        value = value() if callable(value) else value
        if raw:
            return (200, None, value) if value is not None else (404, None, None)
        return 200, "e", copy.deepcopy(value)

    def get_all(self, path, limit=30):
        return self.get(path)[2]

    def post(self, path, payload):
        self.posts.append((path, payload))
        return {}


class ArgvTests(unittest.TestCase):
    def argv(self, tool, **over):
        choice = {"tool": tool, "model": "m", "effort": "high", "effort_in_model": False, "family": "x"}
        choice.update(over)
        with tempfile.TemporaryDirectory() as tmp:
            aux = Path(tmp)
            (aux / "prompt.txt").write_text("리뷰해라 --mode", encoding="utf-8")
            return cr.build_argv(choice, config(), Path("/w"), aux)

    def test_codex_ignores_user_config_and_stays_read_only(self):
        argv = self.argv("codex")
        self.assertIn("--ignore-user-config", argv)
        self.assertEqual(argv[argv.index("-s") + 1], "read-only")
        pairs = [argv[i + 1] for i, x in enumerate(argv) if x == "-c"]
        self.assertIn("features.shell_tool=false", pairs)
        self.assertIn('web_search="disabled"', pairs)

    def test_agy_prompt_is_the_value_of_p(self):
        argv = self.argv("agy")
        self.assertEqual(argv[argv.index("-p") + 1], "리뷰해라 --mode")
        self.assertEqual(argv[argv.index("--mode") + 1], "plan")
        self.assertIn("--sandbox", argv)
        self.assertEqual(argv[argv.index("--output-format") + 1], "json")
        self.assertNotIn("--effort", self.argv("agy", effort_in_model=True))

    def test_agy_gets_no_stdin_and_reads_structured_output_or_response(self):
        choice = {"tool": "agy", "model": "m", "effort": "high", "effort_in_model": True, "family": "google"}
        seen = {}

        def run(argv, input=None, **kw):
            seen["input"] = input
            return 0, json.dumps(seen["out"]).encode(), b""
        seen["out"] = {"structured_output": {"findings": [1]}, "response": "x", "status": "ok"}
        self.assertEqual(cr.run_tool(choice, "p", config(), run)[0], {"findings": [1]})
        self.assertIsNone(seen["input"])
        seen["out"] = {"response": json.dumps({"findings": [2]}), "status": "ok"}
        self.assertEqual(cr.run_tool(choice, "p", config(), run)[0], {"findings": [2]})

    def test_isolated_tools_default_is_codex_only_and_validated(self):
        self.assertEqual(cr.DEFAULT_CONFIG["isolated_tools"], ["codex"])
        with self.assertRaises(cr.ConfigError):
            config(isolated_tools=["nope"])


class JobTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.table = Path(self.tmp.name) / "tiers.md"
        self.table.write_text(TABLE, encoding="utf-8")
        self.clock = [1_000_000.0]
        self.pr = {"head": {"sha": HEAD, "ref": "claude/x", "repo": {"full_name": "o/r"}},
                   "base": {"sha": BASE, "repo": {"full_name": "o/r"}}, "state": "open", "draft": False,
                   "html_url": "https://github.com/o/r/pull/1", "body": "완료 기준: 된다"}
        self.grade = "어려움"
        self.routes = {
            "search/issues": {"items": [{"repository_url": "https://api.github.com/repos/o/r", "number": 1}]},
            "user": {"login": "me"},
            "repos/o/r/pulls/1": lambda: self.pr,
            "repos/o/r/contents/.baseline/baseline.py": b"print()",
            "repos/o/r/contents/REVIEW.md": b"# REVIEW",
            "repos/o/r/pulls/1/reviews": [],
            "repos/o/r/pulls/1/commits": [commit("x\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")],
            "repos/o/r/pulls/1/files": [{"filename": "a.py", "status": "modified", "additions": 2, "deletions": 0,
                                         "patch": "@@ -1,1 +1,3 @@\n a\n+b\n+c"}],
            "repos/o/r/contents/a.py": {"type": "file", "size": 6, "content": "YQpiCmMK"},
        }
        self.cli = []
        self.envs = []
        self.trusted = Path(self.tmp.name) / "trusted" / "baseline.py"
        self.trusted.parent.mkdir()
        self.trusted.write_bytes(b"# trusted\n")
        self.token = ""
        self.codex_text = "b가 틀렸다 @someone"

    def fake_run(self, argv, input=None, cwd=None, env=None, timeout=None):
        self.cli.append(list(argv))
        self.envs.append((list(argv), env))
        downloaded = self.routes["repos/o/r/contents/.baseline/baseline.py"]
        for arg in argv:  # GitHub에서 받은 파일은 어떤 명령의 인자로도 쓰지 않는다
            try:
                is_file = "\n" not in arg and Path(arg).is_file()
            except OSError:
                is_file = False
            if is_file:
                self.assertNotEqual(Path(arg).read_bytes(), downloaded)
        if argv[:3] == ["gh", "auth", "token"]:
            return 0, (self.token + "\n").encode(), b""
        if argv[0] == sys.executable:
            self.assertEqual(argv[2], str(self.trusted))
            return 0, json.dumps({"head": HEAD, "grade": self.grade, "reasons": [],
                                  "review_tier": {"model": "무거움", "effort": "높음"}}).encode(), b""
        if argv[:3] == ["codex", "debug", "models"]:
            return 0, json.dumps({"models": [{"slug": "gpt-6.2-sol", "supported_reasoning_levels": [
                "low", "medium", "high", "xhigh", "max", "ultra"]}]}).encode(), b""
        if argv[0] == "codex" and "exec" in argv:
            if getattr(self, "codex_fails", False) or "codex" in getattr(self, "failing", ()):
                return 1, b"", b"boom"
            Path(argv[argv.index("-o") + 1]).write_text(json.dumps({"findings": [
                {"path": getattr(self, "codex_path", "a.py"), "line": 2, "severity": "P1", "axis": "Spec",
                 "text": self.codex_text,
                 "evidence": "재현함"}], "model": "gpt-6.2-sol"}))
            return 0, b'{"type":"turn.started","model":"gpt-6.2-sol"}\n', b""
        if argv[0] in getattr(self, "failing", ()) and ("-p" in argv or "exec" in argv):
            return 1, b"", b"boom"
        if argv[0] == "claude" and "-p" in argv:
            return 0, json.dumps({"structured_output": {"findings": []}, "modelUsage": {"claude-opus-5-5": {}}}
                                 ).encode(), b""
        if argv[0] == "agy" and "-p" in argv:
            return 0, json.dumps({"structured_output": {"findings": []}, "response": "x", "status": "ok",
                                 "usage": {}}).encode(), b""
        return 0, b"", b""

    def job(self, gh=None, dry=False, **over):
        over.setdefault("isolated_tools", getattr(self, "isolated", ["codex"]))
        c = config(owners=["o"], tier_table=str(self.table), **over)
        self.gh = gh or FakeGH(self.routes)
        self.state = getattr(self, "state", {})
        self.logs = getattr(self, "logs", [])
        return cr.Job(c, self.state, self.gh, self.fake_run, lambda: self.clock[0], self.logs.append, "지시", dry,
                      (self.trusted, cr.sha256_file(self.trusted)))

    def stable(self):
        job = self.job()
        self.assertIn("새 head", job.run_once()[0])
        self.clock[0] += 601
        return self.job()

    def test_nothing_changed_costs_one_search(self):
        self.routes["search/issues"] = {"items": []}
        job = self.job()
        self.assertEqual(job.run_once(), ["변경 없음"])
        self.assertEqual(self.gh.calls, ["search/issues?" + self.gh.calls[0].split("?", 1)[1]])

    def test_pr_whose_first_fetch_failed_is_retried_without_a_new_search_hit(self):
        def broken():
            raise cr.GhError("gh api repos/o/r/pulls/1: 502")
        self.routes["repos/o/r/pulls/1"] = broken
        self.assertIn("오류", self.job().run_once()[0])
        self.routes["search/issues"] = {"items": []}
        self.routes["repos/o/r/pulls/1"] = lambda: self.pr
        self.assertIn("새 head", self.job().run_once()[0])

    def test_new_head_waits_until_stable(self):
        job = self.job()
        job.run_once()
        self.clock[0] += 300
        self.assertIn("head 안정 대기", self.job().run_once()[0])
        self.assertEqual(self.gh.posts, [])

    def test_hard_pr_gets_one_inline_comment_review(self):
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            result = self.stable().run_once()
        self.assertIn("리뷰 올림(codex, 지적 1개)", result[0])
        (path, payload), = self.gh.posts
        self.assertEqual((path, payload["event"], payload["commit_id"]), ("repos/o/r/pulls/1/reviews", "COMMENT", HEAD))
        self.assertEqual(payload["comments"][0]["line"], 2)
        self.assertIn("@​someone", payload["comments"][0]["body"])
        self.assertIn("무거움·effort medium(base)", payload["comments"][0]["body"])
        self.assertEqual(cr.reviewed_heads([{"user": {"login": "me"}, "body": payload["body"]}], "me"), [(HEAD, "done")])
        self.assertIn("implementer=anthropic", payload["body"])
        self.assertIn("모델 검증 불가: CLI가 모델을 내지 않는다", payload["body"])
        self.assertEqual(self.job().run_once()[0], "o/r#1: 이미 끝남")

    def test_preflight_runs_only_the_trusted_copy_with_a_minimal_env(self):
        extra = {"GH_TOKEN": "x", "OPENAI_API_KEY": "y", "AWS_SECRET_ACCESS_KEY": "z", "GH_CONFIG_DIR": "/g"}
        with mock.patch.dict(os.environ, extra), mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            self.assertIn("리뷰 올림", self.stable().run_once()[0])
        preflights = [a for a in self.cli if a[0] == sys.executable]
        self.assertEqual([a[2] for a in preflights], [str(self.trusted)])
        base = {"PATH", "HOME", "USER", "LANG", "TMPDIR"}
        for argv, env in self.envs:
            gh_like = argv[0] in ("gh", sys.executable)
            self.assertLessEqual(set(env), base | ({"GH_CONFIG_DIR", "XDG_CONFIG_HOME"} if gh_like else set()), argv)
        self.assertTrue(any(env.get("GH_CONFIG_DIR") == "/g" for argv, env in self.envs if argv[0] == sys.executable))

    def test_changed_trusted_copy_is_not_run(self):
        job = self.stable()
        self.trusted.write_bytes(b"# changed\n")
        self.assertIn("preflight 다시(신뢰한 baseline.py 해시 불일치)", job.run_once()[0])
        self.assertEqual([a for a in self.cli if a[0] == sys.executable], [])
        self.assertEqual(self.gh.posts, [])

    def test_secret_pattern_in_output_posts_nothing(self):
        self.codex_text = "키가 보인다 ghp_" + "A" * 36
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            result = self.stable().run_once()
        self.assertIn("failed: 출력 검사 실패", result[0])
        self.assertEqual(self.gh.posts, [])
        self.assertEqual(self.state["prs"]["o/r#1"]["result"]["reason"], "출력 검사 실패")
        self.assertFalse(any("ghp_" in line for line in self.logs))
        self.assertTrue(any("출력 검사 실패. 올리지 않는다" in line for line in self.logs))
        self.assertFalse(any("github_token" in line or "generic_secret" in line for line in self.logs))

    def test_gh_auth_token_value_in_output_posts_nothing_and_is_not_logged(self):
        self.token = "plainTokenValue12345"
        self.codex_text = f"값 {self.token} 이 있다"
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            result = self.stable().run_once()
        self.assertIn("failed: 출력 검사 실패", result[0])
        self.assertEqual(self.gh.posts, [])
        self.assertFalse(any(self.token in line for line in self.logs))
        self.assertEqual(len([a for a in self.cli if a[:3] == ["gh", "auth", "token"]]), 1)

    def test_secret_patterns(self):
        for text in ("gho_" + "b" * 36, "github_pat_" + "c" * 40, "sk-proj-" + "d" * 40, "AKIA" + "E" * 16,
                     "-----BEGIN OPENSSH PRIVATE KEY-----", "api_key = '" + "f0" * 20 + "'",
                     "password: " + "Zm9v" * 10):
            self.assertTrue(cr.secret_hits([text]), text)
        self.assertEqual(cr.secret_hits(["head " + "a" * 40, cr.marker(HEAD, "codex", "openai", "done")]), 0)
        self.assertIsInstance(cr.secret_hits(["gho_" + "b" * 36]), int)

    def test_second_tool_only_when_first_fails_and_one_review(self):
        self.codex_fails = True
        self.isolated = ["codex", "agy"]
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            result = self.stable().run_once()
        self.assertIn("리뷰 올림(agy, 지적 0개)", result[0])
        self.assertEqual(len(self.gh.posts), 1)
        self.assertIn("건너뛴 도구 codex: 종료 코드 1", self.gh.posts[0][1]["body"])

    def test_third_tool_runs_when_the_first_two_fail(self):
        self.routes["repos/o/r/pulls/1/commits"] = [commit("fix")]
        self.pr["head"]["ref"] = "fix"
        self.failing = ("codex", "agy")
        self.isolated = ["codex", "agy", "claude"]
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            result = self.stable().run_once()
        self.assertIn("리뷰 올림(claude, 지적 0개)", result[0])
        ran = [a[0] for a in self.cli if a[0] in ("codex", "agy", "claude") and ("-p" in a or "exec" in a)]
        self.assertEqual(ran, ["codex", "agy", "claude"])
        self.assertEqual(len(self.gh.posts), 1)

    def test_three_failing_tools_all_run_then_retry(self):
        self.routes["repos/o/r/pulls/1/commits"] = [commit("fix")]
        self.pr["head"]["ref"] = "fix"
        self.failing = ("codex", "agy", "claude")
        self.isolated = ["codex", "agy", "claude"]
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            result = self.stable().run_once()
        self.assertIn("도구 실패, 다음 실행에서 다시(1)", result[0])
        ran = [a[0] for a in self.cli if a[0] in ("codex", "agy", "claude") and ("-p" in a or "exec" in a)]
        self.assertEqual(ran, ["codex", "agy", "claude"])
        self.assertEqual(self.gh.posts, [])

    def test_tool_not_in_isolated_tools_is_skipped_even_when_logged_in(self):
        job = self.job(priority=["agy"])  # isolated_tools 기본은 codex뿐
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            job.run_once()
            self.clock[0] += 601
            result = self.job(priority=["agy"]).run_once()
        self.assertEqual([a for a in self.cli if a[0] == "agy" and "-p" in a], [])
        self.assertIn("agy: 격리 미확인(사용자 MCP·훅)", self.gh.posts[0][1]["body"])
        self.assertIn("skipped", result[0])

    def test_no_other_family_tool_posts_skipped_without_same_family_fallback(self):
        with mock.patch.object(cr.shutil, "which", return_value=None):
            result = self.stable().run_once()
        self.assertIn("skipped", result[0])
        body = self.gh.posts[0][1]["body"]
        self.assertIn("status=skipped", body)
        self.assertIn("codex: CLI 없음", body)
        self.assertEqual([a for a in self.cli if "-p" in a or "exec" in a], [])  # 같은 패밀리로 대신 돌리지 않는다

    def test_easy_pr_is_not_reviewed_unless_switched_on(self):
        self.grade = "쉬움"
        self.assertIn("대상 아님(등급 쉬움)", self.stable().run_once()[0])
        self.assertEqual(self.gh.posts, [])

    def test_head_change_before_posting_posts_nothing(self):
        job = self.stable()
        moved = dict(self.pr, head=dict(self.pr["head"], sha="c" * 40))
        calls = {"n": 0}

        def pr():
            calls["n"] += 1
            return self.pr if calls["n"] == 1 else moved
        self.routes["repos/o/r/pulls/1"] = pr
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            self.assertIn("게시 직전 head 바뀜", job.run_once()[0])
        self.assertEqual(self.gh.posts, [])

    def test_search_moves_last_search_only_after_every_page(self):
        def search(total):
            def get(path, etag=None, raw=False):
                if path.startswith("search/issues"):
                    page = int(path.rsplit("page=", 1)[1])
                    count = max(0, min(100, total - (page - 1) * 100))
                    return 200, "e", {"total_count": total, "items": [
                        {"repository_url": "https://api.github.com/repos/o/r", "number": 1000 + page * 100 + i}
                        for i in range(count)]}
                raise cr.GhError("not here")
            gh = FakeGH(self.routes)
            gh.get = get
            return gh
        self.job(gh=search(150)).run_once()
        self.assertEqual(self.state["last_search"], self.clock[0])
        self.assertEqual(len(self.state["prs"]), 150)
        self.state.clear()
        self.job(gh=search(1500)).run_once()  # 검색 API가 주는 1000개를 넘으면 검색 시각을 앞당기지 않는다
        self.assertNotIn("last_search", self.state)

    def test_all_invalid_findings_count_as_a_tool_failure(self):
        self.routes["repos/o/r/pulls/1/commits"] = [commit("fix")]
        self.pr["head"]["ref"] = "fix"
        self.codex_path = "not-in-diff.py"
        self.isolated = ["codex", "claude"]
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            result = self.stable().run_once()
        self.assertIn("리뷰 올림(claude, 지적 0개)", result[0])
        (_, payload), = self.gh.posts
        self.assertIn("건너뛴 도구 codex: 지적 1개가 모두 형식·범위 밖", payload["body"])

    def test_truncated_compare_falls_back_to_all_files(self):
        job = self.job()
        files = self.routes["repos/o/r/pulls/1/files"]
        self.routes["repos/o/r/compare/" + "c" * 40 + "..." + HEAD] = {
            "status": "ahead", "files": [dict(files[0], filename=f"f{i}.py") for i in range(300)]}
        kept, _, _, _, scope = job.context("o/r", {"head": HEAD, "base": BASE}, files, "c" * 40)
        self.assertEqual([f["filename"] for f in kept], ["a.py"])
        self.assertNotIn("직전 리뷰 head", scope)

    def test_fallback_posting_marks_done_only_after_every_file_comment(self):
        self.routes["repos/o/r/pulls/1/files"][0]["patch"] = "@@ -2,0 +3,1 @@\n+c"  # 2번 줄은 파일 댓글이 된다
        posts, fail = [], {"comments": 1}

        class Flaky(FakeGH):
            def post(self, path, payload):
                if path.endswith("/reviews") and any("line" not in c for c in payload.get("comments", [])):
                    raise cr.GhError("file comments not allowed in a review")
                if path.endswith("/comments") and fail["comments"]:
                    fail["comments"] -= 1
                    raise cr.GhError("502")
                posts.append((path, payload))
                return {}
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            self.stable()
            self.assertIn("오류", self.job(gh=Flaky(self.routes)).run_once()[0])
            self.assertEqual(posts, [])  # done 표식이 든 리뷰는 아직 올리지 않았다
            self.assertNotIn(HEAD, self.state["prs"]["o/r#1"].get("done", []))
            ran = len([a for a in self.cli if a[0] == "codex" and "exec" in a])
            result = self.job(gh=Flaky(self.routes)).run_once()
        self.assertIn("리뷰 올림(codex, 지적 1개)", result[0])
        self.assertEqual(len([a for a in self.cli if a[0] == "codex" and "exec" in a]), ran)  # 도구를 다시 부르지 않는다
        self.assertEqual([p for p, _ in posts], ["repos/o/r/pulls/1/comments", "repos/o/r/pulls/1/reviews"])
        self.assertIn("status=done", posts[1][1]["body"])
        self.assertNotIn("pending", self.state["prs"]["o/r#1"])

    def test_dry_run_calls_no_agent_cli_and_posts_nothing(self):
        result = self.job(dry=True).run_once()
        self.assertIn("도구 순서 codex(gpt-6.2-sol, medium)", result[0])
        self.assertEqual(self.gh.posts, [])
        self.assertEqual([a for a in self.cli if a[0] != sys.executable], [])


class GitHubTests(unittest.TestCase):
    def test_etag_and_not_modified(self):
        seen = []

        def run(argv, **kw):
            seen.append(argv)
            if any(a.startswith("If-None-Match") for a in argv):
                return 1, b"HTTP/2.0 304 Not Modified\r\nEtag: \"x\"\r\n\r\n", b"gh: HTTP 304"
            return 0, b"HTTP/2.0 200 OK\r\nEtag: \"x\"\r\n\r\n{\"a\": 1}", b""
        gh = cr.GitHub(run)
        self.assertEqual(gh.get("repos/o/r/pulls/1"), (200, '"x"', {"a": 1}))
        self.assertEqual(gh.get("repos/o/r/pulls/1", etag='"x"'), (304, '"x"', None))
        with self.assertRaises(cr.GhError):
            cr.GitHub(lambda a, **k: (1, b"HTTP/2.0 500 x\r\n\r\n", b"err")).get("x")


class InstallTests(unittest.TestCase):
    def test_plists_pin_hashes_and_interval(self):
        paths = cr.default_paths("/Users/u")
        plists = cr.build_plists(paths, "/s/cross_review.py", "1" * 64, "2" * 64, "/s/tier_refresh.py", "3" * 64, 600,
                                 "4" * 64, "/c/cross-review.json")
        job = plists[cr.LABEL]
        self.assertEqual(job["ProgramArguments"], ["/usr/bin/python3", "-I", "/s/cross_review.py", "--config",
                                                   "/c/cross-review.json", "run", "--sha256", "1" * 64,
                                                   "--prompt-sha256", "2" * 64, "--baseline-sha256", "4" * 64])
        refresh = plists[cr.REFRESH_LABEL]["ProgramArguments"]
        self.assertEqual(refresh[refresh.index("--config") + 1], "/c/cross-review.json")
        self.assertEqual((job["StartInterval"], job["RunAtLoad"]), (600, True))
        self.assertTrue(job["EnvironmentVariables"]["PATH"].startswith("/opt/homebrew/bin:/Users/u/.local/bin"))
        self.assertIn("--lib-sha256", plists[cr.REFRESH_LABEL]["ProgramArguments"])
        plistlib.dumps(job)

    def test_install_copies_the_trusted_baseline_and_pins_its_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = cr.default_paths(tmp)
            cfg = Path(tmp) / "c.json"
            table = Path(tmp) / "t.md"
            table.write_text(TABLE, encoding="utf-8")
            cfg.write_text(json.dumps({"owners": ["o"], "tier_table": str(table)}), encoding="utf-8")
            args = mock.Mock(config=str(cfg))
            with mock.patch("builtins.print"):
                self.assertEqual(cr.cmd_install(args, run=lambda a, **k: (0, b"", b""), paths=paths), 0)
            copied = paths["support"] / "baseline.py"
            self.assertEqual(copied.read_bytes(), (ROOT / "baseline.py").read_bytes())
            with open(paths["agents"] / f"{cr.LABEL}.plist", "rb") as f:
                argv = plistlib.load(f)["ProgramArguments"]
            self.assertEqual(argv[argv.index("--baseline-sha256") + 1], cr.sha256_file(copied))

    def test_install_fails_when_a_job_does_not_register_and_status_tells_them_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = cr.default_paths(tmp)
            cfg = Path(tmp) / "c.json"
            table = Path(tmp) / "t.md"
            table.write_text(TABLE, encoding="utf-8")
            cfg.write_text(json.dumps({"owners": ["o"], "tier_table": str(table)}), encoding="utf-8")

            def run(argv, **kw):
                failing = argv[:2] in (["launchctl", "bootstrap"], ["launchctl", "print"]) and \
                    cr.REFRESH_LABEL in argv[-1]
                return (5 if failing else 0), b"", b"no"
            with mock.patch("builtins.print"):
                self.assertEqual(cr.cmd_install(mock.Mock(config=str(cfg)), run=run, paths=paths), 1)
            with mock.patch("builtins.print") as printed:
                cr.cmd_status(mock.Mock(), paths=paths, run=run)
            lines = [c.args[0] for c in printed.call_args_list]
            self.assertIn(f"{cr.LABEL}: 설치됨(등록됨)", lines)
            self.assertIn(f"{cr.REFRESH_LABEL}: plist만 있음(등록 안 됨)", lines)

    def test_run_refuses_a_changed_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = mock.Mock(sha256="0" * 64, prompt_sha256=None, config=None)
            self.assertEqual(cr.cmd_run(args, run=None, paths=cr.default_paths(tmp)), 1)

    def test_second_lock_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = cr.acquire_lock(Path(tmp) / "lock")
            self.assertIsNotNone(first)
            import subprocess
            code = subprocess.run([sys.executable, "-c", "import fcntl,sys; f=open(sys.argv[1],'a+');\n"
                                   "try:\n fcntl.flock(f, fcntl.LOCK_EX|fcntl.LOCK_NB); sys.exit(0)\n"
                                   "except OSError: sys.exit(3)", str(Path(tmp) / "lock")]).returncode
            first.close()
            self.assertEqual(code, 3)


class ConfigTests(unittest.TestCase):
    def test_example_config_loads_and_overlapping_prefixes_fail(self):
        cr.load_config(TOOL_DIR / "config.example.json")
        with self.assertRaises(cr.ConfigError):
            config(families={"a": ["gem"], "b": ["gemini"]})
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "c.json"
            bad.write_text('{"nope": 1}')
            with self.assertRaises(cr.ConfigError):
                cr.load_config(bad)
            for text, where in (('{"priority": null}', "priority"), ('{"families": {"x": "gpt-"}}', "families.x"),
                                ('{"max_rounds": "3"}', "max_rounds"),
                                ('{"series": {"x": {"rank": ["a"]}}}', "series.x.pattern")):
                bad.write_text(text)
                with self.assertRaises(cr.ConfigError) as caught:
                    cr.load_config(bad)
                self.assertIn(where, str(caught.exception))


class TierRefreshTests(unittest.TestCase):
    docs = {"https://docs.example/models": "gpt-6.3-sol gpt-6.2-sol claude-opus-5-6"}

    def lists(self, codex=("gpt-6.2-sol", "gpt-6.3-sol", "gpt-6.4-astra"), cursor=()):
        return {"codex": (list(codex), {}), "cursor": (list(cursor), {})}

    def test_same_series_bump_is_applied_with_date(self):
        t = tiers()
        edits, notes = tr.refresh_plan(cr, t, self.lists(), self.docs, config())
        self.assertIn(("Codex", "무거움", "gpt-6.2-sol", "gpt-6.3-sol"), edits)
        self.assertNotIn("gpt-6.4-astra", str(edits))
        text = tr.apply_edits(TABLE, t, edits, "2026-12-07")
        self.assertIn("| Codex | `gpt-6.2-luna` | `gpt-6.3-sol` | `gpt-6.3-sol` |", text)
        self.assertIn("## 출처(2026-12-07 확인)", text)

    def test_candidate_missing_from_docs_or_ambiguous_only_notifies(self):
        edits, notes = tr.refresh_plan(cr, tiers(), self.lists(codex=("gpt-6.2-sol", "gpt-6.5-sol")), self.docs,
                                       config())
        self.assertEqual([e for e in edits if e[0] == "Codex"], [])
        self.assertTrue(any("문서에 없다" in n for n in notes))

    def test_effort_suffixed_cells_bump_and_keep_the_placeholder(self):
        cursor = ["claude-opus-5-5-high", "claude-opus-5-6-high", "claude-opus-5-6-max", "claude-fable-6-high"]
        edits, _ = tr.refresh_plan(cr, tiers(), self.lists(codex=(), cursor=cursor), self.docs, config())
        self.assertIn(("Cursor", "무거움", "claude-opus-5-5-<effort>", "claude-opus-5-6-<effort>"), edits)

    def test_top_cell_in_table_blocks_all_edits(self):
        text = TABLE.replace("| `opus` |", "| `claude-fable-6` |")
        edits, notes = tr.refresh_plan(cr, tiers(text), self.lists(), self.docs, config())
        self.assertEqual(edits, [])
        self.assertIn("최상위 계열", notes[0])

    def test_unknown_new_series_only_notifies_with_where_seen(self):
        lists = self.lists(codex=("gpt-6.2-sol", "gpt-7.0-nova"))
        edits, notes = tr.refresh_plan(cr, tiers(), lists, self.docs, config())
        note = [n for n in notes if "새 계열 nova" in n]
        self.assertEqual(len(note), 1)
        self.assertIn("codex 목록", note[0])
        self.assertIn("Codex=gpt-6.2-sol", note[0])
        self.assertNotIn("nova", str(edits))

    def test_top_effort_cell_is_reported_not_edited(self):
        text = TABLE.replace("| agy | `low` | `medium` | `high` |", "| agy | `low` | `medium` | `xhigh` |")
        lists = {"agy": ([f"gemini-4-hydrogen-{e}" for e in ("low", "medium", "high", "xhigh")], {})}
        edits, notes = tr.refresh_plan(cr, tiers(text), lists, {}, config())
        self.assertTrue(any("최상위 단계(xhigh)" in n for n in notes))
        self.assertEqual(edits, [])

    def test_docs_must_name_the_candidate_as_a_whole_token(self):
        docs = {"https://docs.example/models": "gpt-6.3-sol-preview gpt-6.2-sol"}
        edits, notes = tr.refresh_plan(cr, tiers(), self.lists(), docs, config())
        self.assertEqual([e for e in edits if e[0] == "Codex"], [])
        self.assertTrue(any("gpt-6.3-sol가 codex 목록에만 있고 문서에 없다" in n for n in notes))
        docs = {"https://docs.example/models": "Use gpt-6.3-sol."}
        edits, _ = tr.refresh_plan(cr, tiers(), self.lists(), docs, config())
        self.assertIn(("Codex", "무거움", "gpt-6.2-sol", "gpt-6.3-sol"), edits)

    def test_bump_that_loses_an_effort_column_only_notifies(self):
        old = [f"gemini-4-hydrogen-{e}" for e in ("low", "medium", "high", "xhigh")]
        docs = {"https://docs.example/models": "gemini-5-hydrogen"}
        lists = {"agy": (old + ["gemini-5-hydrogen-high"], {})}
        edits, notes = tr.refresh_plan(cr, tiers(), lists, docs, config())
        self.assertEqual([e for e in edits if e[0] == "agy"], [])
        self.assertTrue(any("effort" in n and "열을 쓸 수 없다" in n for n in notes))
        lists = {"agy": (old + [f"gemini-5-hydrogen-{e}" for e in ("low", "medium", "high", "xhigh")], {})}
        edits, _ = tr.refresh_plan(cr, tiers(), lists, docs, config())
        self.assertIn(("agy", "무거움", "gemini-4-hydrogen-<effort>", "gemini-5-hydrogen-<effort>"), edits)

    def test_strip_effort_uses_the_shared_effort_order(self):
        self.assertEqual(tr.strip_effort("m-1-high", cr.EFFORT_ORDER), "m-1")
        self.assertIsNone(tr.strip_effort("m-1-turbo", cr.EFFORT_ORDER))

    def test_table_changed_after_reading_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "model-tiers.md"
            table.write_text("owner edit", encoding="utf-8")
            with self.assertRaises(tr.TableChanged):
                tr.write_table(table, "new", original="old")
            self.assertEqual(table.read_text(encoding="utf-8"), "owner edit")
            self.assertEqual(list(Path(tmp).glob("*.bak")), [])

    def test_write_keeps_a_symlink_and_the_file_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "real" / "model-tiers.md"
            real.parent.mkdir()
            real.write_text("old", encoding="utf-8")
            os.chmod(real, 0o640)
            link = Path(tmp) / "model-tiers.md"
            link.symlink_to(real)
            tr.write_table(link, "new")
            self.assertTrue(link.is_symlink())
            self.assertEqual(real.read_text(encoding="utf-8"), "new")
            self.assertEqual(real.stat().st_mode & 0o777, 0o640)
            self.assertEqual(len(list(real.parent.glob("model-tiers.md.*.bak"))), 1)

    def test_backup_keeps_ten(self):
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "model-tiers.md"
            table.write_text("x")
            for i in range(12):
                tr.backup(table, stamp=f"20261201-0000{i:02d}")
            self.assertEqual(len(list(Path(tmp).glob("model-tiers.md.*.bak"))), 10)


if __name__ == "__main__":
    unittest.main()
