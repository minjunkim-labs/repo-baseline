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
        families, _, status = cr.implementer_families(pr, commits, config(), tiers())
        self.assertEqual((families, status), ({"anthropic", "openai"}, "ok"))

    def test_cursor_trailer_model_names_the_family(self):
        commits = [commit("x\n\nCo-Authored-By: Cursor gpt-6.2-sol <cursoragent@cursor.com>")]
        families, notes, status = cr.implementer_families({"ref": "fix", "body": ""}, commits, config(), tiers())
        self.assertEqual((families, status), ({"openai"}, "ok"))
        self.assertEqual(notes, [])

    def test_cursor_without_model_widens_to_its_heavy_cell_family(self):
        commits = [commit("x\n\nCo-Authored-By: Cursor <cursoragent@cursor.com>")]
        families, notes, status = cr.implementer_families({"ref": "cursor/a", "body": ""}, commits, config(), tiers())
        self.assertEqual((families, status), ({"anthropic"}, "ok"))
        self.assertIn("Cursor 구현, 모델 미상", notes)

    def test_human_commits_exclude_nothing(self):
        families, notes, status = cr.implementer_families(
            {"ref": "fix", "body": ""}, [commit("fix"), commit("bump", "dependabot[bot]", "Bot")], config(), tiers())
        self.assertEqual((families, status), (set(), "ok"))
        self.assertEqual(notes, ["구현자: 에이전트 신호 없음"])

    def test_unknown_author_or_bot_is_unknown(self):
        for c in (commit("fix", login=None), commit("fix", "mystery[bot]", "Bot")):
            self.assertEqual(cr.implementer_families({"ref": "x", "body": ""}, [c], config(), tiers())[2], "unknown")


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

    def test_raised_effort_falls_back_to_base_when_high_is_the_top(self):
        lists = {"agy": (["gemini-4-hydrogen-low", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-high"], {})}
        choice, _ = cr.pick_model("agy", tiers(), config(), set(), lists, "무거움", "높음", "보통")
        self.assertEqual(choice["model"], "gemini-4-hydrogen-medium")
        lists["agy"][0].append("gemini-4-hydrogen-xhigh")
        choice, _ = cr.pick_model("agy", tiers(), config(), set(), lists, "무거움", "높음", "보통")
        self.assertEqual(choice["model"], "gemini-4-hydrogen-high")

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

    def fake_run(self, argv, input=None, cwd=None, env=None, timeout=None):
        self.cli.append(list(argv))
        if argv[0] == sys.executable:
            return 0, json.dumps({"head": HEAD, "grade": self.grade, "reasons": [],
                                  "review_tier": {"model": "무거움", "effort": "높음"}}).encode(), b""
        if argv[:3] == ["codex", "debug", "models"]:
            return 0, json.dumps({"models": [{"slug": "gpt-6.2-sol", "supported_reasoning_levels": [
                "low", "medium", "high", "xhigh", "max", "ultra"]}]}).encode(), b""
        if argv[0] == "codex" and "exec" in argv:
            if getattr(self, "codex_fails", False):
                return 1, b"", b"boom"
            Path(argv[argv.index("-o") + 1]).write_text(json.dumps({"findings": [
                {"path": "a.py", "line": 2, "severity": "P1", "axis": "Spec", "text": "b가 틀렸다 @someone",
                 "evidence": "재현함"}], "model": "gpt-6.2-sol"}))
            return 0, b'{"type":"turn.started","model":"gpt-6.2-sol"}\n', b""
        if argv[0] == "agy" and "-p" in argv:
            return 0, json.dumps({"structured_output": {"findings": []}, "response": "x", "status": "ok",
                                 "usage": {}}).encode(), b""
        return 0, b"", b""

    def job(self, gh=None, dry=False, **over):
        over.setdefault("isolated_tools", getattr(self, "isolated", ["codex"]))
        c = config(owners=["o"], tier_table=str(self.table), **over)
        self.gh = gh or FakeGH(self.routes)
        self.state = getattr(self, "state", {})
        return cr.Job(c, self.state, self.gh, self.fake_run, lambda: self.clock[0], lambda m: None, "지시", dry)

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
        self.assertEqual(self.job().run_once()[0], "o/r#1: 이미 끝남")

    def test_second_tool_only_when_first_fails_and_one_review(self):
        self.codex_fails = True
        self.isolated = ["codex", "agy"]
        with mock.patch.object(cr.shutil, "which", return_value="/bin/x"):
            result = self.stable().run_once()
        self.assertIn("리뷰 올림(agy, 지적 0개)", result[0])
        self.assertEqual(len(self.gh.posts), 1)
        self.assertIn("건너뛴 도구 codex: 종료 코드 1", self.gh.posts[0][1]["body"])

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
        plists = cr.build_plists(paths, "/s/cross_review.py", "1" * 64, "2" * 64, "/s/tier_refresh.py", "3" * 64, 600)
        job = plists[cr.LABEL]
        self.assertEqual(job["ProgramArguments"], ["/usr/bin/python3", "-I", "/s/cross_review.py", "run", "--sha256",
                                                   "1" * 64, "--prompt-sha256", "2" * 64])
        self.assertEqual((job["StartInterval"], job["RunAtLoad"]), (600, True))
        self.assertTrue(job["EnvironmentVariables"]["PATH"].startswith("/opt/homebrew/bin:/Users/u/.local/bin"))
        self.assertIn("--lib-sha256", plists[cr.REFRESH_LABEL]["ProgramArguments"])
        plistlib.dumps(job)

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

    def test_backup_keeps_ten(self):
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "model-tiers.md"
            table.write_text("x")
            for i in range(12):
                tr.backup(table, stamp=f"20261201-0000{i:02d}")
            self.assertEqual(len(list(Path(tmp).glob("model-tiers.md.*.bak"))), 10)


if __name__ == "__main__":
    unittest.main()
