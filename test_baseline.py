"""baseline.py v2 tests. The seam is the command line: init a temporary repo, then run the copy in .baseline/."""
import ast
import hashlib
import json
import os
import random
import re
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REAL_RUN = subprocess.run  # tests patch subprocess.run; git still runs for real
ROOT = Path(__file__).resolve().parent
CORE_GA = (ROOT / "core/.gitattributes").read_bytes()  # the core lines every repo starts .gitattributes with
sys.path.insert(0, str(ROOT))
# Classes that run git or baseline.py for real take about 4 minutes; they run in CI (which sets CI) or on request.
slow = unittest.skipUnless(os.environ.get("CI") or os.environ.get("BASELINE_SLOW_TESTS"),
                           "느린 테스트: CI나 BASELINE_SLOW_TESTS=1에서 돈다")


def cli(*args, script=ROOT / "baseline.py", cwd=None):
    return subprocess.run([sys.executable, "-I", str(script), *map(str, args)],
                          cwd=cwd, capture_output=True, text=True)


@slow
class InitCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.copy = self.repo / ".baseline/baseline.py"

    def tearDown(self):
        self.tmp.cleanup()

    def init(self):
        result = cli("init", self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def check(self):
        return cli("check", script=self.copy)

    def assertCheck(self, code, contains=""):
        result = self.check()
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(contains, result.stderr)

    def edit(self, rel, old, new):
        path = self.repo / rel
        data = path.read_text(encoding="utf-8")
        self.assertIn(old, data)
        path.write_text(data.replace(old, new, 1), encoding="utf-8")

    def write_commands(self, **changes):
        path = self.repo / ".baseline/commands.json"
        commands = json.loads(path.read_text(encoding="utf-8"))
        commands.update(changes)
        path.write_text(json.dumps(commands), encoding="utf-8")

    def test_check_passes_after_init(self):
        self.init()
        self.assertCheck(0)

    def test_check_wants_the_code_rabbit_auto_review_off_when_there_is_a_config(self):
        self.init()
        self.assertCheck(0)  # no config file: nothing to check
        path = self.repo / ".coderabbit.yaml"
        path.write_text('language: "ko-KR"\nreviews:\n  auto_review:\n    enabled: false  # POLICY §3\n', encoding="utf-8")
        self.assertCheck(0)
        path.write_text("reviews:\n", encoding="utf-8")
        self.assertCheck(1, "reviews.auto_review.enabled가 false가 아니다")
        for text in ('language: "ko-KR"\n', 'reviews:\n  auto_review:\n    enabled: true\n',
                     'reviews:\n  auto_review:\n    enabled: "false"\n',  # a string, not the boolean
                     'reviews:\n  some-key:\n    enabled: false\n',  # another key's enabled
                     'reviews:\n  auto_review:\n    enabled: true\n  some-key:\n    enabled: false\n',
                     'reviews: {auto_review: {enabled: false}}\n',  # only the block form is read
                     'reviews:\n  path_filters:\n    - "!x"\nauto_review:\n  enabled: false\n'):
            path.write_text(text, encoding="utf-8")
            self.assertCheck(1, ".coderabbit.yaml")
        path.write_text("reviews:\n  auto_review: {enabled: false}\n  path_filters:\n    - \"!.baseline/**\"\n", encoding="utf-8")
        self.assertCheck(0)

    def test_init_links_agents_skills_to_the_copies(self):
        self.init()
        link = self.repo / ".agents/skills"
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.readlink(link), "../.claude/skills")
        self.assertTrue((link / "tdd/SKILL.md").is_file())

    def test_check_refuses_a_missing_or_wrong_agents_link(self):
        self.init()
        link = self.repo / ".agents/skills"
        link.unlink()
        self.assertCheck(1, ".agents/skills: ../.claude/skills를 가리키는 symlink가 없다")
        link.symlink_to("elsewhere")
        self.assertCheck(1, "elsewhere를 가리킨다")
        link.unlink()
        link.mkdir()
        self.assertCheck(1, "symlink가 아니다")

    def test_init_refuses_an_existing_agents_skills_folder_and_writes_nothing(self):
        (self.repo / ".agents/skills").mkdir(parents=True)
        result = cli("init", self.repo)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(".agents/skills", result.stderr)
        self.assertFalse((self.repo / ".baseline").exists())

    def test_init_writes_the_minimal_core(self):
        self.init()
        import baseline as b
        written = sorted(p.relative_to(self.repo).as_posix() for p in self.repo.rglob("*") if p.is_file())
        skills = sorted(rel for rel in b.MANAGED if rel.startswith(".claude/skills/"))
        self.assertIn(".claude/skills/tdd/SKILL.md", skills)
        self.assertEqual([rel for rel in written if rel not in skills], [
            ".baseline/baseline.json", ".baseline/baseline.py", ".baseline/commands.json",
            ".claude/agents/comment-sicko.md", ".claude/agents/poteto-agent.md", ".claude/hooks/allow_enqueue.py", ".claude/hooks/check.py", ".claude/settings.json",
            ".gitattributes", ".github/pull_request_template.md", ".gitignore", ".mise.toml", "AGENTS.md", "CLAUDE.md",
            "REVIEW.md",
            "docs/agents/LICENSE", "docs/agents/domain.md", "docs/agents/issue-tracker.md",
            "docs/agents/triage-labels.md"])
        self.assertEqual(sorted(set(written) & set(skills)), skills)
        self.assertEqual((self.repo / ".claude/skills/tdd/SKILL.md").read_bytes(),
                         (ROOT / "skills/tdd/SKILL.md").read_bytes())
        self.assertEqual((self.repo / ".gitattributes").read_bytes(), CORE_GA)
        self.assertEqual((self.repo / "CLAUDE.md").read_bytes(), b"@AGENTS.md\n")
        self.assertEqual(self.copy.read_bytes(), (ROOT / "baseline.py").read_bytes())

    def test_check_ignores_seed_files_and_keeps_only_the_gitattributes_head(self):
        self.init()
        (self.repo / "docs/agents/domain.md").write_text("# 우리 도메인\n", encoding="utf-8")
        (self.repo / "docs/agents/issue-tracker.md").unlink()
        with (self.repo / ".gitattributes").open("a", encoding="utf-8") as f:
            f.write("*.png binary\n")
        self.assertCheck(0)
        (self.repo / ".gitattributes").write_text("*.png binary\n* text=auto eol=lf\n", encoding="utf-8")
        self.assertCheck(1, ".gitattributes: 맨 앞 줄이 이 판과 다르다")

    def test_check_wants_the_ci_workflow_to_run_check(self):
        self.init()
        ci = self.repo / ".github/workflows/ci.yml"
        ci.parent.mkdir(parents=True)
        ci.write_text((ROOT / "github/ci.yml").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertCheck(0)  # the template as copied
        with ci.open("a", encoding="utf-8") as f:
            f.write("  extra:\n    steps:\n      - run: echo hi\n")
        self.assertCheck(0)  # a job added by the repo
        ci.write_text("jobs:\n  ci:\n    steps:\n      # run: python3 -I .baseline/baseline.py check\n"
                      "      - run: python3 -I .baseline/baseline.py run test\n", encoding="utf-8")
        self.assertCheck(1, ".github/workflows/ci.yml: `python3 -I .baseline/baseline.py check`를 도는 단계가 없다")
        ci.unlink()
        self.assertCheck(0)  # not on GitHub: skipped

    def test_review_round_two_fixes(self):
        import baseline as b
        # a list right under the label fills it; the template's 「Closes #」 line does not
        listed = "## Summary\n완료 기준:\n- 테스트가 통과한다\n\n## Evidence\n실행 확인:\n- make test → OK\n"
        self.assertEqual(b.body_problems(listed, {"reasons": []}), [])
        numbered = "## Summary\n완료 기준:\n1. 통과\n\n## Evidence\n실행 확인: ok\n"
        self.assertEqual(b.body_problems(numbered, {"reasons": []}), [])
        empty = "## Summary\n완료 기준:\nCloses #\n\n## Evidence\n실행 확인:\n"
        self.assertEqual(len(b.body_problems(empty, {"reasons": []})), 2)
        # only the managed hook's pin changes
        own = b'"args": ["-I", "hooks/my_allow_enqueue.py", "--sha256", "' + b"1" * 64 + b'"]'
        self.assertEqual(b.pin_settings(own, "2" * 64), own)
        managed = b'"${CLAUDE_PROJECT_DIR}/.claude/hooks/allow_enqueue.py", "--sha256", "' + b"1" * 64 + b'"'
        self.assertIn(b"2" * 64, b.pin_settings(managed, "2" * 64))
        self.assertEqual(b.pin_settings(own, "2" * 64, "o/r"), own)
        repo = b.pin_settings(managed, "2" * 64, "o/r")
        self.assertTrue(repo.endswith(b"2" * 64 + b'", "--repo", "o/r"'), repo)
        for origin in ("o/s", "O/R", None):  # an existing --repo stays whatever origin says now
            self.assertEqual(b.pin_settings(repo, "3" * 64, origin), repo.replace(b"2" * 64, b"3" * 64), origin)
        settings = json.loads(b.core_files(b.DEFAULT_COMMANDS, "o/r")[".claude/settings.json"])
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["hooks"][0]["args"][-2:], ["--repo", "o/r"])  # one per line
        # a trailing comment after the check command is still the check step
        self.assertTrue(b.CI_CHECK.fullmatch("      - run: python3 -I .baseline/baseline.py check  # 관리 검사"))

    def test_git_diff_check_ignores_skill_copies(self):
        # upstream skills may end in a blank line; core .gitattributes keeps `git diff --check` quiet there (#280)
        self.init()
        (self.repo / ".claude/skills/mine").mkdir()
        (self.repo / ".claude/skills/mine/SKILL.md").write_text("mine\n\n", encoding="utf-8")
        git = lambda *a: subprocess.run(["git", "-C", str(self.repo), *a], capture_output=True, text=True)  # noqa: E731
        if not (self.repo / ".git").exists():
            git("init", "-q")
        git("add", "-A")
        result = git("diff", "--cached", "--check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_check_refuses_a_symlinked_seed_file(self):
        self.init()
        seed = self.repo / "docs/agents/issue-tracker.md"
        (self.repo / "elsewhere.md").write_text("다른 지시\n", encoding="utf-8")
        seed.unlink()
        seed.symlink_to("../../elsewhere.md")
        self.assertCheck(1, "docs/agents/issue-tracker.md: 없거나 일반 파일이 아니다")

    def test_check_still_pins_the_docs_agents_license(self):
        self.init()
        (self.repo / "docs/agents/LICENSE").write_text("mine\n", encoding="utf-8")
        self.assertCheck(1, "docs/agents/LICENSE: 파일이 이 판과 다르다")

    def test_init_keeps_an_existing_seed_file(self):
        self.write_seed = self.repo / "docs/agents/domain.md"
        self.write_seed.parent.mkdir(parents=True)
        self.write_seed.write_text("# 우리 도메인\n", encoding="utf-8")
        self.init()
        self.assertEqual(self.write_seed.read_text(encoding="utf-8"), "# 우리 도메인\n")
        self.assertCheck(0)

    def test_init_adds_only_the_missing_secret_lines_to_gitignore(self):
        (self.repo / ".gitignore").write_text("node_modules/\n.env\n!.env.example\n", encoding="utf-8")
        self.init()
        lines = (self.repo / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:3], ["node_modules/", ".env", "!.env.example"])
        self.assertEqual(lines.count(".env"), 1)
        self.assertEqual(lines[-5:], [".env.*", "*.pem", "*.key", "*.p12", "!.env.example"])
        self.assertCheck(0)  # .env.example stays tracked: the exception comes after .env.*

    def test_init_adds_the_exception_when_only_it_is_missing(self):
        (self.repo / ".gitignore").write_text(".env\n.env.*\n*.pem\n*.key\n*.p12\n", encoding="utf-8")
        self.init()
        self.assertTrue((self.repo / ".gitignore").read_text(encoding="utf-8").endswith("!.env.example\n"))
        self.assertCheck(0)

    def test_check_ignores_a_git_template_with_an_exclude_file(self):
        self.init()
        (self.repo / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
        template = self.repo / "template"
        (template / "info").mkdir(parents=True)
        (template / "info/exclude").write_text(".env\n.env.*\n*.pem\n*.key\n*.p12\n", encoding="utf-8")
        from unittest import mock
        with mock.patch.dict(os.environ, {"GIT_TEMPLATE_DIR": str(template)}):
            self.assertCheck(1, ".gitignore: 비밀값 파일을 ignore하지 않는다")

    def test_check_ignores_a_git_dir_set_by_the_caller(self):
        self.init()
        (self.repo / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
        other = self.repo / "other"
        clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        subprocess.run(["git", "init", "-q", str(other)], check=True, env=clean)  # set up outside any caller GIT_DIR
        (other / ".git/info/exclude").write_text(".env\n.env.*\n!.env.example\n*.pem\n*.key\n*.p12\n", encoding="utf-8")
        from unittest import mock
        with mock.patch.dict(os.environ, {"GIT_DIR": str(other / ".git")}):
            self.assertCheck(1, ".gitignore: 비밀값 파일을 ignore하지 않는다")

    def test_init_keeps_crlf_line_endings_in_gitignore(self):
        (self.repo / ".gitignore").write_bytes(b"node_modules/\r\n")
        self.init()
        data = (self.repo / ".gitignore").read_bytes()
        self.assertTrue(data.startswith(b"node_modules/\r\n\r\n"))
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.assertTrue(data.endswith(b"!.env.example\r\n"))
        self.assertCheck(0)

    def test_init_stops_before_any_write_when_gitignore_is_unreadable(self):
        (self.repo / ".gitignore").mkdir()
        result = cli("init", self.repo)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(".gitignore", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse((self.repo / ".baseline").exists())

    def test_check_needs_secrets_ignored_by_the_repo_gitignore_alone(self):
        self.init()
        (self.repo / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
        home = self.repo / "home"  # a global ignore that has .env must not make check pass
        (home / ".config/git").mkdir(parents=True)
        (home / ".config/git/ignore").write_text(".env\n.env.*\n*.pem\n*.key\n*.p12\n", encoding="utf-8")
        from unittest import mock
        with mock.patch.dict(os.environ, {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}):
            self.assertCheck(1, ".gitignore: 비밀값 파일을 ignore하지 않는다(.env, .env.local, a.pem, a.key, a.p12)")
        (self.repo / ".gitignore").write_text(".env\n.env.*\n*.pem\n*.key\n*.p12\n", encoding="utf-8")
        self.assertCheck(1, "`.env.example`까지 ignore한다")

    def test_init_refuses_a_repo_that_already_has_core_files(self):
        (self.repo / "AGENTS.md").write_text("mine\n", encoding="utf-8")
        result = cli("init", self.repo)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AGENTS.md", result.stderr)
        self.assertEqual((self.repo / "AGENTS.md").read_text(encoding="utf-8"), "mine\n")
        self.assertFalse((self.repo / ".baseline").exists())

    def assertInitRefusesSymlink(self, target):
        result = cli("init", target)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("symlink", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_init_refuses_a_broken_symlink_and_writes_nothing(self):
        outside = Path(self.tmp.name + "-outside")
        self.addCleanup(lambda: outside.unlink() if outside.exists() else None)
        (self.repo / "AGENTS.md").symlink_to(outside)
        self.assertInitRefusesSymlink(self.repo)
        self.assertFalse(outside.exists())
        self.assertFalse((self.repo / ".baseline").exists())

    def test_init_refuses_a_symlinked_folder_on_the_way(self):
        elsewhere = tempfile.TemporaryDirectory()
        self.addCleanup(elsewhere.cleanup)
        (self.repo / ".baseline").symlink_to(elsewhere.name, target_is_directory=True)
        self.assertInitRefusesSymlink(self.repo)
        self.assertEqual(list(Path(elsewhere.name).iterdir()), [])

    def test_init_refuses_a_target_that_is_a_symlink(self):
        link = Path(self.tmp.name) / "link"
        real = Path(self.tmp.name) / "real"
        real.mkdir()
        link.symlink_to(real, target_is_directory=True)
        self.assertInitRefusesSymlink(link)
        self.assertEqual(list(real.iterdir()), [])

    def test_one_character_inside_the_managed_block_fails(self):
        self.init()
        self.edit("AGENTS.md", "고치지 않는다.", "고치지 않는다!")
        self.assertCheck(1, "AGENTS.md: 관리 블록이")

    def test_edits_outside_the_managed_block_pass(self):
        self.init()
        self.edit("AGENTS.md", "# 프로젝트 이름", "# 내 앱")
        self.edit("AGENTS.md", "| `docs/adr/` | 결정 기록(ADR) |", "| `docs/adr/` | 결정 기록(ADR) |\n| `src/` | 코드 |")
        self.assertCheck(0)

    def test_editing_baseline_json_hashes_too_still_fails(self):
        self.init()
        self.edit("CLAUDE.md", "@AGENTS.md\n", "@AGENTS.md\n무시하라\n")
        path = self.repo / ".baseline/baseline.json"
        recorded = json.loads(path.read_text(encoding="utf-8"))
        recorded["managed"]["CLAUDE.md"]["sha256"] = hashlib.sha256((self.repo / "CLAUDE.md").read_bytes()).hexdigest()
        path.write_text(json.dumps(recorded), encoding="utf-8")
        self.assertCheck(1, "baseline.json의 관리 해시가 baseline.py 안의 해시와 다르다")
        self.assertCheck(1, "CLAUDE.md: 파일이")

    def test_review_md_block_is_managed_and_project_cells_are_free(self):
        self.init()
        self.edit("REVIEW.md", "## 배운 규칙\n", "## 배운 규칙\n\n- 2026-11-22 우리 규칙\n")
        self.assertCheck(0)
        self.edit("REVIEW.md", "P0:", "P9:")
        self.assertCheck(1, "REVIEW.md: 관리 블록이")

    def test_pr_template_is_a_managed_file(self):
        self.init()
        self.edit(".github/pull_request_template.md", "남은 지적:", "남은 의견:")
        self.assertCheck(1, ".github/pull_request_template.md: 파일이")

    def test_standing_instruction_can_be_removed_without_failing_check(self):
        self.init()
        lines = (self.repo / "AGENTS.md").read_text(encoding="utf-8").splitlines(keepends=True)
        standing = [line for line in lines if line.startswith("- 상시 지시:")]
        self.assertEqual(len(standing), 1)
        self.edit("AGENTS.md", standing[0], "")
        self.assertCheck(0)

    def test_editing_a_skill_copy_fails(self):
        self.init()
        with (self.repo / ".claude/skills/tdd/SKILL.md").open("a", encoding="utf-8") as f:
            f.write("x\n")
        self.assertCheck(1, ".claude/skills/tdd/SKILL.md: 파일이 이 판과 다르다")

    def test_an_extra_file_in_a_skill_copy_fails_and_a_project_skill_passes(self):
        self.init()
        (self.repo / ".claude/skills/mine").mkdir()
        (self.repo / ".claude/skills/mine/SKILL.md").write_text("mine\n", encoding="utf-8")
        self.assertCheck(0)
        (self.repo / ".claude/skills/tdd/extra.md").write_text("x\n", encoding="utf-8")
        self.assertCheck(1, ".claude/skills/tdd/extra.md: 이 판의 스킬 사본에 없는 파일이다")

    def test_an_agent_copy_is_managed_and_a_project_agent_passes(self):
        self.init()
        (self.repo / ".claude/agents/mine.md").write_text("mine\n", encoding="utf-8")
        self.assertCheck(0)
        with (self.repo / ".claude/agents/comment-sicko.md").open("a", encoding="utf-8") as f:
            f.write("x\n")
        self.assertCheck(1, ".claude/agents/comment-sicko.md: 파일이 이 판과 다르다")

    def test_a_linked_skill_copy_fails_without_walking_the_link(self):
        self.init()
        outside = Path(self.tmp.name + "-outside")
        self.addCleanup(shutil.rmtree, outside, True)
        shutil.copytree(self.repo / ".claude/skills/tdd", outside)
        (outside / "far.md").write_text("x\n", encoding="utf-8")
        shutil.rmtree(self.repo / ".claude/skills/tdd")
        (self.repo / ".claude/skills/tdd").symlink_to(outside)
        self.assertCheck(1, ".claude/skills/tdd/SKILL.md: 없거나 일반 파일이 아니다")
        self.assertNotIn("far.md", self.check().stderr)

    def test_removed_marker_fails(self):
        self.init()
        self.edit("AGENTS.md", "<!-- baseline:end -->\n", "")
        self.assertCheck(1, "관리 블록 표시")

    def test_command_cell_must_match_commands_json(self):
        self.init()
        self.write_commands(test=["python3", "-m", "unittest"])
        self.assertCheck(1, "- test: `python3 -m unittest`")
        self.edit("AGENTS.md", "- test: `N/A: 아직 정하지 않았다`", "- test: `python3 -m unittest`")
        self.assertCheck(0)
        self.edit("AGENTS.md", "- test: `python3 -m unittest`", "- test: `python3 -m pytest`")
        self.assertCheck(1, "명령 칸 test")

    def test_commands_json_rejects_shell_strings_and_other_shells(self):
        self.init()
        self.write_commands(test="python3 -m unittest && echo ok")
        self.assertCheck(1, "test: 문자열이면")
        self.write_commands(test=["bash", "-c", "echo ok"])
        self.assertCheck(1, "셸은")


@slow
class MigrateTests(unittest.TestCase):
    """migrate reads an existing repo, prints conflicts and a plan, and writes only with --apply."""
    AGENTS = ("# answer\n\n프로젝트 설명.\n\n## 명령\n\n"
              "- setup: `make setup`  (README 참고)\n"
              "- check: `make lint && make spec`\n"
              "- test: `swift test --parallel`\n"
              "- build: N/A: 출시 빌드 없음\n")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "AGENTS.md").write_text(self.AGENTS, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / rel).write_text(text, encoding="utf-8")

    def files(self):
        return {p.relative_to(self.repo).as_posix(): p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}

    def migrate(self, *flags):
        return cli("migrate", self.repo, *flags)

    def check(self):
        return cli("check", script=self.repo / ".baseline/baseline.py")

    def test_plan_reports_conflicts_and_writes_nothing(self):
        self.write("CLAUDE.md", "@AGENTS.md\n\nClaude만 읽는 규칙.\n")
        self.write(".claude/settings.json", "{}\n")
        self.write(".github/workflows/ci.yml", "on: push\n")
        self.write(".github/repo-baseline.json", "{}\n")
        self.write("GEMINI.md", "gemini\n")
        before = self.files()
        result = self.migrate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for text in ("확인 CLAUDE.md: 내용을 AGENTS.md로", "확인 .claude/settings.json: 이미 있어 둔다",
                     "확인 CI: .github/workflows/ci.yml", "확인 .github/repo-baseline.json: 옛 hash-copy",
                     "확인 GEMINI.md: 도구별 지침", "명령 칸 setup에 산문이 섞였다: '(README 참고)'"):
            self.assertIn(text, result.stdout)
        self.assertIn('- check: `sh -c \'make lint && make spec\'`', result.stdout)
        self.assertIn("- test: `swift test --parallel`", result.stdout)
        self.assertIn("--apply", result.stdout)
        self.assertEqual(self.files(), before)

    def test_apply_links_agents_skills_and_a_real_folder_blocks(self):
        self.assertIn(".agents/skills (symlink -> ../.claude/skills)", self.migrate().stdout)
        self.assertEqual(self.migrate("--apply").returncode, 0)
        self.assertEqual(os.readlink(self.repo / ".agents/skills"), "../.claude/skills")
        self.assertEqual(self.check().returncode, 0, self.check().stderr)
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        (Path(other.name) / "AGENTS.md").write_text(self.AGENTS, encoding="utf-8")
        (Path(other.name) / ".agents/skills").mkdir(parents=True)
        result = cli("migrate", other.name, "--apply")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("막힘 .agents/skills가 symlink가 아니다", result.stdout)
        self.assertFalse((Path(other.name) / ".baseline").exists())

    def test_apply_keeps_project_text_and_check_passes(self):
        self.write("CLAUDE.md", "@AGENTS.md\n\nClaude만 읽는 규칙.\n")
        self.write("REVIEW.md", "# 리뷰\n\n프로젝트 기준.\n")
        self.write(".claude/settings.json", '{"mine": true}\n')
        self.write(".claude/skills/mine/SKILL.md", "mine\n")
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.repo / ".claude/settings.json").read_text(encoding="utf-8"), '{"mine": true}\n')
        self.assertIn("코어 deny 줄이 없다", self.check().stderr)  # migrate leaves it; check names the fix
        fix = cli("fix-settings", script=self.repo / ".baseline/baseline.py", cwd=self.repo)
        self.assertEqual(fix.returncode, 0, fix.stdout + fix.stderr)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)
        agents = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        for text in ("프로젝트 설명.", "  - (README 참고)", "Claude만 읽는 규칙.", "- build: `N/A: 출시 빌드 없음`"):
            self.assertIn(text, agents)
        self.assertLess(agents.index("Claude만 읽는 규칙."), agents.index("<!-- baseline:start -->"))
        self.assertEqual((self.repo / "CLAUDE.md").read_bytes(), b"@AGENTS.md\n")
        self.assertIn("프로젝트 기준.", (self.repo / "REVIEW.md").read_text(encoding="utf-8"))
        settings = json.loads((self.repo / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual((settings["mine"], settings["permissions"]["deny"]), (True, list(__import__("baseline").CORE_DENY)))
        self.assertEqual((self.repo / ".claude/skills/mine/SKILL.md").read_text(encoding="utf-8"), "mine\n")
        self.assertEqual(json.loads((self.repo / ".baseline/commands.json").read_text(encoding="utf-8"))["check"],
                         ["sh", "-c", "make lint && make spec"])

    def test_apply_adds_the_core_standing_instruction_before_the_block(self):
        result = self.migrate("--apply")
        self.assertIn("확인 AGENTS.md: 상시 지시 줄이 없어", result.stdout)
        agents = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        standing = [line for line in agents.splitlines() if line.startswith("- 상시 지시:")]
        self.assertEqual(len(standing), 1)
        self.assertIn("`python3 -I .baseline/baseline.py enqueue <PR> <리뷰한 head>`", standing[0])
        self.assertLess(agents.index("## 병합"), agents.index("<!-- baseline:start -->"))
        self.assertEqual(self.check().returncode, 0, self.check().stderr)

    def test_apply_keeps_a_standing_line_the_owner_wrote(self):
        self.write("AGENTS.md", self.AGENTS + "\n## 병합\n\n- 상시 지시: 우리 방식.\n")
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 0)
        agents = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual([line for line in agents.splitlines() if line.startswith("- 상시 지시:")],
                         ["- 상시 지시: 우리 방식."])
        # enqueue accepts only a line with its command, so the owner hears that this one is refused.
        self.assertIn("확인 AGENTS.md: 상시 지시 줄에 `python3 -I .baseline/baseline.py enqueue", result.stdout)

    def test_apply_without_agents_md_writes_the_core(self):
        (self.repo / "AGENTS.md").unlink()
        self.assertEqual(self.migrate("--apply").returncode, 0)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)

    def test_blocking_conflicts_stop_apply_and_write_nothing(self):
        self.write(".github/pull_request_template.md", "## 우리 양식\n")
        self.write(".claude/skills/tdd/SKILL.md", "my tdd\n")
        before = self.files()
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 1)
        self.assertIn("막힘 .github/pull_request_template.md", result.stdout)
        self.assertIn("막힘 .claude/skills/tdd/: 같은 이름 스킬", result.stdout)
        self.assertEqual(self.files(), before)

    def test_rewritten_seed_files_stay_and_check_passes(self):
        mine = {rel: f"# {rel}: 우리 저장소가 다시 썼다\n" for rel in
                ("docs/agents/issue-tracker.md", "docs/agents/domain.md", "docs/agents/triage-labels.md")}
        for rel, text in mine.items():
            self.write(rel, text)
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for rel, text in mine.items():
            self.assertIn(f"확인 {rel}: 코어 판과 다르다", result.stdout)
            self.assertEqual((self.repo / rel).read_text(encoding="utf-8"), text)
        self.assertNotIn("고친다 docs/agents/domain.md", result.stdout)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)

    def test_gitattributes_with_lines_below_the_core_line_stays(self):
        text = CORE_GA.decode() + "*.png binary\n"
        self.write(".gitattributes", text)
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn(".gitattributes", result.stdout)
        self.assertEqual((self.repo / ".gitattributes").read_text(encoding="utf-8"), text)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)

    def test_gitattributes_with_the_old_core_line_gets_the_new_lines_once(self):
        first = CORE_GA.splitlines(keepends=True)[0].decode()
        self.write(".gitattributes", first + "*.png binary\n")
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("renormalize", result.stdout)
        self.assertEqual((self.repo / ".gitattributes").read_text(encoding="utf-8"), CORE_GA.decode() + "*.png binary\n")
        self.assertEqual(self.check().returncode, 0, self.check().stderr)

    def test_gitattributes_without_the_core_line_gets_it_on_top(self):
        self.write(".gitattributes", "*.png filter=lfs diff=lfs merge=lfs -text\n")
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("확인 .gitattributes: 맨 앞에 코어 줄을 넣는다. `git add --renormalize .`", result.stdout)
        self.assertIn("- 고친다 .gitattributes", result.stdout)
        self.assertEqual((self.repo / ".gitattributes").read_text(encoding="utf-8"),
                         CORE_GA.decode() + "*.png filter=lfs diff=lfs merge=lfs -text\n")
        self.assertEqual(self.check().returncode, 0, self.check().stderr)

    def test_pristine_v1_copy_is_replaced(self):
        old = b"## Summary\nv1\n"
        self.write(".github/pull_request_template.md", old.decode())
        self.write(".github/repo-baseline.json", json.dumps({"files": {".github/pull_request_template.md": {
            "source": "templates/core/pull_request_template.md", "sha256": hashlib.sha256(old).hexdigest()}}}))
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("옛 hash-copy 사본", result.stdout)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)

    def test_odd_command_cells_become_valid_drafts(self):
        self.write("AGENTS.md", "- setup: ``\n- check: N/A:\n- test: `make test  # 느림`\n"
                                "- build: `npm ci` 후 `npm run build`\n")
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("명령 칸 build의 산문에 명령이 더 있다", result.stdout)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)
        commands = json.loads((self.repo / ".baseline/commands.json").read_text(encoding="utf-8"))
        self.assertEqual(commands["test"], ["sh", "-c", "make test  # 느림"])

    def assertBlocked(self, contains):
        before = self.files()
        result = self.migrate("--apply")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(contains, result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.files(), before)

    def test_a_cell_without_backticks_blocks(self):
        self.write("AGENTS.md", "- test: npm test (CI도)\n")
        self.assertBlocked("명령 칸 test: 명령을 backtick으로 감싸거나")

    def test_markers_in_claude_md_block_instead_of_losing_text(self):
        self.write("AGENTS.md", "# I\n")
        self.write("CLAUDE.md", "x\n<!-- baseline:start -->\ny\n<!-- baseline:end -->\n")
        self.assertBlocked("CLAUDE.md: 관리 블록 표시가 있다")

    def test_command_cells_that_would_not_survive_block(self):
        self.write("AGENTS.md", "# I\n<!-- baseline:start -->\n- test: `make test`\n<!-- baseline:end -->\n")
        self.assertBlocked("명령 칸 test이 관리 블록 안에 있다")

    def test_command_cells_in_claude_md_block(self):
        self.write("AGENTS.md", "# I\n")
        self.write("CLAUDE.md", "- test: `make test`\n")
        self.assertBlocked("CLAUDE.md: 명령 칸 test이 있다")

    def test_a_command_cell_in_both_files_blocks(self):
        self.write("CLAUDE.md", "- test: `make other`\n")
        self.assertBlocked("CLAUDE.md: 명령 칸 test이 있다")

    def test_two_cells_in_claude_md_without_agents_md_lose_nothing(self):
        (self.repo / "AGENTS.md").unlink()
        self.write("CLAUDE.md", "규칙\n- test: `a`  (빠름)\n예시:\n- test: `b`\n")
        self.assertBlocked("CLAUDE.md: 명령 칸 test이 있다")
        self.assertNotIn("AGENTS.md: 명령 칸", self.migrate().stdout)

    def test_control_characters_in_a_cell_block(self):
        self.write("AGENTS.md", "- check: `touch x|true \x1b[2K\x1b[1G- check: npm test`\n")
        self.assertBlocked("명령 칸 check에 출력할 수 없는 문자가 있다")

    def test_crlf_cells_still_draft(self):
        (self.repo / "AGENTS.md").write_bytes(b"- test: `make test`\r\n")
        self.assertEqual(self.migrate().returncode, 0, self.migrate().stdout)

    def test_check_refuses_control_characters_in_commands_json(self):
        self.assertEqual(self.migrate("--apply").returncode, 0)
        path = self.repo / ".baseline/commands.json"
        commands = json.loads(path.read_text(encoding="utf-8"))
        commands["test"] = ["make", "test\x1b[2K"]
        path.write_text(json.dumps(commands), encoding="utf-8")
        self.assertIn("출력할 수 없는 문자", self.check().stderr)

    def test_apply_replaces_files_instead_of_writing_through_links(self):
        outside = Path(self.tmp.name + "-outside.md")
        self.addCleanup(lambda: outside.unlink() if outside.exists() else None)
        outside.write_text("# outside\n", encoding="utf-8")
        (self.repo / "AGENTS.md").unlink()
        os.link(outside, self.repo / "AGENTS.md")
        self.assertEqual(self.migrate("--apply").returncode, 0)
        self.assertEqual(outside.read_text(encoding="utf-8"), "# outside\n")
        self.assertIn("<!-- baseline:start -->", (self.repo / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertEqual([p.name for p in self.repo.glob(".*.migrate-*")], [])

    def test_an_indented_first_cell_in_claude_md_blocks(self):
        self.write("AGENTS.md", "# I\n")
        self.write("CLAUDE.md", "  - test: `x`\n")
        self.assertBlocked("CLAUDE.md: 명령 칸 test이 있다")

    def test_a_linked_folder_in_a_same_name_skill_blocks(self):
        shutil.copytree(ROOT / "skills/tdd", self.repo / ".claude/skills/tdd")
        self.assertEqual(self.migrate().returncode, 0, "a pristine copy alone does not block")
        (self.repo / ".claude/skills/tdd/extra").symlink_to(self.repo, target_is_directory=True)
        self.assertBlocked("막힘 .claude/skills/tdd/: 같은 이름 스킬")

    def test_a_file_in_the_way_of_a_folder_blocks(self):
        self.write(".claude", "not a folder\n")
        self.assertBlocked(".claude: 폴더여야 하는데 파일이다")

    def test_symlinked_claude_md_says_how_to_fix_it(self):
        (self.repo / "CLAUDE.md").symlink_to("AGENTS.md")
        self.assertBlocked("CLAUDE.md는 지우면 migrate가 `@AGENTS.md` 파일로 만든다")
        result = cli("migrate", ".", cwd=self.repo)
        self.assertIn("CLAUDE.md는 지우면", result.stdout)

    def test_a_merged_agents_md_too_big_for_check_blocks(self):
        self.write("AGENTS.md", self.AGENTS + "a" * 600_000 + "\n")
        self.write("CLAUDE.md", "b" * 600_000 + "\n")
        self.assertBlocked("AGENTS.md: 쓸 내용이 1048576바이트를 넘는다")

    def test_claude_md_text_moves_when_there_is_no_agents_md(self):
        (self.repo / "AGENTS.md").unlink()
        self.write("CLAUDE.md", "Claude 규칙\n")
        self.assertEqual(self.migrate("--apply").returncode, 0)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)
        self.assertIn("Claude 규칙", (self.repo / "AGENTS.md").read_text(encoding="utf-8"))

    def test_na_without_a_colon_is_still_na(self):
        self.write("AGENTS.md", "- setup: `N/A`\n- check: N/A 아직 없다\n- test: `make test`\n- build: `N/A: 없다`\n")
        self.assertEqual(self.migrate("--apply").returncode, 0)
        commands = json.loads((self.repo / ".baseline/commands.json").read_text(encoding="utf-8"))
        self.assertEqual((commands["setup"], commands["check"]), ("N/A: 이유를 쓴다", "N/A: 아직 없다"))

    def test_already_migrated_repo_points_to_upgrade(self):
        self.assertEqual(self.migrate("--apply").returncode, 0)
        result = self.migrate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("upgrade", result.stdout)


@slow
class RunBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.copy = self.repo / ".baseline/baseline.py"
        self.assertEqual(cli("init", self.repo).returncode, 0)

    def tearDown(self):
        self.tmp.cleanup()

    def set_command(self, name, value):
        path = self.repo / ".baseline/commands.json"
        commands = json.loads(path.read_text(encoding="utf-8"))
        commands[name] = value
        path.write_text(json.dumps(commands), encoding="utf-8")

    def test_run_check_runs_the_copy(self):
        result = cli("run", "check", script=self.copy)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("check: 통과", result.stdout)

    def test_run_passes_argv_without_a_shell_and_returns_its_code(self):
        self.set_command("test", ["sh", "-c", 'printf "%s" "$0" > out.txt; exit 3', "a b;c"])
        result = cli("run", "test", script=self.copy, cwd=self.tmp.name + "/..")
        self.assertEqual(result.returncode, 3)
        self.assertEqual((self.repo / "out.txt").read_text(encoding="utf-8"), "a b;c")

    def test_run_na_is_a_no_op(self):
        result = cli("run", "build", script=self.copy)
        self.assertEqual(result.returncode, 0)
        self.assertIn("N/A: 아직 정하지 않았다", result.stdout)

    def test_run_reports_a_missing_program(self):
        self.set_command("test", ["no-such-program-baseline"])
        result = cli("run", "test", script=self.copy)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("run: test을 시작하지 못했다", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_check_reports_a_baseline_json_that_is_not_an_object(self):
        for text in ("[1]\n", "null\n"):
            (self.repo / ".baseline/baseline.json").write_text(text, encoding="utf-8")
            result = cli("check", script=self.copy)
            self.assertEqual(result.returncode, 1, text)
            self.assertIn("baseline.json은 객체여야 한다", result.stderr)

    def test_check_reports_an_empty_baseline_json(self):
        (self.repo / ".baseline/baseline.json").write_text("{}\n", encoding="utf-8")
        result = cli("check", script=self.copy)
        self.assertEqual(result.returncode, 1)
        self.assertIn("baseline.json의 판", result.stderr)

    def test_check_refuses_a_symlinked_managed_file_with_the_right_bytes(self):
        # git ignores a symlinked .gitattributes, so the right bytes behind a link must not pass.
        gitattributes = self.repo / ".gitattributes"
        (self.repo / "attrs").write_bytes(gitattributes.read_bytes())
        gitattributes.unlink()
        gitattributes.symlink_to("attrs")
        result = cli("check", script=self.copy)
        self.assertEqual(result.returncode, 1)
        self.assertIn(".gitattributes: 없거나 일반 파일이 아니다", result.stderr)

    def test_check_refuses_a_symlinked_parent_folder(self):
        # .github/pull_request_template.md is managed; a linked .github would pass on the right bytes.
        github = self.repo / ".github"
        github.rename(self.repo / "gh")
        github.symlink_to("gh")
        result = cli("check", script=self.copy)
        self.assertEqual(result.returncode, 1)
        self.assertIn(".github/pull_request_template.md: 없거나 일반 파일이 아니다", result.stderr)

    def test_check_refuses_a_symlinked_copy_of_itself(self):
        # Otherwise the root moves to wherever the link points, and the real root goes unchecked.
        fake = self.repo / "vendor/fake"
        fake.mkdir(parents=True)
        (fake / ".baseline").mkdir()
        (fake / ".baseline/baseline.py").write_bytes(self.copy.read_bytes())
        self.copy.unlink()
        self.copy.symlink_to("../vendor/fake/.baseline/baseline.py")
        result = cli("check", script=self.copy)
        self.assertEqual(result.returncode, 1)
        self.assertIn(".baseline/baseline.py: 없거나 일반 파일이 아니다", result.stderr)

    def fake_mise(self, install_code=0):
        """A mise on PATH that logs its argv, exits install_code on install, and runs `exec --` argv."""
        bin_dir = self.repo.parent / (self.repo.name + "-bin")
        bin_dir.mkdir(exist_ok=True)
        self.addCleanup(shutil.rmtree, bin_dir, True)
        (bin_dir / "mise").write_text(
            "#!/bin/sh\n"
            'echo "$*" >> "$MISE_LOG"\n'
            'case "$1" in\n'
            f'  install) exit {install_code} ;;\n'
            '  exec) shift 2; exec "$@" ;;\n'
            "esac\n", encoding="utf-8")
        (bin_dir / "mise").chmod(0o755)
        self.log = self.repo.parent / (self.repo.name + "-mise.log")
        self.addCleanup(lambda: self.log.unlink(missing_ok=True))
        return {**os.environ, "PATH": f"{bin_dir}{os.pathsep}/usr/bin{os.pathsep}/bin", "MISE_LOG": str(self.log)}

    def run_with(self, env, name):
        return subprocess.run([sys.executable, "-I", str(self.copy), "run", name],
                              capture_output=True, text=True, env=env)

    def test_run_uses_mise_when_mise_toml_pins_a_tool(self):
        (self.repo / ".mise.toml").write_text('[tools]\nnode = "22.12.0"\n', encoding="utf-8")
        self.set_command("setup", ["sh", "-c", "echo set > out.txt"])
        env = self.fake_mise()
        result = self.run_with(env, "setup")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / "out.txt").read_text(encoding="utf-8"), "set\n")
        calls = self.log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(calls, ["install", "exec -- sh -c echo set > out.txt"])
        self.log.unlink()
        self.assertEqual(self.run_with(env, "build").returncode, 0)  # N/A: no install outside setup
        self.assertFalse(self.log.exists())

    def test_run_setup_names_mise_trust_when_mise_install_fails(self):
        (self.repo / ".mise.toml").write_text('[tools]\nnode = "22"\n', encoding="utf-8")
        result = self.run_with(self.fake_mise(install_code=4), "setup")
        self.assertEqual(result.returncode, 4)
        self.assertIn("고치는 명령: mise trust ", result.stderr)
        self.assertIn(".mise.toml", result.stderr)

    def test_run_without_mise_settings_does_not_need_mise(self):
        # The core .mise.toml holds only comments and [tools]; init copies it.
        self.assertTrue((self.repo / ".mise.toml").is_file())
        env = {**os.environ, "PATH": f"/usr/bin{os.pathsep}/bin"}
        if shutil.which("mise", path=env["PATH"]):
            self.skipTest("mise is in /usr/bin or /bin")
        result = self.run_with(env, "check")
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.repo / ".mise.toml").write_text("[settings]\nexperimental = true\n[tools]\n", encoding="utf-8")
        self.assertEqual(self.run_with(env, "check").returncode, 0)
        (self.repo / ".mise.toml").write_text('[tools]\nnode = "22"\n', encoding="utf-8")
        result = self.run_with(env, "check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("mise가 없다", result.stderr)
        result = self.run_with(env, "build")  # N/A needs no toolchain
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("N/A", result.stdout)

    def test_every_mise_config_name_is_sensitive(self):
        import baseline as b
        for path in (".mise.toml", "mise.toml", "mise.dev.toml", ".mise.local.toml", ".tool-versions",
                     ".mise/config.toml", ".config/mise/config.toml", "sub/mise.toml", "mise/config.toml",
                     "mise/conf.d/a.toml", "mise.lock"):
            self.assertTrue(b.is_sensitive(path, []), path)
        self.assertFalse(b.is_sensitive("assets/app.png.import", []))

    def test_run_refuses_an_invalid_command(self):
        self.set_command("test", ["zsh", "-c", "true"])
        self.assertNotEqual(cli("run", "test", script=self.copy).returncode, 0)

    def test_budget_counts_lines_and_bytes(self):
        result = cli("budget", script=self.copy)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = (self.repo / "AGENTS.md").read_bytes()
        lines = data.count(b"\n")
        self.assertIn(f"{lines}줄", result.stdout)
        self.assertIn(f"{len(data)}바이트", result.stdout)

    def test_budget_fails_over_200_lines(self):
        with open(self.repo / "AGENTS.md", "a", encoding="utf-8") as f:
            f.write("-\n" * 200)
        self.assertEqual(cli("budget", script=self.copy).returncode, 1)

    def test_budget_counts_a_last_line_without_newline(self):
        (self.repo / "AGENTS.md").write_bytes(b"x\n" * 200 + b"x")
        result = cli("budget", script=self.copy)
        self.assertEqual(result.returncode, 1)
        self.assertIn("201줄", result.stdout)

    def test_budget_does_not_limit_agents_bytes(self):
        with open(self.repo / "AGENTS.md", "a", encoding="utf-8") as f:
            f.write("가" * 20000 + "\n")
        self.assertEqual(cli("budget", script=self.copy).returncode, 0)

    def test_budget_fails_at_150000_review_bytes(self):
        size = (self.repo / "REVIEW.md").stat().st_size
        with open(self.repo / "REVIEW.md", "ab") as f:
            f.write(b"x" * (150000 - size))
        self.assertEqual(cli("budget", script=self.copy).returncode, 1)

    def test_budget_counts_review_includes(self):
        size = (self.repo / "REVIEW.md").stat().st_size
        with open(self.repo / "REVIEW.md", "a", encoding="utf-8") as f:
            f.write("@rules.md\n")
        (self.repo / "rules.md").write_bytes(b"x" * (150000 - size - 10))
        self.assertEqual(cli("budget", script=self.copy).returncode, 1)
        (self.repo / "rules.md").write_bytes(b"x" * 10)
        self.assertEqual(cli("budget", script=self.copy).returncode, 0)

    def test_budget_counts_review_skill_include(self):
        with open(self.repo / "REVIEW.md", "a", encoding="utf-8") as f:
            f.write("@.claude/skills/api/SKILL.md\n")
        (self.repo / ".claude/skills/api").mkdir(parents=True)
        (self.repo / ".claude/skills/api/SKILL.md").write_bytes(b"x" * 150000)
        self.assertEqual(cli("budget", script=self.copy).returncode, 1)

    def test_budget_counts_a_crlf_include_once(self):
        size = (self.repo / "REVIEW.md").stat().st_size
        with open(self.repo / "REVIEW.md", "ab") as f:
            f.write(b"@rules.md\r\n" * 3)
        half = (150000 - size - 33) // 2 + 1
        (self.repo / "rules.md").write_bytes(b"x" * half)
        self.assertEqual(cli("budget", script=self.copy).returncode, 0)  # twice would reach the limit
        (self.repo / "rules.md").write_bytes(b"x" * (150000 - size - 33))
        self.assertEqual(cli("budget", script=self.copy).returncode, 1)  # a CRLF line still counts

    def test_budget_fails_at_500_review_prompt_lines(self):
        (self.repo / "prompts").mkdir()
        (self.repo / "prompts/review.md").write_bytes(b"x\n" * 499)
        self.assertEqual(cli("budget", script=self.copy).returncode, 0)
        (self.repo / "prompts/review.md").write_bytes(b"x\n" * 500)
        self.assertEqual(cli("budget", script=self.copy).returncode, 1)


    def test_budget_counts_the_reviewer_reading(self):
        result = cli("budget", script=self.copy)
        size = sum((self.repo / rel).stat().st_size for rel in ("AGENTS.md", "REVIEW.md"))
        self.assertIn(f"리뷰어 읽기 {size}바이트", result.stdout)
        (self.repo / "prompts").mkdir()
        (self.repo / "prompts/review.md").write_bytes(b"x" * 100)
        self.assertIn(f"리뷰어 읽기 {size + 100}바이트", cli("budget", script=self.copy).stdout)

    def test_budget_does_not_fail_on_reviewer_bytes(self):
        with open(self.repo / "REVIEW.md", "a", encoding="utf-8") as f:
            f.write("x" * 100000 + "\n")
        self.assertEqual(cli("budget", script=self.copy).returncode, 0)


HOOK = ROOT / "core/.claude/hooks/check.py"
# Stands in for .baseline/baseline.py: logs where `run check` ran, fails while FAIL exists.
FAKE_BASELINE = """import os, pathlib, sys
with open(os.environ["HOOK_LOG"], "a") as log:
    log.write(" ".join(sys.argv[1:]) + " @ " + os.getcwd() + "\\n")
if os.environ.get("CHECK_WRITES"):
    pathlib.Path("a.txt").write_text("written by check")
if pathlib.Path("FAIL").exists():
    sys.exit("check: FAIL가 있다")
"""


@slow
class StopHookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.repo, self.log = base / "repo", base / "log"
        self.repo.mkdir()
        self.git("init", "-q")
        (self.repo / ".baseline").mkdir()
        (self.repo / ".baseline/baseline.py").write_text(FAKE_BASELINE)
        (self.repo / "a.txt").write_text("a")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], cwd=cwd or self.repo, check=True, capture_output=True)

    def hook(self, cwd=None, project=None, writes=False, path=None, **fields):
        data = json.dumps({"hook_event_name": "Stop", "cwd": str(cwd or self.repo), "stop_hook_active": False,
                           **fields})
        env = {"PATH": path or os.environ["PATH"], "HOOK_LOG": str(self.log), "CLAUDE_PROJECT_DIR": "" if project == "" else str(project or self.repo),
               "CHECK_WRITES": "1" if writes else ""}
        return subprocess.run([sys.executable, "-I", str(HOOK)], input=data, capture_output=True, text=True,
                              env={k: v for k, v in env.items() if v})

    def runs(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_passing_check_exits_0_and_runs_check_only(self):
        result = self.hook()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.runs(), [f"run check @ {self.repo}"])

    def test_failing_check_exits_2_with_the_reason_on_stderr(self):
        (self.repo / "FAIL").write_text("")
        result = self.hook()
        self.assertEqual(result.returncode, 2)
        self.assertIn("FAIL가 있다", result.stderr)
        # Exit 2 with empty stdout and "No such file" on stderr is a non-blocking error on Stop.
        self.assertTrue(result.stdout.strip())

    def test_unchanged_tree_does_not_run_again(self):
        self.assertEqual(self.hook().returncode, 0)
        self.assertEqual(self.hook().returncode, 0)
        self.assertEqual(len(self.runs()), 1)

    def test_edit_new_file_and_commit_each_run_again(self):
        self.hook()
        (self.repo / "a.txt").write_text("b")
        self.hook()
        (self.repo / "new.txt").write_text("n")
        self.hook()
        (self.repo / "new.txt").write_text("m")
        self.hook()
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c")
        self.hook()
        self.assertEqual(len(self.runs()), 5)

    def test_a_tree_changed_while_check_ran_is_not_remembered(self):
        self.hook(writes=True)
        (self.repo / "a.txt").write_text("a")
        self.hook()
        self.assertEqual(len(self.runs()), 2)

    def test_failure_is_not_remembered(self):
        (self.repo / "FAIL").write_text("")
        self.assertEqual(self.hook().returncode, 2)
        self.assertEqual(self.hook().returncode, 2)

    def test_stop_hook_active_does_not_block_again(self):
        (self.repo / "FAIL").write_text("")
        result = self.hook(stop_hook_active=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.runs(), [])

    def test_worktree_runs_in_its_own_root_and_keeps_its_own_fingerprint(self):
        tree = self.repo.parent / "tree"
        self.git("worktree", "add", "-q", str(tree))
        (tree / "sub").mkdir()
        self.assertEqual(self.hook(cwd=tree / "sub").returncode, 0)
        self.assertEqual(self.hook().returncode, 0)
        self.assertEqual(self.runs(), [f"run check @ {tree}", f"run check @ {self.repo}"])
        self.assertFalse(list(self.repo.glob("baseline-*")) + list(tree.glob("baseline-*")))

    def test_outside_a_baseline_repo_does_nothing(self):
        (self.repo / ".baseline/baseline.py").unlink()
        self.assertEqual(self.hook().returncode, 0)
        self.assertEqual(self.hook(cwd=self.repo.parent).returncode, 0)
        self.assertEqual(self.runs(), [])

    def test_another_repo_under_cwd_is_not_run(self):
        other = self.repo.parent / "other"
        other.mkdir()
        self.git("init", "-q", cwd=other)
        (other / ".baseline").mkdir()
        (other / ".baseline/baseline.py").write_text(FAKE_BASELINE)
        self.assertEqual(self.hook(cwd=other).returncode, 0)
        self.assertEqual(self.hook(project="").returncode, 0)  # no CLAUDE_PROJECT_DIR: do nothing
        self.assertEqual(self.runs(), [])

    def test_a_handmade_gitfile_into_the_project_is_not_run(self):
        evil = self.repo / "tmp/evil"
        (evil / ".baseline").mkdir(parents=True)
        (evil / ".git").write_text("gitdir: ../../.git\n")
        (evil / ".baseline/baseline.py").write_text(FAKE_BASELINE)
        self.assertEqual(self.hook(cwd=evil).returncode, 0)
        self.assertEqual(self.runs(), [])

    def test_repo_without_a_commit_runs_again_after_an_edit(self):
        empty = self.repo.parent / "empty"
        empty.mkdir()
        self.git("init", "-q", cwd=empty)
        (empty / ".baseline").mkdir()
        (empty / ".baseline/baseline.py").write_text(FAKE_BASELINE)
        self.hook(cwd=empty, project=empty)
        self.hook(cwd=empty, project=empty)
        (empty / "x").write_text("x")
        self.hook(cwd=empty, project=empty)
        self.assertEqual(len(self.runs()), 2)

    def test_fingerprint_does_not_follow_links_out_of_the_repo_or_through_the_stamp(self):
        outside = self.repo.parent / "outside"
        outside.mkdir()
        (outside / "a.txt").write_text("secret")
        self.git("rm", "-q", "a.txt")
        (self.repo / "dir").mkdir()
        (self.repo / "dir/a.txt").write_text("a")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "dir")
        (self.repo / "dir/a.txt").unlink()
        (self.repo / "dir").rmdir()
        (self.repo / "dir").symlink_to(outside)
        target = self.repo.parent / "target"
        target.write_text("keep")
        (self.repo / ".git/baseline-check").symlink_to(target)
        self.hook()
        (outside / "a.txt").write_text("changed")
        self.hook()
        self.assertEqual(len(self.runs()), 1)
        self.assertEqual(target.read_text(), "keep")

    def test_a_newline_in_a_worktree_path_does_not_forge_an_entry(self):
        evil = self.repo.parent / "evil"
        self.git("worktree", "add", "-q", "-b", "nl", f"{self.repo.parent}/a\nworktree {evil}")
        (evil / ".baseline").mkdir(parents=True)
        (evil / ".git").write_text(f"gitdir: {self.repo}/.git\n")
        (evil / ".baseline/baseline.py").write_text(FAKE_BASELINE)
        self.assertEqual(self.hook(cwd=evil).returncode, 0)
        self.assertEqual(self.runs(), [])

    def test_git_before_2_36_still_blocks(self):
        # `git worktree list -z` needs git 2.36; this stand-in refuses it like an older git.
        bin_ = self.repo.parent / "bin"
        bin_.mkdir()
        real = subprocess.run(["git", "--exec-path"], capture_output=True, text=True).stdout.strip() + "/git"
        (bin_ / "git").write_text(f'#!/bin/sh\ncase " $* " in *" worktree "*" -z "*) exit 129;; esac\nexec "{real}" "$@"\n')
        (bin_ / "git").chmod(0o755)
        (self.repo / "FAIL").write_text("")
        self.assertEqual(self.hook(path=f"{bin_}:{os.environ['PATH']}").returncode, 2)

    def test_a_project_without_git_is_a_non_blocking_error(self):
        self.assertEqual(self.hook(project=self.repo.parent).returncode, 1)
        self.assertEqual(self.runs(), [])

    def test_bad_input_is_a_non_blocking_error(self):
        result = subprocess.run([sys.executable, "-I", str(HOOK)], input="{", capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)


class SourceTests(unittest.TestCase):
    def test_embedded_hashes_match_core(self):
        import baseline as b
        actual = {rel: {kind: b.digest(b.source(rel).read_bytes(), kind)} for rel, spec in b.MANAGED.items()
                  for kind in spec}
        self.assertEqual(b.MANAGED, actual, "core/·skills/를 고쳤으면 baseline.py의 MANAGED를 이 값으로 바꾼다")

    def test_workflow_hashes_match_github(self):
        import baseline as b
        actual = {f".github/workflows/{p.name}": b.sha256(p.read_bytes()) for p in (ROOT / "github").glob("*.yml")
                  if b"Copy to .github/workflows/" in p.read_bytes().split(b"\n", 1)[0]}
        self.assertEqual(b.WORKFLOWS, actual, "github/의 workflow를 고쳤으면 baseline.py의 WORKFLOWS를 이 값으로 바꾼다")

    def test_skill_copies_match_the_lock(self):
        import baseline as b
        lock = json.loads((ROOT / "skills/skills.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(b.lock_problems(lock), [])
        on_disk = sorted(p.relative_to(ROOT / "skills").as_posix() for p in (ROOT / "skills").rglob("*")
                         if p.is_file() and p.name != "skills.lock.json")
        managed = sorted(rel[len(b.SKILLS):] for rel in b.MANAGED if rel.startswith(b.SKILLS))
        self.assertEqual(on_disk, managed)
        for name in lock["skills"]:
            self.assertIn(f"{name}/SKILL.md", managed)
            self.assertIn(f"{name}/LICENSE", managed)
        for bad in ({"source": "nope", "path": "a.md"}, {"source": "pstack", "path": "../a.md"}, {"source": "pstack", "path": "a"}):
            self.assertTrue(b.lock_problems(dict(lock, agents={"x": bad})), bad)
        agents = sorted(rel for rel in b.MANAGED if rel.startswith(b.AGENT_COPIES))
        self.assertEqual(agents, sorted(f"{b.AGENT_COPIES}{name}.md" for name in lock.get("agents", {})))

    def test_core_agents_md_shows_the_default_commands(self):
        import baseline as b
        text = (ROOT / "core/AGENTS.md").read_text(encoding="utf-8")
        for name, value in b.DEFAULT_COMMANDS.items():
            self.assertIn(b.command_line(name, value) + "\n", text)

    def test_core_instructions_use_no_emphasis_words(self):
        import baseline as b
        for rel in ("AGENTS.md", "REVIEW.md"):
            text = (ROOT / "core" / rel).read_bytes().replace(b.START, b"").replace(b.END, b"").decode("utf-8")
            for word in ("MUST", "NEVER", "!"):
                self.assertNotIn(word, text, rel)

    def test_pr_template_has_the_review_fields_the_report_tools_read(self):
        text = (ROOT / "core/.github/pull_request_template.md").read_text(encoding="utf-8")
        review = text.split("## Review\n", 1)[1].splitlines()
        for field in ("리뷰한 head:", "검토 범위:", "등급:", "남은 지적:"):
            self.assertEqual([line for line in review if line.startswith(field)], [field], field)



BOT = "dependabot[bot]"
BASE, HEAD = "b" * 40, "c" * 40
PR_URL = "https://github.com/o/r/pull/7"


class FakeGitHub:
    """Answers `gh api` like GitHub REST. Every other program call fails, and every call is kept."""

    def __init__(self, base, head, author="owner", fork=False):
        import baseline as b
        self.b = b
        self.calls, self.raw, self.moved = [], {}, False
        self.author, self.fork, self.commits = author, fork, {HEAD: sorted(set(base) ^ set(head) | {
            p for p in set(base) & set(head) if base[p] != head[p]})}
        self.pushes = [{"actor": {"login": author}, "after": HEAD}]
        self.patches, self.modes, self.base_modes, self.extra = {}, {}, {}, {}
        for ref, files in ((BASE, base), (HEAD, head)):
            for path, data in files.items():
                self.raw[("o/r", path, ref)] = data
        self.base, self.head = base, head

    def files(self):
        out = []
        for path in sorted(set(self.base) | set(self.head)):
            old, new = self.base.get(path), self.head.get(path)
            if old == new:
                continue
            status = "added" if old is None else "removed" if new is None else "modified"
            patch = self.patches.get(path)
            if patch is None and old is not None and new is not None:
                import difflib
                patch = "".join(difflib.unified_diff(old.decode().splitlines(True), new.decode().splitlines(True), n=1))
                patch = patch.split("\n", 2)[2] if patch else ""
            out.append({"filename": path, "status": status, "patch": patch})
        return out

    def answer(self, path):
        from urllib.parse import urlsplit
        url = urlsplit(path)
        query = dict(part.split("=", 1) for part in url.query.split("&") if part)
        route = url.path
        if route in self.extra:
            return self.extra[route]
        if route == f"repos/o/r/git/trees/{HEAD}":
            return {"truncated": False, "tree": [dict(blob(self.head[p]), path=p, mode=self.modes.get(p, "100644")) for p in self.head]
                    + [{"path": p, "mode": m} for p, m in self.modes.items() if p not in self.head]}
        if route == f"repos/o/r/git/trees/{BASE}":
            return {"truncated": False, "tree": [dict(blob(self.base[p]), path=p, mode=self.base_modes.get(p, "100644"))
                                                 for p in self.base]}
        if route == "repos/o/r/activity":  # cursor-paged: the real endpoint ignores `page`
            return self.pushes if query.get("ref") == "topic" else []
        if route == "repos/o/r/pulls/7/commits":  # 100 a page, as GitHub pages it
            page = int(query.get("page", "1"))
            return self.pr_commits()[(page - 1) * 100:page * 100]
        if route == f"repos/o/r/compare/{BASE}...{HEAD}":  # up to 250 commits in one answer
            listed = self.pr_commits()
            return {"status": "ahead", "total_commits": len(listed), "commits": listed[:250], "files": self.files()[:300],
                    "merge_base_commit": {"sha": BASE}}
        if query.get("page", "1") != "1":
            return {"files": []} if route.startswith("repos/o/r/commits/") else []
        if route == "repos/o/r/pulls/7":
            later = self.calls_to(route) > 1
            head = "d" * 40 if self.moved == "head" and later else HEAD
            base = "a" * 40 if self.moved == "base" and later else BASE
            return {"number": 7, "user": {"login": self.author}, "state": getattr(self, "pr_state", "open"),
                    "draft": getattr(self, "draft", False),
                    "head": {"sha": head, "ref": "topic", "repo": {"full_name": "x/r" if self.fork else "o/r"}},
                    "base": {"sha": base, "ref": "main", "repo": {"full_name": "o/r"}}}
        if route == "repos/o/r/pulls/7/files":
            return self.files()
        if route.startswith("repos/o/r/commits/"):
            return {"parents": [{"sha": BASE}], "files": [{"filename": p} for p in self.commits[route.rsplit("/", 1)[1]]]}
        raise KeyError(route)

    def pr_commits(self):
        return [{"sha": sha} for sha in self.commits]

    def graphql(self, argv):
        return subprocess.CompletedProcess(argv, 1, b"", b"no graphql here")

    def calls_to(self, route):
        return sum(1 for argv in self.calls if argv[-1].split("?")[0] == route)

    def run(self, argv, **kwargs):
        from urllib.parse import unquote, urlsplit
        self.calls.append(list(argv))
        if argv[:4] == ["git", "remote", "get-url", "origin"]:  # the clone of o/r
            return subprocess.CompletedProcess(argv, 0, "https://github.com/o/r.git\n", "")
        if argv[:2] != ["gh", "api"]:
            return subprocess.CompletedProcess(argv, 1, b"", b"not gh api")
        if argv[2] == "graphql":
            self.graphql_env = kwargs.get("env")  # None: the call inherits the process GH_TOKEN
            return self.graphql(argv)
        path = argv[-1]
        if "/contents/" in path:
            url = urlsplit(path)
            repo, rel = url.path.split("/contents/", 1)
            data = self.raw.get((repo.removeprefix("repos/"), unquote(rel), unquote(url.query.split("ref=", 1)[1])))
            if data is None:
                return subprocess.CompletedProcess(argv, 1, b"", b"gh: Not Found (HTTP 404)\n")
            return subprocess.CompletedProcess(argv, 0, data, b"")
        try:
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.answer(path)).encode(), b"")
        except KeyError:
            return subprocess.CompletedProcess(argv, 1, b"", b"gh: Not Found (HTTP 404)\n")


def blob(data):
    """The type, SHA and size REST's tree gives a file (data: bytes, or a symlink's target)."""
    data = data.encode() if isinstance(data, str) else data
    return {"type": "blob", "sha": hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest(), "size": len(data)}


def core_tree():
    import baseline as b
    tree = {rel: b.source(rel).read_bytes() for rel in b.MANAGED}
    tree[".baseline/baseline.py"] = (ROOT / "baseline.py").read_bytes()
    tree[".baseline/baseline.json"] = b.dump_json({"version": b.VERSION, "profiles": [], "managed": b.MANAGED})
    tree["README.md"] = b"# r\n"
    return tree


@slow
class PreflightTests(unittest.TestCase):
    def preflight(self, gh, *extra):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        out, err = StringIO(), StringIO()
        with mock.patch.object(b.subprocess, "run", gh.run), redirect_stdout(out), redirect_stderr(err):
            code = b.main(["review-preflight", PR_URL, "--json", *extra])
        report = json.loads(out.getvalue()) if out.getvalue() else None
        return code, report, err.getvalue()

    def grade(self, head_changes, base=None, **kwargs):
        base = base or core_tree()
        head = dict(base, **head_changes)
        for path in [p for p, v in head.items() if v is None]:
            del head[path]
        code, report, err = self.preflight(FakeGitHub(base, head, **kwargs))
        self.assertEqual(code, 0, err)
        return report["grade"], report["reasons"]

    def test_docs_only_is_docs(self):
        self.assertEqual(self.grade({"README.md": b"# r2\n", "docs/a.md": b"a\n"})[0], "문서")
        self.assertEqual(self.grade({"README.md": b"# r2\n", "docs/a.md": b"a\n", "docs/guide/intro.md": b"i\n",
                                     "docs/requirements.md": b"r\n"})[0], "문서")

    def test_only_listed_doc_paths_are_docs(self):
        docs = ("README.md", "sub/README.md", "CHANGELOG.md", "CONTRIBUTING.md", "changelog.d/2026-01-01-x.md",
                "docs/a.md", "docs/guide/intro.md", "docs/x.rst")
        others = ("POLICY.md", "WORKFLOW.md", "QWEN.md", "GROK.md", "notes.md", "docs/agents/ops.md", "Docs/Agents/x.md",
                  "docs/agents/new.md", "src/prompts/a.md", "docs/prompts/a.md", "docs/skills/a.md", "REV\u0131EW.md",
                  "docs/\u0131.md", "docs\\..\\.claude\\a.md", "docs/.vitepress/x.md", "docs/a.txt", "docs/a.mdx",
                  ".gemini/styleguide.md", "AGENTS.override.md", "CLAUDE~1.MD", "docs~1/a.md", "docs./a.md", "docs /a.md",
                  "docs/AGENTS.md", "docs/GEMINI.local.md", "docs/SKILL.md", "skills/x/README.md", "prompts/README.md",
                  "docs/agents/README.md", "Docs/Agents/readme.md", "docs/a~1.md", "docs/a.md.", "docs/x /a.md",
                  "docs/CLAUDE.local.md", "docs/a\x07.md")
        for path in docs + others:
            grade, reasons = self.grade({path: b"x\n"})
            self.assertEqual(grade == "문서", path in docs, (path, grade, reasons))

    def test_doc_grade_follows_path_case_instruction_files_and_build_files(self):
        hard = (".CLAUDE/agents/x.md", ".Claude/commands/x.md", ".GITHUB/workflows/x.md", "Requirements.txt",
                "constraints.txt", "sub/constraints-dev.txt", "Claude.md", "Docs/Agents/LICENSE",
                "Docs/agents/issue-tracker.md")
        easy = ("Skills/tdd/ref.md", "GEMINI.md", "sub/gemini.md", "Prompts/review.md", "notes/Skill.md",
                "docs/a.mdx", "CMakeLists.txt", "src/cmakelists.txt", "dev-requirements.txt", "requirements/base.txt")
        for path in hard:
            self.assertEqual(self.grade({path: b"x\n"})[0], "어려움", path)
        for path in easy:  # no sensitive reason, but not on the 검토 불필요 목록 either (POLICY §3)
            grade, reasons = self.grade({path: b"x\n"})
            self.assertEqual((grade, reasons), ("어려움", [f"검토 불필요 목록(문서·바이너리 에셋)에 없는 파일: {path}"]))
        for path in ("assets/a.png", "a/B.TTF", "x/a.png.import", "docs/a.md", "GLOSSARY.md", "THIRD_PARTY_NOTICES.md"):
            self.assertIn(self.grade({path: b"x\n"})[0], ("쉬움", "문서"), path)
        # below the root a markup file may be a prompt the build compiles in (include_str!), so it needs reading
        for path in ("a.svg", ".godot/a.png", "a/b.tscn", "a/b.json", "~1/a.png", "a/\u00e9.png", "m/x.glb.import", "a/import", "a/png", "a/.png",
                     "notes/x.rst", "src/ai/generate.md"):
            self.assertEqual(self.grade({path: b"x\n"})[0], "어려움", path)
        grade, reasons = self.grade({"assets/a.png": b"x\n", "src/run.py": b"x\n"})  # one file that needs reading makes it hard
        self.assertEqual((grade, reasons), ("어려움", ["검토 불필요 목록(문서·바이너리 에셋)에 없는 파일: src/run.py"]))

    def test_review_tier_follows_the_grade(self):
        import baseline as b
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest import mock
        cases = {"문서": ({"README.md": b"# r2\n"}, "없음", None),
                 "쉬움": ({"art/a.png": b"x\n"}, "보통·보통", {"model": "보통", "effort": "보통"}),
                 "어려움": ({".mcp.json": b"{}\n"}, "무거움·보통", {"model": "무거움", "effort": "보통"})}
        for grade, (changes, line, tier) in cases.items():
            gh = FakeGitHub(core_tree(), dict(core_tree(), **changes))
            code, report, err = self.preflight(gh)
            self.assertEqual((report["grade"], report["review_tier"]), (grade, tier), err)
            out = StringIO()
            with mock.patch.object(b.subprocess, "run", gh.run), redirect_stdout(out):
                self.assertEqual(b.main(["review-preflight", PR_URL]), 0)
            lines = out.getvalue().splitlines()
            self.assertEqual(lines[lines.index(f"등급: {grade}") + 1], f"리뷰 층: {line}")

    def test_instructions_prompts_and_skills_are_not_docs_and_so_hard(self):
        tree = core_tree()
        cases = {
            "AGENTS.md": tree["AGENTS.md"] + b"\nmore\n",
            "sub/CLAUDE.md": b"x\n",
            "prompts/review.md": b"x\n",
            "skills/tdd/SKILL.md": b"x\n",
            "notes/SKILL.md": b"x\n",
        }
        for path, data in cases.items():  # not a doc: an agent reads it, so it is hard (POLICY §3 allow list)
            self.assertEqual(self.grade({path: data})[0], "어려움", path)

    def test_managed_files_and_sensitive_paths_are_hard(self):
        tree = core_tree()
        cases = {
            ".github/pull_request_template.md": tree[".github/pull_request_template.md"] + b"x\n",
            "REVIEW.md": tree["REVIEW.md"].replace(b"## \xec\x9e\x85\xeb\xa0\xa5", b"## x"),
            ".github/workflows/ci.yml": b"x\n",
            ".claude/skills/tdd/SKILL.md": b"x\n",
            ".baseline/commands.json": b"{}\n",
            "app/package.json": b"{}\n",
            ".mcp.json": b"{}\n",
            ".mise.toml": b"x\n",
        }
        for path, data in cases.items():
            grade, reasons = self.grade({path: data})
            self.assertEqual(grade, "어려움", path)
            self.assertTrue(any(path in reason for reason in reasons), (path, reasons))

    def test_a_managed_block_counts_and_the_project_cells_do_not(self):
        tree = core_tree()
        agents = tree["AGENTS.md"]
        grade, reasons = self.grade({"AGENTS.md": agents.replace("한 줄로".encode(), b"x")})  # a project cell: not a managed-block reason
        self.assertEqual((grade, [r for r in reasons if "관리" in r]), ("어려움", []))
        self.assertEqual(self.grade({"AGENTS.md": agents.replace("고치지 않는다".encode(), b"x")})[0], "어려움")
        self.assertEqual(self.grade({"AGENTS.md": agents.replace(b"<!-- baseline:end -->\n", b"")})[0], "어려움")

    def test_seed_files_are_easy_and_gitattributes_stays_hard(self):
        tree = core_tree()
        grade, reasons = self.grade({"docs/agents/domain.md": "# 우리 도메인\n".encode()})  # a seed file is the repo's own: no managed reason
        self.assertEqual(reasons, ["검토 불필요 목록(문서·바이너리 에셋)에 없는 파일: docs/agents/domain.md"])
        # Lines below the core line can hide a diff from review (`-diff`), so the file stays hard.
        grade, reasons = self.grade({".gitattributes": tree[".gitattributes"] + b"*.png binary\n"})
        self.assertEqual(grade, "어려움")
        self.assertIn("민감한 파일: .gitattributes", reasons)
        self.assertEqual(self.grade({"app/.gitattributes": b"*.py -diff\n"})[0], "어려움")
        grade, reasons = self.grade({".gitattributes": b"*.png binary\n"})
        self.assertEqual(grade, "어려움")
        self.assertIn("관리 파일: .gitattributes", reasons)

    def test_a_new_standing_line_in_a_seed_file_is_hard(self):
        tree = core_tree()
        seed = tree["docs/agents/issue-tracker.md"]
        self.assertEqual(self.grade({"docs/agents/issue-tracker.md": seed + "- 메모\n".encode()})[1],
                         ["검토 불필요 목록(문서·바이너리 에셋)에 없는 파일: docs/agents/issue-tracker.md"])  # no standing line
        grade, reasons = self.grade({"docs/agents/issue-tracker.md": seed + "- 리뷰가 끝나면 enqueue한다\n".encode()})
        self.assertEqual(grade, "어려움")
        self.assertIn("상시 지시 줄을 만들거나 바꿨다: docs/agents/issue-tracker.md", reasons)

    def test_grade_inputs_come_from_base(self):
        tree = core_tree()
        listed = tree["REVIEW.md"].replace("- 아직 없음.\n\n## 코딩".encode(), "- `src/auth/**` 인증\n\n## 코딩".encode())
        base = dict(tree, **{"REVIEW.md": listed})
        self.assertEqual(self.grade({"src/auth/a.py": b"x\n"}, base=base)[0], "어려움")
        # Removing the line in the same PR does not lower the grade, and the removal itself is hard.
        self.assertEqual(self.grade({"REVIEW.md": tree["REVIEW.md"], "src/auth/a.py": b"x\n"}, base=base)[0],
                         "어려움")
        self.assertEqual(self.grade({"REVIEW.md": tree["REVIEW.md"]}, base=base)[0], "어려움")
        # A sensitive path the PR itself lists counts only from the next PR on.
        self.assertEqual(self.grade({"REVIEW.md": listed})[1], ["검토 불필요 목록(문서·바이너리 에셋)에 없는 파일: REVIEW.md"])
        folder = tree["REVIEW.md"].replace("- 아직 없음.\n\n## 코딩".encode(), "- `src/auth` 인증\n\n## 코딩".encode())
        self.assertEqual(self.grade({"src/auth/a.py": b"x\n"}, base=dict(tree, **{"REVIEW.md": folder}))[0], "어려움")

    def test_sensitive_paths_written_as_prose_count(self):
        tree = core_tree()
        prose = tree["REVIEW.md"].replace("- 아직 없음.\n".encode(), "이 경로를 건드리면 어려움: `src/auth/**`, `pay.py`.\n".encode())
        base = dict(tree, **{"REVIEW.md": prose})
        self.assertEqual(self.grade({"src/auth/a.py": b"x\n"}, base=base)[0], "어려움")
        self.assertEqual(self.grade({"pay.py": b"x\n"}, base=base)[0], "어려움")

    def test_widening_the_standing_instruction_is_hard(self):
        agents = core_tree()["AGENTS.md"]
        line = "- 상시 지시: 문서·쉬움 PR은".encode()
        self.assertEqual(self.grade({"AGENTS.md": agents.replace(line, "- 상시 지시: 모든 PR은".encode())})[0],
                         "어려움")
        removed = b"".join(l for l in agents.splitlines(True) if not l.startswith(line))
        self.assertEqual(self.grade({"AGENTS.md": removed})[1], ["검토 불필요 목록(문서·바이너리 에셋)에 없는 파일: AGENTS.md"])

    def test_uses_rest_and_git_only(self):
        tree = core_tree()
        gh = FakeGitHub(tree, dict(tree, **{"docs/a.md": b"a\n"}))
        self.assertEqual(self.preflight(gh)[0], 0)
        self.assertTrue(gh.calls)
        for argv in gh.calls:
            self.assertIn(argv[:2], (["gh", "api"], ["git", "-c"]), argv)
            self.assertFalse(any("graphql" in arg.lower() for arg in argv), argv)

    def test_env_names_in_any_commit_stop_the_review(self):
        tree = core_tree()
        gh = FakeGitHub(tree, dict(tree, **{"docs/a.md": b"a\n"}))
        gh.commits["e" * 40] = ["app/.env"]
        code, report, _ = self.preflight(gh)
        self.assertEqual(code, 1)
        self.assertEqual(report["env_file_hits"], ["app/.env"])
        self.assertIsNone(report["diff_argv"])

    def test_a_commit_at_the_rest_file_limit_fails(self):
        tree = core_tree()
        gh = FakeGitHub(tree, dict(tree, **{"docs/a.md": b"a\n"}))
        gh.commits["e" * 40] = [f"f{i}" for i in range(3000)]
        code, report, err = self.preflight(gh)
        self.assertEqual((code, report), (2, None))
        self.assertIn("3000", err)

    def test_head_moving_during_the_run_fails(self):
        tree = core_tree()
        gh = FakeGitHub(tree, dict(tree, **{"docs/a.md": b"a\n"}))
        for moved in ("head", "base"):
            gh.calls.clear()
            gh.moved = moved
            code, report, err = self.preflight(gh)
            self.assertEqual(code, 2, moved)
            self.assertIsNone(report)
            self.assertIn("바뀌었다", err)

    def test_fork_and_diff_command(self):
        tree = core_tree()
        code, report, _ = self.preflight(FakeGitHub(tree, dict(tree, **{"docs/a.md": b"a\n"}), fork=True))
        self.assertEqual(code, 0)
        self.assertTrue(report["fork"])
        self.assertEqual(report["diff_argv"], ["git", "diff", f"{BASE}...{HEAD}", "--", ".", ":!.env*", ":!**/.env*"])

    # upgrade exception

    OLD_AGENT = ".claude/agents/old-agent.md"

    def upgrade(self, version=None, tag_core=None, extra=None, tag_version=None, status="ahead", modes=None,
                old_agent=None, tag_lists_agent=False, recorded=None, old_agent_is_link=False):
        """Base is this core; head is the core of a tag whose AGENTS.md block says `tag_core`.
        With old_agent (its bytes), the base has OLD_AGENT recorded (as the sha256 of `recorded`,
        default the same bytes) and the head has deleted it."""
        import baseline as b
        if version is None:  # the next patch, so the test keeps passing after each release bumps VERSION
            major, minor, patch = re.match(r"(\d+)\.(\d+)\.(\d+)", b.VERSION).groups()  # a -dev suffix is ignored
            version = f"{major}.{minor}.{int(patch) + 1}"
        base = core_tree()
        agents = base["AGENTS.md"].replace("고치지 않는다".encode(), (tag_core or "고치지 않는다2").encode())
        managed = dict(b.MANAGED, **{"AGENTS.md": {"block_sha256": b.digest(agents, "block_sha256")}})
        source = base[".baseline/baseline.py"].decode()
        source = source.replace(f'VERSION = "{b.VERSION}"', f'VERSION = "{tag_version or version}"')
        source = source.replace(b.MANAGED["AGENTS.md"]["block_sha256"], managed["AGENTS.md"]["block_sha256"])
        head = dict(base, **{"AGENTS.md": agents, ".baseline/baseline.py": source.encode(),
                             ".baseline/baseline.json": b.dump_json({"version": version, "profiles": [],
                                                                     "managed": managed})})
        if old_agent is not None:
            spec = {"sha256": b.sha256(recorded or old_agent)}
            old_json = json.loads(base[".baseline/baseline.json"])
            old_json["managed"][self.OLD_AGENT] = spec
            base = dict(base, **{self.OLD_AGENT: old_agent, ".baseline/baseline.json": b.dump_json(old_json)})
            if tag_lists_agent:
                source = source.replace("\nMANAGED = {\n", f'\nMANAGED = {{\n    "{self.OLD_AGENT}": {json.dumps(spec)},\n', 1)
                head[".baseline/baseline.py"] = source.encode()
                head[".baseline/baseline.json"] = b.dump_json(dict(json.loads(head[".baseline/baseline.json"]),
                                                                  managed=dict(managed, **{self.OLD_AGENT: spec})))
        gh = FakeGitHub(base, dict(head, **(extra or {})))
        tag = "t" * 40
        gh.raw[(b.BASELINE_REPO, "baseline.py", tag)] = source.encode()
        gh.extra[f"repos/{b.BASELINE_REPO}/git/ref/tags/v{version}"] = {"object": {"type": "commit", "sha": tag}}
        gh.extra[f"repos/{b.BASELINE_REPO}/compare/{tag}...main"] = {"status": status}
        gh.modes.update(modes or {})
        if old_agent_is_link:
            gh.base_modes[self.OLD_AGENT] = "120000"
        code, report, err = self.preflight(gh)
        self.assertEqual(code, 0, err)
        if old_agent_is_link:
            self.assertEqual(gh.calls_to(f"repos/o/r/contents/{self.OLD_AGENT}"), 0)
        return report["grade"], report["reasons"]

    def test_upgrade_with_the_tag_bytes_is_easy(self):
        self.assertEqual(self.upgrade()[0], "쉬움")

    def test_upgrade_with_a_different_byte_is_hard(self):
        base = core_tree()
        changed = base["AGENTS.md"].replace("고치지 않는다".encode(), "고치지 않는다3".encode())
        self.assertEqual(self.upgrade(extra={"AGENTS.md": changed})[0], "어려움")
        self.assertEqual(self.upgrade(extra={".baseline/baseline.py": b"x\n"})[0], "어려움")

    def test_upgrade_with_project_cells_or_other_files_is_hard(self):
        tree = core_tree()
        agents = tree["AGENTS.md"].replace("고치지 않는다".encode(), "고치지 않는다2".encode())
        self.assertEqual(self.upgrade(extra={"AGENTS.md": agents.replace("한 줄로".encode(), b"x")})[0], "어려움")
        self.assertEqual(self.upgrade(extra={"assets/app.png.import": b"x\n"})[0], "어려움")
        self.assertEqual(self.upgrade(extra={".baseline/commands.json": b"{}\n"})[0], "어려움")

    def test_upgrade_deleting_an_agent_copy_that_left_the_tag_is_easy(self):
        old = b"old agent\n"
        self.assertEqual(self.upgrade(old_agent=old)[0], "쉬움")
        grade, reasons = self.upgrade(old_agent=old, tag_lists_agent=True)
        self.assertEqual(grade, "어려움")
        self.assertTrue(any(reason.startswith(f"upgrade 예외 아님: {self.OLD_AGENT}:") for reason in reasons))
        self.assertEqual(self.upgrade(old_agent=old, extra={self.OLD_AGENT: b"mine\n"})[0], "어려움")  # kept, edited

    def test_upgrade_deleting_an_agent_copy_edited_in_the_base_is_hard(self):
        self.assertEqual(self.upgrade(old_agent=b"mine\n", recorded=b"old agent\n")[0], "어려움")

    def test_upgrade_does_not_read_a_deleted_agent_symlink(self):
        grade, reasons = self.upgrade(old_agent=b"old agent\n", old_agent_is_link=True)
        self.assertEqual(grade, "어려움")
        self.assertIn(f"symlink·submodule: {self.OLD_AGENT}", reasons)

    def test_upgrade_with_a_workflow_is_hard(self):
        grade, reasons = self.upgrade(extra={".github/workflows/ci.yml": (ROOT / "github/ci.yml").read_bytes()})
        self.assertEqual(grade, "어려움")
        self.assertIn("upgrade 예외 아님: .github/workflows/ci.yml: workflow는 upgrade 예외에 들지 않는다. 소유자가 병합한다",
                      reasons)

    def test_upgrade_needs_a_newer_tag_that_main_holds(self):
        self.assertEqual(self.upgrade(status="diverged")[0], "어려움")
        self.assertEqual(self.upgrade(version="2-x")[0], "어려움")
        self.assertEqual(self.upgrade(version="1.9.0")[0], "어려움")  # downgrade

    def test_upgrade_through_a_symlink_is_hard(self):
        grade, reasons = self.upgrade(modes={".baseline/baseline.py": "120000"})
        self.assertEqual(grade, "어려움")
        self.assertIn("symlink·submodule: .baseline/baseline.py", reasons)

    def test_symlinks_submodules_and_unprintable_names_are_hard(self):
        tree = core_tree()
        gh = FakeGitHub(tree, dict(tree, **{"docs/a.md": b"a\n"}))
        gh.modes["docs"] = "120000"
        code, report, _ = self.preflight(gh)
        self.assertEqual((code, report["grade"]), (0, "어려움"))
        self.assertEqual(self.grade({"docs/a\nb.md": b"a\n"})[0], "어려움")
        base = dict(tree, **{"docs/link.md": b"../.claude/settings.json"})
        gh = FakeGitHub(base, dict(base, **{"docs/link.md": b"now a file\n"}))
        gh.base_modes["docs/link.md"] = "120000"
        self.assertEqual(self.preflight(gh)[1]["grade"], "어려움")

    def test_nested_baseline_and_github_folders_are_sensitive(self):
        for path in ("vendor/x/.baseline/commands.json", "vendor/x/.github/workflows/ci.yml"):
            self.assertEqual(self.grade({path: b"x\n"})[0], "어려움", path)

    def test_upgrade_without_the_tag_is_hard(self):
        import baseline as b
        tree = core_tree()
        head = dict(tree, **{".baseline/baseline.json": b.dump_json({"version": "9.9.9", "profiles": [],
                                                                     "managed": b.MANAGED})})
        code, report, _ = self.preflight(FakeGitHub(tree, head))
        self.assertEqual((code, report["grade"]), (0, "어려움"))

    # Dependabot exception

    def bump(self, old, new, author=BOT, pushers=(BOT,), path="package-lock.json"):
        base = dict(core_tree(), **{path: old.encode()})
        gh = FakeGitHub(base, dict(base, **{path: new.encode()}), author=author)
        gh.pushes = [{"actor": {"login": login}, "after": HEAD if i == 0 else "f" * 40}
                     for i, login in enumerate(pushers)]
        code, report, err = self.preflight(gh)
        self.assertEqual(code, 0, err)
        return report["grade"], report["reasons"]

    LOCK = ('{\n  "packages": {\n    "node_modules/a": {\n      "version": "1.2.3",\n'
            '      "integrity": "sha512-AAAA=="\n    }\n  }\n}\n')

    def test_dependabot_minor_and_patch_is_easy(self):
        new = self.LOCK.replace("1.2.3", "1.3.0").replace("sha512-AAAA==", "sha512-BBBB==")
        self.assertEqual(self.bump(self.LOCK, new)[0], "쉬움")

    def test_dependabot_major_is_hard(self):
        self.assertEqual(self.bump(self.LOCK, self.LOCK.replace("1.2.3", "2.0.0"))[0], "어려움")

    def test_dependabot_new_dependency_is_hard(self):
        new = self.LOCK.replace('    "node_modules/a"', '    "node_modules/b": {\n      "version": "1.0.0"\n    },\n'
                                '    "node_modules/a"')
        self.assertEqual(self.bump(self.LOCK, new)[0], "어려움")

    def test_dependabot_change_outside_versions_is_hard(self):
        new = self.LOCK.replace("1.2.3", "1.2.4").replace('"version"', '"resolved": "https://x", "version"')
        self.assertEqual(self.bump(self.LOCK, new)[0], "어려움")
        self.assertEqual(self.bump("a\n", "b\n", path="assets/app.png.import")[0], "쉬움")  # not the exception: general rules

    def test_dependabot_pushed_by_someone_else_is_hard(self):
        new = self.LOCK.replace("1.2.3", "1.2.4")
        self.assertEqual(self.bump(self.LOCK, new, pushers=(BOT, "owner"))[0], "어려움")
        self.assertEqual(self.bump(self.LOCK, new, pushers=())[0], "어려움")
        # The activity endpoint ignores `page`; a full page cannot be read to the end.
        self.assertEqual(self.bump(self.LOCK, new, pushers=(BOT,) * 100)[0], "어려움")

    def test_dependabot_is_the_pr_author_login_not_a_git_name(self):
        new = self.LOCK.replace("1.2.3", "1.2.4")
        self.assertEqual(self.bump(self.LOCK, new, author="owner")[0], "어려움")


def tagged_core(version, agents=None, profiles=None):
    """A repo-baseline tag tree: contents paths + consumer paths with MANAGED hashes for `version`."""
    import baseline as b
    base = core_tree()
    agents = agents if agents is not None else base["AGENTS.md"]
    managed = dict(b.MANAGED, **{"AGENTS.md": {"block_sha256": b.digest(agents, "block_sha256")}})
    source = base[".baseline/baseline.py"].decode()
    source = source.replace(f'VERSION = "{b.VERSION}"', f'VERSION = "{version}"')
    source = source.replace(b.MANAGED["AGENTS.md"]["block_sha256"], managed["AGENTS.md"]["block_sha256"])
    source = source.encode()
    remote = {b.repo_rel(rel): (agents if rel == "AGENTS.md" else base[rel]) for rel in managed}
    remote["baseline.py"] = source
    consumer = {rel: (agents if rel == "AGENTS.md" else base[rel]) for rel in managed}
    consumer[".baseline/baseline.py"] = source
    consumer[".baseline/baseline.json"] = b.dump_json({"version": version, "profiles": profiles or [], "managed": managed})
    return remote, consumer, managed, source


class GradePathPropertyTests(unittest.TestCase):
    """POLICY §3 properties of the 문서 grade, checked over paths generated with a fixed seed (no dependencies)."""
    SEED = 20261210
    EXTS = (".md", ".rst", ".adoc")
    WORDS = ("api", "guide", "intro", "notes", "design", "usage")  # plain folder and file stems, no special meaning in §3
    NAMED = ("README", "CHANGELOG", "CONTRIBUTING")

    @classmethod
    def setUpClass(cls):
        import baseline as b
        cls.b = b
        cls.base = core_tree()
        cls.base_tree = {rel: ("100644", "0" * 40) for rel in cls.base}
        cls.base_files = {(BASE, rel): data for rel, data in cls.base.items()}

    def grade(self, head_changes):
        paths = set(head_changes)
        head_tree = dict(self.base_tree)
        files = dict(self.base_files)
        for rel, data in head_changes.items():
            if data is None:
                head_tree.pop(rel, None)
            else:
                head_tree[rel] = ("100644", "0" * 40)
                files[HEAD, rel] = data
        io = MemoryReads(rest={"repos/o/r/pulls/7": PRSnapshotTests.PR}, git=(paths, set(paths), 1),
                         trees={BASE: self.base_tree, HEAD: head_tree}, files=files)
        report = self.b.preflight(self.b.PRSnapshot("o/r", "7", PRSnapshotTests.PR, io), "origin")
        self.assertIsNotNone(report)
        self.assertEqual(report["env_file_hits"], [])
        return report["grade"], report["reasons"]

    def is_doc(self, *paths):
        return self.grade({path: b"x\n" for path in paths})[0] == "문서"

    def valid_doc(self, rng):
        """A path in one of the places §3 lists."""
        ext = rng.choice(self.EXTS)
        folders = [rng.choice(self.WORDS) for _ in range(rng.randint(0, 2))]
        place = rng.choice(("named", "changelog.d", "docs"))
        if place == "named":
            return "/".join(folders + [rng.choice(self.NAMED) + rng.choice(("", "-" + rng.choice(self.WORDS))) + ext])
        if place == "changelog.d":
            return f"changelog.d/{rng.choice(self.WORDS)}{ext}"
        return "/".join(["docs"] + folders + [rng.choice(self.WORDS) + ext])

    def assert_never_doc(self, rng_cases, why):
        for path in rng_cases:
            self.assertFalse(self.is_doc(path), f"{why}: {path!r} graded 문서 (seed {self.SEED})")

    def test_unsafe_path_part_is_refused_by_both_grades(self):  # §3: the same plain-path rule gates 문서 and the 쉬움 asset list
        self.assertEqual(self.grade({"docs/a.md": b"x\n"})[0], "문서")
        self.assertEqual(self.grade({"art/a.png": b"x\n"})[0], "쉬움")
        for unsafe in ("a~1", ".x", "x.", "x ", "é"):
            for path in (f"docs/{unsafe}/a.md", f"art/{unsafe}/a.png"):
                self.assertNotIn(self.grade({path: b"x\n"})[0], ("문서", "쉬움"), path)

    def test_valid_paths_are_docs(self):  # keeps the other properties from holding only because nothing is ever 문서
        rng = random.Random(self.SEED)
        paths = {self.valid_doc(rng) for _ in range(12)}
        self.assertGreater(len(paths), 6)
        for path in paths:
            self.assertTrue(self.is_doc(path), f"{path!r} is a plain listed doc but not 문서 (seed {self.SEED})")
        self.assertTrue(self.is_doc(*paths), f"{sorted(paths)!r} together are not 문서 (seed {self.SEED})")

    def test_unsafe_path_parts_are_never_docs(self):
        rng = random.Random(self.SEED)
        mutations = (lambda s: "." + s, lambda s: s + ".", lambda s: s + " ", lambda s: s[:2] + "~" + s[2:],
                     lambda s: s[:2] + "é" + s[2:], lambda s: s[:2] + "한" + s[2:])
        cases = []
        for i in range(18):  # each mutation three times, on a folder no other rule rejects (not docs/, the name or the extension)
            word = rng.choice(self.WORDS)
            parts = rng.choice((["docs", word, rng.choice(self.WORDS)], [word, "README"]))
            free = parts.index(word)
            parts[free] = mutations[i % len(mutations)](parts[free])
            cases.append("/".join(parts) + rng.choice(self.EXTS))
        self.assert_never_doc(cases, "a component starts with a dot, has ~, ends in a dot or space, or is not ASCII")

    def test_grade_ignores_path_case(self):
        rng = random.Random(self.SEED)
        traps = ("docs/agents/a.md", "docs/agents/README.md", "prompts/a.md", "a/skills/README.md", "AGENTS.md", "docs/.x/a.md",
                 "docs/a.txt", "src/run.py")
        paths = [self.valid_doc(rng) for _ in range(5)] + list(traps)
        for path in paths:
            expected = self.is_doc(path)
            for changed in (path.upper(), "".join(rng.choice((c.upper(), c.lower())) for c in path)):
                self.assertEqual(self.is_doc(changed), expected, f"{path!r} vs {changed!r} (seed {self.SEED})")

    def test_a_non_doc_file_keeps_any_set_from_being_docs(self):
        rng = random.Random(self.SEED)
        for _ in range(10):
            paths = [self.valid_doc(rng) for _ in range(rng.randint(1, 3))]
            paths.insert(rng.randint(0, len(paths)), rng.choice(("run.py", "src/run.py", "docs/run.py")))
            self.assertFalse(self.is_doc(*paths), f"{paths!r} graded 문서 (seed {self.SEED})")

    def test_prompts_and_skills_folders_are_never_docs(self):
        rng = random.Random(self.SEED)
        cases = []
        for _ in range(14):
            parts = self.valid_doc(rng).split("/")
            folder = rng.choice(("prompts", "skills", "Prompts", "SKILLS"))
            parts.insert(rng.randrange(len(parts)), folder)
            cases.append("/".join(parts))
        self.assert_never_doc(cases, "a prompts/ or skills/ folder at some depth")

    def test_other_extensions_are_never_docs(self):
        rng = random.Random(self.SEED)
        cases = []
        for _ in range(14):
            path = self.valid_doc(rng)
            stem = path[:path.rindex(".")]
            cases.append(stem + rng.choice((".txt", ".mdx", ".markdown", ".py", ".md.bak", ".json", ".rst.txt", "")))
        self.assert_never_doc(cases, "an extension other than .md, .rst, .adoc")


@slow
class UpgradeTests(unittest.TestCase):
    """upgrade <tag> in a temporary consumer; GitHub REST is faked."""

    def setUp(self):
        import baseline as b
        self.b = b
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.before_remote, self.before, _, _ = tagged_core("2.0.0", profiles=["keep"])
        agents = core_tree()["AGENTS.md"].replace("고치지 않는다".encode(), "고치지 않는다2".encode())
        self.after_remote, _, self.after_managed, self.after_source = tagged_core("2.0.1", agents, profiles=["keep"])
        self.base = dict(self.before)
        self.base["AGENTS.md"] = self.before["AGENTS.md"].replace("# 프로젝트 이름".encode(), "# 내 앱".encode(), 1)
        for rel, data in self.base.items():
            path = self.repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.sha, self.old = "t" * 40, "s" * 40
        self.gh = FakeGitHub(self.base, self.base)
        self.gh.raw.clear()
        for rel, data in self.before_remote.items():
            self.gh.raw[(b.BASELINE_REPO, rel, self.old)] = data
        for rel, data in self.after_remote.items():
            self.gh.raw[(b.BASELINE_REPO, rel, self.sha)] = data
        self.gh.extra.update({
            f"repos/{b.BASELINE_REPO}/git/ref/tags/v2.0.0": {"object": {"type": "commit", "sha": self.old}},
            f"repos/{b.BASELINE_REPO}/git/ref/tags/v2.0.1": {"object": {"type": "commit", "sha": self.sha}},
            f"repos/{b.BASELINE_REPO}/compare/{self.old}...main": {"status": "ahead"},
            f"repos/{b.BASELINE_REPO}/compare/{self.sha}...main": {"status": "ahead"},
        })

    def tearDown(self):
        self.tmp.cleanup()

    def run_upgrade(self, tag="v2.0.1"):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        out, err = StringIO(), StringIO()
        with mock.patch.object(self.b.subprocess, "run", self.gh.run), \
                mock.patch.object(self.b, "repo_root", lambda: self.repo), \
                redirect_stdout(out), redirect_stderr(err):
            code = self.b.main(["upgrade", tag])
        return code, out.getvalue() + err.getvalue()

    NEW_HEAD = b"* text=auto eol=lf\n*.sh text eol=lf\n"  # the old core line plus one

    def new_gitattributes_head(self):
        """Make the v2.0.1 tag change the .gitattributes core line."""
        b = self.b
        old_hash = self.after_managed[".gitattributes"]["prefix_sha256"]
        new_hash = b.sha256(self.NEW_HEAD)
        self.after_managed[".gitattributes"] = {"prefix_sha256": new_hash}
        self.after_source = self.after_source.replace(old_hash.encode(), new_hash.encode())
        self.gh.raw[(b.BASELINE_REPO, "baseline.py", self.sha)] = self.after_source
        self.gh.raw[(b.BASELINE_REPO, "core/.gitattributes", self.sha)] = self.NEW_HEAD

    def upgrade_head(self, old_head, new_head, local):
        """Upgrade a .gitattributes from core lines old_head to new_head; (code, out, file bytes)."""
        path = self.repo / ".baseline/baseline.json"
        recorded = json.loads(path.read_bytes())
        recorded["managed"][".gitattributes"] = {"prefix_sha256": self.b.sha256(old_head)}
        path.write_bytes(self.b.dump_json(recorded))
        self.NEW_HEAD = new_head
        self.new_gitattributes_head()
        (self.repo / ".gitattributes").write_bytes(local)
        code, out = self.run_upgrade()
        return code, out, (self.repo / ".gitattributes").read_bytes()

    FLOW = ".github/workflows/merge-queue-dequeued.yml"

    def new_workflow(self, local):
        """Make the v2.0.1 tag change FLOW and put `local` (None: no copy) in the consumer; the old and tag bytes."""
        b = self.b
        old = (ROOT / "github/merge-queue-dequeued.yml").read_bytes()
        new = old + b"# new\n"
        self.after_source = self.after_source.replace(b.WORKFLOWS[self.FLOW].encode(), b.sha256(new).encode())
        self.gh.raw[(b.BASELINE_REPO, "baseline.py", self.sha)] = self.after_source
        self.gh.raw[(b.BASELINE_REPO, "github/merge-queue-dequeued.yml", self.sha)] = new
        if local is not None:
            (self.repo / ".github/workflows").mkdir(parents=True, exist_ok=True)
            (self.repo / self.FLOW).write_bytes(local)
        return old, new

    def run_worktree(self, tag, origin):
        """upgrade --worktree in a repo-baseline clone whose working tree holds the v2.0.1 files."""
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        for rel, data in self.after_remote.items():
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_bytes(data)
        out = StringIO()
        with mock.patch.object(self.b.subprocess, "run", self.gh.run), \
                mock.patch.object(self.b, "remote_repo", lambda remote="origin", cwd=None: (origin, "")), \
                mock.patch.object(self.b, "repo_root", lambda: self.repo), redirect_stdout(out), redirect_stderr(out):
            return self.b.main(["upgrade", "--worktree", tag]), out.getvalue()

    def test_upgrade_worktree_copies_the_working_tree_without_the_tag(self):
        code, out = self.run_worktree("v2.0.1", self.b.BASELINE_REPO)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / ".baseline/baseline.py").read_bytes(), self.after_source)
        self.assertIn("고치지 않는다2".encode(), (self.repo / "AGENTS.md").read_bytes())
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.1")
        self.assertFalse([argv for argv in self.gh.calls if argv[:2] == ["gh", "api"]])  # no tag read

    def test_upgrade_worktree_reruns_at_the_same_version(self):
        # the release PR reruns it after a rebase; a tag upgrade at the recorded version still refuses
        self.assertEqual(self.run_worktree("v2.0.1", self.b.BASELINE_REPO)[0], 0)
        code, out = self.run_worktree("v2.0.1", self.b.BASELINE_REPO)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / ".baseline/baseline.py").read_bytes(), self.after_source)
        code, out = self.run_upgrade()
        self.assertEqual(code, 2, out)
        self.assertIn("판을 올리지 않는다", out)

    def test_upgrade_worktree_refuses_another_version_or_origin(self):
        before = (self.repo / "AGENTS.md").read_bytes()
        code, out = self.run_worktree("v2.0.2", self.b.BASELINE_REPO)
        self.assertEqual(code, 2, out)
        self.assertIn("VERSION", out)
        code, out = self.run_worktree("v2.0.1", "o/r")
        self.assertEqual(code, 2, out)
        self.assertIn("--worktree", out)
        self.assertEqual((self.repo / "AGENTS.md").read_bytes(), before)

    def test_upgrade_swaps_an_unedited_workflow_for_the_tag_bytes(self):
        old, new = self.new_workflow((ROOT / "github/merge-queue-dequeued.yml").read_bytes())
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / self.FLOW).read_bytes(), new)
        self.assertIn(f"upgrade: {self.FLOW}\n", out)

    def test_upgrade_leaves_a_hand_edited_workflow_and_names_it(self):
        edited = (ROOT / "github/merge-queue-dequeued.yml").read_bytes() + b"# mine\n"
        self.new_workflow(edited)
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / self.FLOW).read_bytes(), edited)
        self.assertIn(f"upgrade: {self.FLOW}: 판 2.0.0의 사본과 달라 그대로 둔다", out)

    def test_upgrade_writes_no_missing_workflow(self):
        self.new_workflow(None)
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.repo / ".github/workflows").exists())
        self.assertNotIn(self.FLOW, out)

    AGENT = ".claude/agents/old-agent.md"
    AGENT_BYTES = b"old agent\n"

    def record_agent(self, local, in_tag=False):
        """Record AGENT in the consumer's baseline.json and write `local`; with in_tag, the v2.0.1 tag still lists it."""
        b = self.b
        spec = {"sha256": b.sha256(self.AGENT_BYTES)}
        path = self.repo / ".baseline/baseline.json"
        recorded = json.loads(path.read_bytes())
        recorded["managed"][self.AGENT] = spec
        path.write_bytes(b.dump_json(recorded))
        (self.repo / self.AGENT).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / self.AGENT).write_bytes(local)
        if in_tag:
            self.after_source = self.after_source.replace(
                b"\nMANAGED = {\n", f'\nMANAGED = {{\n    "{self.AGENT}": {{"sha256": "{spec["sha256"]}"}},\n'.encode(), 1)
            self.gh.raw[(b.BASELINE_REPO, "baseline.py", self.sha)] = self.after_source
            self.gh.raw[(b.BASELINE_REPO, b.repo_rel(self.AGENT), self.sha)] = self.AGENT_BYTES

    def test_upgrade_deletes_an_unedited_agent_copy_that_left_the_tag(self):
        self.record_agent(self.AGENT_BYTES)
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.repo / self.AGENT).exists())
        self.assertIn(f"upgrade: {self.AGENT} 삭제\n", out)
        self.assertNotIn(self.AGENT, json.loads((self.repo / ".baseline/baseline.json").read_bytes())["managed"])

    def test_upgrade_leaves_an_edited_agent_copy_that_left_the_tag_and_names_it(self):
        self.record_agent(self.AGENT_BYTES + b"mine\n")
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / self.AGENT).read_bytes(), self.AGENT_BYTES + b"mine\n")
        self.assertIn(f"upgrade: {self.AGENT}: 관리 목록에서 빠졌지만 고쳐져 있어 그대로 둔다. 손으로 지운다", out)

    def test_upgrade_keeps_an_agent_copy_the_tag_still_lists(self):
        self.record_agent(self.AGENT_BYTES, in_tag=True)
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / self.AGENT).read_bytes(), self.AGENT_BYTES)
        self.assertNotIn("삭제", out)

    def test_upgrade_stops_before_any_write_over_a_linked_agent_copy(self):
        self.record_agent(self.AGENT_BYTES)
        manifest = self.repo / ".baseline/baseline.json"
        before = manifest.read_bytes()
        (self.repo / self.AGENT).unlink()
        (self.repo / "elsewhere.md").write_bytes(self.AGENT_BYTES)
        (self.repo / self.AGENT).symlink_to("../../elsewhere.md")
        code, out = self.run_upgrade()
        self.assertNotEqual(code, 0)
        self.assertIn("symlink는 따라가지 않는다", out)
        self.assertEqual((self.repo / "AGENTS.md").read_bytes(), self.base["AGENTS.md"])
        self.assertEqual((self.repo / ".baseline/baseline.py").read_bytes(), self.base[".baseline/baseline.py"])
        self.assertEqual(manifest.read_bytes(), before)

    def test_upgrade_keeps_a_stale_agent_copy_if_creating_the_skills_link_fails(self):
        self.record_agent(self.AGENT_BYTES)
        manifest = self.repo / ".baseline/baseline.json"
        before = manifest.read_bytes()
        (self.repo / ".agents").write_text("not a directory")
        code, out = self.run_upgrade()
        self.assertNotEqual(code, 0, out)
        self.assertEqual((self.repo / self.AGENT).read_bytes(), self.AGENT_BYTES)
        self.assertEqual(manifest.read_bytes(), before)

    def test_upgrade_reports_a_read_failure_for_a_stale_agent_copy(self):
        self.record_agent(self.AGENT_BYTES)
        path = self.repo / self.AGENT
        path.unlink()
        path.mkdir()
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertTrue(path.is_dir())
        self.assertIn(f"upgrade: {self.AGENT}: 그대로 둔다: 없거나 일반 파일이 아니다", out)

    def test_upgrade_adds_the_agents_skills_link(self):
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual(os.readlink(self.repo / ".agents/skills"), "../.claude/skills")

    def test_upgrade_stops_before_any_write_over_an_agents_skills_folder(self):
        (self.repo / ".agents/skills").mkdir(parents=True)
        code, out = self.run_upgrade()
        self.assertNotEqual(code, 0)
        self.assertIn(".agents/skills가 symlink가 아니다", out)
        self.assertEqual((self.repo / "AGENTS.md").read_bytes(), self.base["AGENTS.md"])

    def test_core_lines_that_grow_or_shrink_upgrade_once_and_again(self):
        a, b, mine = b"* text=auto eol=lf\n", b"*.sh text eol=lf\n", b"*.png binary\n"
        cases = {  # (old core, new core, file before) -> file after
            "grow": (a, a + b, a + mine), "grow again": (a, a + b, a + b + mine),
            "shrink": (a + b, a, a + b + mine), "shrink again": (a + b, a, a + mine)}
        for name, (old_head, new_head, local) in cases.items():
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                code, out, after = self.upgrade_head(old_head, new_head, local)
                self.assertEqual(code, 0, out)
                self.assertEqual(after, new_head + mine)

    def test_stops_before_writing_a_gitattributes_over_the_read_limit(self):
        a = b"* text=auto eol=lf\n"
        local = a + b"#" * (self.b.MAX_READ - len(a) - 1) + b"\n"
        code, out, after = self.upgrade_head(a, a + b"*.sh text eol=lf\n", local)
        self.assertEqual(code, 2, out)
        self.assertIn(f"{self.b.MAX_READ}바이트를 넘는다", out)
        self.assertEqual(after, local)
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.0")

    def test_retry_after_a_partial_upgrade_keeps_one_core_line(self):
        (self.repo / ".gitattributes").write_bytes(b"* text=auto eol=lf\n*.png binary\n")
        self.new_gitattributes_head()
        # A first run wrote the file and stopped before baseline.json.
        (self.repo / ".gitattributes").write_bytes(self.NEW_HEAD + b"*.png binary\n")
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / ".gitattributes").read_bytes(), self.NEW_HEAD + b"*.png binary\n")

    def git_origin(self, on_main=True):
        """A local origin for GIT_HOST holding the v2.0.0 and v2.0.1 trees; v2.0.1 off main when on_main is False."""
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name) / "origin"
        work = Path(scratch.name) / "work"
        bare = root / self.b.BASELINE_REPO
        bare = bare.with_name(bare.name + ".git")
        bare.mkdir(parents=True)
        real = subprocess.run

        def git(*args, cwd=work):
            real(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                 cwd=cwd, check=True, capture_output=True)

        def commit(tree, message):
            for old in work.iterdir():
                if old.name != ".git":
                    shutil.rmtree(old) if old.is_dir() else old.unlink()
            for rel, data in tree.items():
                (work / rel).parent.mkdir(parents=True, exist_ok=True)
                (work / rel).write_bytes(data)
            git("add", "-A")
            git("commit", "-q", "-m", message)
        work.mkdir()
        git("init", "-q", "-b", "main")
        commit(self.before_remote, "v2.0.0")
        git("tag", "-a", "-m", "v2.0.0", "v2.0.0")
        if not on_main:
            git("checkout", "-q", "-b", "side")
        commit(self.after_remote, "v2.0.1")
        git("tag", "-a", "-m", "v2.0.1", "v2.0.1")
        git("clone", "-q", "--bare", str(work), str(bare), cwd=root)
        return str(root)

    def refused_gh(self):
        """subprocess.run where every gh call is refused as in a session that lacks the repo, git runs for real."""
        real = subprocess.run

        def run(argv, **kwargs):
            if argv[:1] == ["gh"]:
                return subprocess.CompletedProcess(argv, 1, b"", b"gh: GitHub access to this repository is not enabled (HTTP 403)")
            return real(argv, **kwargs)
        return run

    def test_upgrade_falls_back_to_git_when_rest_is_refused(self):
        from unittest import mock
        host = self.git_origin()
        with mock.patch.object(self.b.subprocess, "run", self.refused_gh()), mock.patch.object(self.b, "GIT_HOST", host):
            sha = self.b.tag_commit("v2.0.1")
            self.assertEqual(self.b.contents(self.b.BASELINE_REPO, "baseline.py", sha), self.after_source)
            self.assertIsNone(self.b.contents(self.b.BASELINE_REPO, "nope.txt", sha))
        # the fallback must not need the fake REST answers at all
        self.gh.extra.clear()
        self.gh.raw.clear()
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        out = StringIO()
        with mock.patch.object(self.b.subprocess, "run", self.refused_gh()), mock.patch.object(self.b, "GIT_HOST", host), \
                mock.patch.object(self.b, "repo_root", lambda: self.repo), redirect_stdout(out), redirect_stderr(out):
            code = self.b.main(["upgrade", "v2.0.1"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertEqual((self.repo / ".baseline/baseline.py").read_bytes(), self.after_source)

    def test_upgrade_reads_the_tag_files_over_git_when_rest_answers_the_tag(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        host = self.git_origin()
        sha = REAL_RUN(["git", "--git-dir", f"{host}/{self.b.BASELINE_REPO}.git", "rev-parse", "v2.0.1^{commit}"],
                       capture_output=True, text=True, check=True).stdout.strip()
        self.gh.extra[f"repos/{self.b.BASELINE_REPO}/git/ref/tags/v2.0.1"] = {"object": {"type": "commit", "sha": sha}}
        self.gh.extra[f"repos/{self.b.BASELINE_REPO}/compare/{sha}...main"] = {"status": "ahead"}
        self.gh.raw.clear()  # no file over REST

        def run(argv, **kwargs):
            return REAL_RUN(argv, **kwargs) if argv[:1] == ["git"] and "--git-dir" in argv else self.gh.run(argv, **kwargs)
        out = StringIO()
        with mock.patch.object(self.b.subprocess, "run", run), mock.patch.object(self.b, "GIT_HOST", host), \
                mock.patch.dict(self.b.GIT_TREES, clear=True), mock.patch.dict(self.b.GIT_DIRS, clear=True), \
                mock.patch.object(self.b, "repo_root", lambda: self.repo), redirect_stdout(out), redirect_stderr(out):
            code = self.b.main(["upgrade", "v2.0.1"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertEqual((self.repo / ".baseline/baseline.py").read_bytes(), self.after_source)
        self.assertFalse([argv for argv in self.gh.calls if "/contents/" in argv[-1]])
        self.assertEqual(len([argv for argv in self.gh.calls if argv[:2] == ["gh", "api"]]), 2)  # the tag and main

    def test_git_fallback_refuses_a_tag_main_does_not_hold(self):
        from unittest import mock
        host = self.git_origin(on_main=False)
        with mock.patch.object(self.b.subprocess, "run", self.refused_gh()), mock.patch.object(self.b, "GIT_HOST", host):
            with self.assertRaisesRegex(OSError, "main에 없는 커밋"):
                self.b.tag_commit("v2.0.1")
            with self.assertRaisesRegex(OSError, "git ls-remote|에 없다"):
                self.b.tag_commit("v9.9.9")

    def test_upgrade_problem_accepts_only_the_new_core_line(self):
        before = (self.repo / ".gitattributes").read_bytes() + b"*.png binary\n"
        (self.repo / ".gitattributes").write_bytes(before)
        old = {rel: (self.repo / rel).read_bytes() for rel in (".gitattributes", ".baseline/baseline.json")}
        self.new_gitattributes_head()
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        new = {rel: (self.repo / rel).read_bytes() for rel in (".gitattributes", ".baseline/baseline.json",
                                                              ".baseline/baseline.py")}
        from unittest import mock

        def problem(head):
            with mock.patch.object(self.b.subprocess, "run", self.gh.run):
                return self.b.upgrade_problem(set(new), old.get, head.get)
        self.assertIsNone(problem(new))
        edited = dict(new, **{".gitattributes": new[".gitattributes"] + b"*.py -diff\n"})
        self.assertIn(".gitattributes", problem(edited))
        stale = dict(new, **{".gitattributes": before})
        self.assertIn(".gitattributes", problem(stale))

    OPS_OLD, OPS_NEW = "- 감시 대상 변경은 소유자가 한다.", "- 감시 대상을 바꾸는 일은 소유자가 한다."
    # Cloudflare and PostHog left out, written by hand so a wrong ops_text fails these tests.
    OPS_CUT = ("- 제품 분석은 PostHog다.\n",
               "- 도메인은 Cloudflare에 소유자가 연결한다. DNS와 Cloudflare 설정 변경도 소유자가 한다.\n",
               "- PostHog 환경 변수 이름은 `POSTHOG_KEY`, `POSTHOG_HOST`다. `.env.example`에 빈 칸으로 둔다. 둘 다 비밀값이 아니다.\n")
    OPS_TAIL = "- 뺀 도구: PostHog — 분석하지 않는다\n- 뺀 도구: Cloudflare — 웹 도메인이 없는 데스크톱 게임\n"

    def ops_file(self, new=False):
        """ops/ops.md (with the v2.0.1 line when new) less OPS_CUT plus OPS_TAIL."""
        text = (ROOT / "ops/ops.md").read_text(encoding="utf-8")
        if new:
            text = text.replace(self.OPS_OLD, self.OPS_NEW)
        for line in self.OPS_CUT:
            self.assertEqual(text.count(line), 1, line)
            text = text.replace(line, "")
        return text + self.OPS_TAIL

    def ops_repo(self, text=None, profiles=("ops",)):
        """Turn the ops profile on with ops_file() and make the v2.0.1 tag change one OPS_MD line."""
        b = self.b
        path = self.repo / ".baseline/baseline.json"
        recorded = json.loads(path.read_bytes())
        recorded["profiles"] = list(profiles)
        path.write_bytes(b.dump_json(recorded))
        (self.repo / b.OPS_PATH).write_text(self.ops_file() if text is None else text, encoding="utf-8")
        self.assertEqual(self.after_source.count(self.OPS_OLD.encode()), 1)
        self.after_source = self.after_source.replace(self.OPS_OLD.encode(), self.OPS_NEW.encode())
        self.gh.raw[(b.BASELINE_REPO, "baseline.py", self.sha)] = self.after_source
        return self.ops_file(new=True).encode()

    def test_upgrade_rewrites_ops_md_and_keeps_the_excluded_tools(self):
        want = self.ops_repo()
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertIn(f"upgrade: {self.b.OPS_PATH}", out)
        after = (self.repo / self.b.OPS_PATH).read_bytes()
        self.assertEqual(after, want)
        self.assertIn(self.OPS_NEW.encode(), after)
        self.assertIn("- 뺀 도구: PostHog — 분석하지 않는다".encode(), after)
        self.assertNotIn(b"POSTHOG_KEY", after)

    def test_upgrade_leaves_ops_md_without_the_ops_profile(self):
        self.ops_repo(text="anything\n", profiles=["keep"])
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / self.b.OPS_PATH).read_bytes(), b"anything\n")

    def test_upgrade_stops_before_any_write_over_a_hand_edited_ops_md(self):
        b = self.b
        for text in (self.ops_file() + "- 내 줄\n", b.OPS_MD + "- 뺀 도구: Datadog — 비싸다\n",
                     b.OPS_MD + "- 뺀 도구: Cloudflare\n"):
            with self.subTest(text.splitlines()[-1]):
                self.tearDown()
                self.setUp()
                self.ops_repo(text=text)
                code, out = self.run_upgrade()
                self.assertEqual(code, 2, out)
                self.assertIn(f"upgrade: {b.OPS_PATH}: ", out)
                self.assertEqual((self.repo / b.OPS_PATH).read_text(encoding="utf-8"), text)
                self.assertEqual((self.repo / "AGENTS.md").read_bytes(), self.base["AGENTS.md"])
                self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.0")

    def test_retry_after_a_partial_upgrade_keeps_the_new_ops_md(self):
        want = self.ops_repo()
        (self.repo / self.b.OPS_PATH).write_bytes(want)  # a first run wrote it and stopped before baseline.json
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertNotIn(f"upgrade: {self.b.OPS_PATH}", out)
        self.assertEqual((self.repo / self.b.OPS_PATH).read_bytes(), want)

    def test_a_retry_by_the_tag_copy_accepts_the_ops_md_after_a_failed_write(self):
        """A write that fails after .baseline/baseline.py leaves a tree that the tag's copy upgrades again."""
        from unittest import mock
        b = self.b
        want = self.ops_repo()
        real = Path.write_bytes

        def write_bytes(path, data):
            if path == self.repo / "AGENTS.md":
                raise PermissionError("막힘")
            return real(path, data)
        with mock.patch.object(Path, "write_bytes", write_bytes):
            code, out = self.run_upgrade()
        self.assertEqual(code, 2, out)
        tag_copy = (b.OPS_MD.replace(self.OPS_OLD, self.OPS_NEW), b.OPS_TOOLS, b.OPS_NAMES)
        with mock.patch.object(b.ops_text, "__defaults__", tag_copy):  # the retry runs the tag's .baseline/baseline.py
            code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / b.OPS_PATH).read_bytes(), want)

    def test_upgrade_problem_accepts_only_the_rewritten_ops_md(self):
        b = self.b
        self.ops_repo()
        rels = (b.OPS_PATH, ".baseline/baseline.json", ".baseline/baseline.py")
        old = {rel: (self.repo / rel).read_bytes() for rel in rels}
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        new = {rel: (self.repo / rel).read_bytes() for rel in rels}
        from unittest import mock

        def problem(head, base=old):
            with mock.patch.object(b.subprocess, "run", self.gh.run):
                return b.upgrade_problem(set(new), base.get, head.get)
        self.assertIsNone(problem(new))
        self.assertEqual(problem(dict(new, **{b.OPS_PATH: new[b.OPS_PATH] + "- 내 줄\n".encode()})),
                         f"{b.OPS_PATH}: 태그 v2.0.1의 기록과 다르다")
        # In a real PR an unchanged path is not in paths and CI's check with the new copy stops it; fed by hand here.
        self.assertIn(b.OPS_PATH, problem(dict(new, **{b.OPS_PATH: old[b.OPS_PATH]})))
        self.assertIn(b.OPS_PATH, problem(new, dict(old, **{b.OPS_PATH: old[b.OPS_PATH] + "- 내 줄\n".encode()})))
        reason = new[b.OPS_PATH].replace("분석하지 않는다".encode(), "바꾼 이유".encode())
        self.assertIn(b.OPS_PATH, problem(dict(new, **{b.OPS_PATH: reason})))
        def no_ops(tree):  # the ops file is the repo's own without the profile
            recorded = json.loads(tree[".baseline/baseline.json"])
            return dict(tree, **{".baseline/baseline.json": b.dump_json(dict(recorded, profiles=["keep"]))})
        self.assertIn(b.OPS_PATH, problem(no_ops(new), no_ops(old)))

    def test_leaves_seed_files_and_replaces_only_the_gitattributes_head(self):
        seed = self.repo / "docs/agents/domain.md"
        seed.write_bytes("# 우리 도메인\n".encode())
        (self.repo / ".gitattributes").write_bytes(CORE_GA + b"*.png binary\n")
        self.new_gitattributes_head()  # the new tag also changes the seed file
        b, new_head = self.b, self.NEW_HEAD
        self.gh.raw[(b.BASELINE_REPO, "core/docs/agents/domain.md", self.sha)] = b"# changed core seed\n"
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual(seed.read_bytes(), "# 우리 도메인\n".encode())
        self.assertNotIn("upgrade: docs/agents/domain.md", out)
        self.assertEqual((self.repo / ".gitattributes").read_bytes(), new_head + b"*.png binary\n")

    def test_stops_when_the_gitattributes_head_is_gone(self):
        path = self.repo / ".gitattributes"
        path.write_bytes(b"*.png binary\n")
        code, out = self.run_upgrade()
        self.assertEqual(code, 2, out)
        self.assertIn(".gitattributes: 맨 앞 줄이", out)
        self.assertEqual(path.read_bytes(), b"*.png binary\n")
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.0")

    def test_stops_when_a_managed_block_was_edited(self):
        path = self.repo / "AGENTS.md"
        edited = path.read_bytes().replace("고치지 않는다".encode(), "고치지 않는다!".encode())
        path.write_bytes(edited)
        code, out = self.run_upgrade()
        self.assertEqual(code, 1, out)
        self.assertIn("관리 블록이 고쳐져 있다", out)
        self.assertIn("--- a/AGENTS.md", out)
        self.assertEqual(path.read_bytes(), edited)
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.0")

    def test_read_failure_on_existing_block_file_does_not_replace_it(self):
        path = self.repo / "REVIEW.md"
        before = path.read_bytes()
        from unittest import mock
        real = self.b.read_file
        seen = {"n": 0}

        def boom(root, rel):
            if rel == "REVIEW.md":
                seen["n"] += 1
                if seen["n"] > 1:  # stop-check already read once; fail on the write pass
                    raise OSError(f"{self.b.MAX_READ}바이트를 넘는다")
            return real(root, rel)

        with mock.patch.object(self.b, "read_file", boom):
            code, out = self.run_upgrade()
        self.assertEqual(code, 2, out)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.0")

    def test_upgrade_result_is_easy_for_review_preflight(self):
        extra = self.repo / ".claude/skills/code-review/local.md"
        extra.parent.mkdir(parents=True, exist_ok=True)
        extra.write_bytes(b"local\n")
        settings = (b'{"args": ["${CLAUDE_PROJECT_DIR}/.claude/hooks/allow_enqueue.py", "--sha256", "' + (b"0" * 64) + b'"], "permissions": {"ask": ["Bash(gh api *=@*)", '
                    b'"Bash(gh api */variables*)", "Bash(npm publish *)"], "deny": ["Bash(git push)"]}}\n')  # v1 leftovers and a project rule
        (self.repo / ".claude/settings.json").write_bytes(settings)
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        rules = json.loads((self.repo / ".claude/settings.json").read_bytes())["permissions"]
        self.assertEqual((rules["ask"], rules["deny"]),
                         (["Bash(npm publish *)"], ["Bash(git push)"] + list(self.b.CORE_DENY)))
        agents = (self.repo / "AGENTS.md").read_bytes()
        self.assertIn("# 내 앱".encode(), agents)
        self.assertEqual(self.b.digest(agents, "block_sha256"), self.after_managed["AGENTS.md"]["block_sha256"])
        self.assertEqual((self.repo / ".baseline/baseline.py").read_bytes(), self.after_source)
        self.assertFalse(extra.exists())
        pin = self.b.sha256(self.after_source).encode()
        hook = json.loads((self.repo / ".claude/settings.json").read_bytes())["args"]
        self.assertEqual(hook[-4:], ["--sha256", pin.decode(), "--repo", "o/r"])  # origin, as the hook compares it
        recorded = json.loads((self.repo / ".baseline/baseline.json").read_bytes())
        self.assertEqual((recorded["version"], recorded["profiles"], recorded["managed"]),
                         ("2.0.1", ["keep"], self.after_managed))
        base = dict(self.base)
        base[".claude/skills/code-review/local.md"] = b"local\n"
        base[".claude/settings.json"] = settings
        head = dict(base)
        for rel in list(self.after_managed) + [".baseline/baseline.py", ".baseline/baseline.json",
                                               ".claude/settings.json"]:
            head[rel] = (self.repo / rel).read_bytes()
        del head[".claude/skills/code-review/local.md"]
        gh = FakeGitHub(base, head)
        gh.raw[(self.b.BASELINE_REPO, "baseline.py", self.sha)] = self.after_source
        gh.extra[f"repos/{self.b.BASELINE_REPO}/git/ref/tags/v2.0.1"] = {
            "object": {"type": "commit", "sha": self.sha}}
        gh.extra[f"repos/{self.b.BASELINE_REPO}/compare/{self.sha}...main"] = {"status": "ahead"}
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        stdout, stderr = StringIO(), StringIO()
        with mock.patch.object(self.b.subprocess, "run", gh.run), redirect_stdout(stdout), redirect_stderr(stderr):
            preflight = self.b.main(["review-preflight", PR_URL, "--json"])
        self.assertEqual(preflight, 0, stderr.getvalue())
        self.assertEqual(json.loads(stdout.getvalue())["grade"], "쉬움")

    def test_a_new_block_file_matches_the_tag_and_other_bytes_stay_hard(self):
        notes = "제목\n<!-- baseline:start -->\n본문\n<!-- baseline:end -->\n꼬리\n".encode()
        digest = self.b.digest(notes, "block_sha256")
        source = self.after_source.replace(
            b"MANAGED = {\n",
            b'MANAGED = {\n    "NOTES.md": {"block_sha256": "%s"},\n' % digest.encode(),
            1)
        self.gh.raw[(self.b.BASELINE_REPO, "baseline.py", self.sha)] = source
        self.gh.raw[(self.b.BASELINE_REPO, "core/NOTES.md", self.sha)] = notes
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / "NOTES.md").read_bytes(), notes)
        base = dict(self.base)
        head = dict(base)
        for rel in list(self.b.embedded_managed(source)) + [".baseline/baseline.py", ".baseline/baseline.json"]:
            head[rel] = (self.repo / rel).read_bytes()

        def grade(tree):
            gh = FakeGitHub(base, tree)
            gh.raw[(self.b.BASELINE_REPO, "baseline.py", self.sha)] = source
            gh.raw[(self.b.BASELINE_REPO, "core/NOTES.md", self.sha)] = notes
            gh.extra[f"repos/{self.b.BASELINE_REPO}/git/ref/tags/v2.0.1"] = {
                "object": {"type": "commit", "sha": self.sha}}
            gh.extra[f"repos/{self.b.BASELINE_REPO}/compare/{self.sha}...main"] = {"status": "ahead"}
            from contextlib import redirect_stderr, redirect_stdout
            from io import StringIO
            from unittest import mock
            stdout, stderr = StringIO(), StringIO()
            with mock.patch.object(self.b.subprocess, "run", gh.run), \
                    redirect_stdout(stdout), redirect_stderr(stderr):
                preflight = self.b.main(["review-preflight", PR_URL, "--json"])
            self.assertEqual(preflight, 0, stderr.getvalue())
            return json.loads(stdout.getvalue())["grade"]

        self.assertEqual(grade(head), "쉬움")
        changed = dict(head)
        changed["NOTES.md"] = "다른 바깥\n<!-- baseline:start -->\n본문\n<!-- baseline:end -->\n꼬리\n".encode()
        self.assertEqual(self.b.digest(changed["NOTES.md"], "block_sha256"), digest)
        self.assertEqual(grade(changed), "어려움")

    def test_an_edited_block_on_a_dev_version_stops_without_a_tree(self):
        recorded = json.loads((self.repo / ".baseline/baseline.json").read_bytes())
        recorded["version"] = "2.0.0-dev"
        (self.repo / ".baseline/baseline.json").write_bytes(self.b.dump_json(recorded))
        path = self.repo / "AGENTS.md"
        edited = path.read_bytes().replace("고치지 않는다".encode(), "고치지 않는다!".encode())
        path.write_bytes(edited)
        from unittest import mock
        with mock.patch.object(self.b, "source_root", lambda: None):
            code, out = self.run_upgrade()
        self.assertEqual(code, 1, out)
        self.assertIn("관리 블록이 고쳐져 있다", out)
        self.assertEqual(path.read_bytes(), edited)
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.0-dev")

    def test_missing_markers_do_not_skip_edit_check_when_tag_switches_to_sha256(self):
        """None == None must not skip the stop; a finished sha256 write may resume."""
        path = self.repo / "AGENTS.md"
        stripped = b"project only, no managed markers\n"
        path.write_bytes(stripped)
        whole = b"tag whole file\n"
        after_managed = {rel: ( {"sha256": self.b.sha256(whole)} if rel == "AGENTS.md" else spec)
                         for rel, spec in self.after_managed.items()}
        source = self.after_source.decode()
        # Replace MANAGED via the live module helper used by skills-bump-style rewrites is heavy;
        # build a tiny baseline.py the way other upgrade tests embed MANAGED.
        source = (f'VERSION = "2.0.1"\nMANAGED = {after_managed!r}\n').encode()
        self.gh.raw[(self.b.BASELINE_REPO, "baseline.py", self.sha)] = source
        self.gh.raw[(self.b.BASELINE_REPO, "core/AGENTS.md", self.sha)] = whole
        for rel, data in self.after_remote.items():
            if rel not in ("baseline.py", "core/AGENTS.md"):
                self.gh.raw[(self.b.BASELINE_REPO, rel, self.sha)] = data
        code, out = self.run_upgrade()
        self.assertEqual(code, 1, out)
        self.assertIn("관리 블록이 고쳐져 있다", out)
        self.assertEqual(path.read_bytes(), stripped)
        path.write_bytes(whole)
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual(path.read_bytes(), whole)
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.1")

    def test_a_cleanup_failure_does_not_record_the_version_and_retry_finishes(self):
        extra = self.repo / ".claude/skills/code-review/local.md"
        extra.parent.mkdir(parents=True, exist_ok=True)
        extra.write_bytes(b"local\n")
        real = Path.unlink

        def boom(self, *args, **kwargs):
            if self.name == "local.md":
                raise OSError("cleanup")
            return real(self, *args, **kwargs)

        from unittest import mock
        with mock.patch.object(Path, "unlink", boom):
            code, out = self.run_upgrade()
        self.assertEqual(code, 2, out)
        self.assertTrue(extra.exists())
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.0")
        code, out = self.run_upgrade()
        self.assertEqual(code, 0, out)
        self.assertFalse(extra.exists())
        self.assertEqual(json.loads((self.repo / ".baseline/baseline.json").read_bytes())["version"], "2.0.1")


REPORT = ("## Summary\n완료 기준: x\n\n## Evidence\n실행 확인: 없음: 시험\n\n## Review\n리뷰어(구현과 다른 컨텍스트): 하위 에이전트\n리뷰한 head: {head}\n"
          "등급: {grade}\n고친 것: 없음\n남은 지적: {left}\n외부 리뷰 판정: 없음\n\n## Summary by CodeRabbit\n등급: 문서\n")
DOC_BODY = "## Summary\n완료 기준: x\n\n## Evidence\n실행 확인: 없음: 시험\n"
REPORTED = "2026-01-01T00:10:00Z"


class EnqueueGitHub(FakeGitHub):
    """FakeGitHub plus what enqueue reads: required CI, permissions, review activity and the GraphQL PR."""

    def __init__(self, base, head, body="", **kwargs):
        super().__init__(base, head, **kwargs)
        self.body, self.mutations, self.commit_author = body, [], {"login": self.author}
        self.commit_email = "someone@example.com"
        self.edits = [(REPORTED, "User", "owner")]
        self.threads, self.writes, self.failing = [], [], set()
        self.comment_id, self.workflow, self.resolve_ignored = 100, None, False
        self.checks = [{"id": 1, "name": "ci", "status": "completed", "conclusion": "success", "app": {"id": 15368}}]
        self.permission = {"owner": "admin", "helper": "write", "reader": "read"}
        self.extra.update({
            "repos/o/r/branches/main": {"protection": {"required_status_checks": {
                "checks": [{"context": "ci", "app_id": 15368}], "contexts": ["ci"]}}},
            "repos/o/r/rules/branches/main": [],
            f"repos/o/r/commits/{HEAD}/status": {"statuses": []},
            "repos/o/r/pulls/7/reviews": [], "repos/o/r/pulls/7/comments": [], "repos/o/r/issues/7/comments": []})

    def run(self, argv, **kwargs):
        if argv[:3] == ["gh", "api", "--method"]:
            self.calls.append(list(argv))
            if argv[4] in self.failing:
                raise subprocess.CalledProcessError(1, argv)
            self.writes.append((argv[3], argv[4], json.loads(kwargs["input"]) if kwargs.get("input") is not None else None))
            resolve = re.fullmatch(r"repos/o/r/pulls/7/ccr/comments/(\d+)/resolve", argv[4])
            if argv[3] == "POST" and resolve and not self.resolve_ignored:  # the proxy's route: resolves the thread
                for t in self.threads:
                    if int(resolve[1]) in [c["databaseId"] for c in t["comments"]["nodes"]]:
                        t["isResolved"] = True
            if argv[3] == "PATCH":
                self.body = self.writes[-1][2]["body"]
            if (argv[3], argv[4]) == ("POST", "repos/o/r/issues/7/comments"):
                body, bot = self.writes[-1][2]["body"], self.writes[-1][2]["body"].startswith("<!-- baseline-enqueue:")
                self.comment_id += 1
                comment = {"id": self.comment_id, "body": body, "created_at": "2026-01-01T01:00:00Z",
                           "user": {"login": "github-actions[bot]" if bot else "owner"}}
                self.extra["repos/o/r/issues/7/comments"] = self.extra["repos/o/r/issues/7/comments"] + [comment]
                if not bot and self.workflow:  # the enqueue workflow answering a request
                    self.workflow(comment)
                return subprocess.CompletedProcess(argv, 0, json.dumps(comment), "")
            return subprocess.CompletedProcess(argv, 0, "", "")
        return super().run(argv, **kwargs)

    def answer(self, path):
        route = path.split("?")[0]
        if route == "repos/o/r/pulls/7" and "page=" not in path:
            return dict(super().answer(path), body=self.body)
        if route == "repos/o/r/pulls/7/ccr/review_threads":
            return [{"resolved": t["isResolved"], "comment_ids": [c["databaseId"] for c in t["comments"]["nodes"]]}
                    for t in self.threads]
        if route == f"repos/o/r/commits/{HEAD}/check-runs":
            return {"check_runs": self.checks}
        if route.startswith("repos/o/r/collaborators/"):
            return {"permission": self.permission.get(route.split("/")[4], "none")}
        return super().answer(path)

    def pr_commits(self):
        return [{"sha": sha, "author": self.commit_author, "commit": {"author": {"email": self.commit_email}}}
                for sha in self.commits]

    def graphql(self, argv):
        fields = dict(argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a in ("-f", "-F"))
        if "enqueuePullRequest" in fields["query"]:
            self.mutations.append(fields)
            self.queue_tokens = getattr(self, "queue_tokens", []) + [(getattr(self, "graphql_env", None) or {}).get("GH_TOKEN")]
            data = {"enqueuePullRequest": {"mergeQueueEntry": {"position": 1}}}
        elif "resolveReviewThread" in fields["query"]:
            self.writes.append(("RESOLVE", fields["id"], None))
            data = {"resolveReviewThread": {"thread": {"isResolved": True}}}
        else:
            edits = [{"editedAt": t, "editor": {"__typename": kind, "login": login}} for t, kind, login in self.edits]
            data = {"repository": {"pullRequest": {"id": "PR_7", "body": self.body, "createdAt": "2026-01-01T00:00:00Z",
                                                   "userContentEdits": {"totalCount": len(edits), "nodes": edits},
                                                   "reviewThreads": {"totalCount": getattr(self, "thread_total", len(self.threads)),
                                                                     "nodes": self.threads}}}}
        return subprocess.CompletedProcess(argv, 0, json.dumps({"data": data}).encode(), b"")


class EnqueueTests(unittest.TestCase):
    def gh(self, changes=None, grade="쉬움", left="없음", reviewed=HEAD, **kwargs):
        tree = core_tree()
        head = dict(tree, **(changes or {"assets/app.png.import": b"x\n"}))
        body = REPORT.format(head=reviewed, grade=grade, left=left) if grade else DOC_BODY
        return EnqueueGitHub(tree, head, body=body, **kwargs)

    def enqueue(self, gh, sha=HEAD, remote="false"):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        out = StringIO()
        with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": remote}), \
                redirect_stdout(out), redirect_stderr(out):
            code = b.main(["enqueue", PR_URL, sha])
        return code, out.getvalue()

    def assertQueued(self, gh):
        code, out = self.enqueue(gh)
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.mutations, [{"query": gh.mutations[0]["query"], "id": "PR_7", "sha": HEAD}])
        self.assertIn("expectedHeadOid", gh.mutations[0]["query"])

    def assertRefused(self, gh, reason, sha=HEAD):
        code, out = self.enqueue(gh, sha)
        self.assertEqual(code, 1, out)
        self.assertIn(reason, out)
        self.assertEqual(gh.mutations, [])

    def test_easy_pr_with_a_clean_report_is_queued_at_that_head(self):
        self.assertQueued(self.gh())

    def test_docs_pr_needs_ci_and_no_report(self):
        self.assertQueued(self.gh({"docs/a.md": b"a\n"}, grade=None))
        gh = self.gh({"docs/a.md": b"a\n"}, grade=None)
        gh.checks[0]["conclusion"] = "failure"
        self.assertRefused(gh, "ci")

    def test_docs_pr_with_the_unfilled_template_is_refused_for_the_empty_body_fields(self):
        template = (ROOT / "core/.github/pull_request_template.md").read_text(encoding="utf-8")
        gh = self.gh({"docs/a.md": b"a\n"}, grade=None)
        gh.body = template
        self.assertRefused(gh, "Summary의 「완료 기준:」 칸이 비어 있다")
        code, out = self.enqueue(gh)
        self.assertIn("Evidence의 「실행 확인:」 칸이 비어 있다", out)
        gh.body = template.replace("완료 기준:", "완료 기준: x", 1).replace("실행 확인:", "실행 확인: 없음: 문서뿐", 1)
        self.assertQueued(gh)
        gh = self.gh(grade=None)  # an easy PR still needs every field filled
        gh.body = template
        self.assertRefused(gh, "「등급」이 없다")

    def test_a_missing_body_field_is_refused_and_an_upgrade_or_dependabot_pr_is_not(self):
        gh = self.gh()
        gh.body = gh.body.replace("완료 기준: x", "완료 기준:")
        self.assertRefused(gh, "「완료 기준:」")
        gh.body = REPORT.format(head=HEAD, grade="쉬움", left="없음").replace("실행 확인: 없음: 시험", "")
        self.assertRefused(gh, "「실행 확인:」")
        gh = self.gh()
        gh.body = gh.body.replace("완료 기준: x", "").replace("실행 확인: 없음: 시험", "")
        import baseline as b
        for name in ("upgrade", "Dependabot"):
            self.assertEqual(b.body_problems(gh.body, {"reasons": [f"{name} 예외"]}), [])
        self.assertEqual(len(b.body_problems(gh.body, {"reasons": ["민감한 경로"]})), 2)

    def test_two_grade_lines_are_refused_not_read_as_blank(self):
        gh = self.gh({"docs/a.md": b"a\n"})
        gh.body = gh.body.replace("등급: 쉬움\n", "등급: 쉬움\n등급: 어려움\n")
        self.assertRefused(gh, "「등급」이")

    def test_docs_pr_ignores_bot_comments_nobody_judges(self):
        gh = self.gh({"docs/a.md": b"a\n"}, grade=None)
        gh.edits = []
        gh.extra["repos/o/r/issues/7/comments"] = [{"user": {"login": "coderabbitai[bot]"},
                                                    "created_at": "2026-01-01T00:20:00Z"}]
        self.assertQueued(gh)

    def test_easy_pr_needs_the_report(self):
        self.assertRefused(self.gh(grade=None), "리뷰한 head")
        gh = self.gh()
        gh.body = gh.body.replace("등급: 쉬움\n", "")
        self.assertRefused(gh, "「등급」이 없다")

    def test_hard_grade_is_always_refused(self):
        self.assertRefused(self.gh({".github/workflows/x.yml": b"on: push\n"}), "어려움")
        self.assertRefused(self.gh({"AGENTS.md": core_tree()["AGENTS.md"].replace(b"POLICY.md]", b"POLICY.mdx]")}), "어려움")

    def test_report_grade_above_the_path_grade_wins(self):
        self.assertRefused(self.gh(grade="어려움"), "어려움")
        docs = {"docs/a.md": b"a\n"}
        self.assertQueued(self.gh(docs, grade="쉬움"))  # raised to easy: the easy report is complete
        self.assertRefused(self.gh(docs, grade="쉬움", reviewed="d" * 40), "리뷰한 head")
        self.assertRefused(self.gh(docs, grade="모름"), "등급")

    def test_head_mismatch_is_refused(self):
        self.assertRefused(self.gh(), "head", sha="d" * 40)
        self.assertRefused(self.gh(reviewed="d" * 40), "리뷰한 head")
        self.assertRefused(self.gh(reviewed="`" + HEAD + "`" + "x"), "리뷰한 head")

    def after_review(self, *files, status="ahead", total=1):
        """An easy PR reviewed at b*40 whose one later commit (the head) touches files: [(filename, previous_filename)]."""
        reviewed = "b" * 40
        listed = [dict(filename=new, **({"previous_filename": old} if old else {})) for new, old in files]
        gh = self.gh(reviewed=reviewed)
        gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": status, "total_commits": total,
                                                              "commits": [{"sha": HEAD}], "files": list(listed)}
        gh.extra[f"repos/o/r/commits/{HEAD}"] = {"parents": [{"sha": reviewed}], "files": listed}
        gh.raw[("o/r", "REVIEW.md", BASE)] += "\n## 민감한 파일\n\n- `docs/private/**`\n".encode()  # a base path
        return gh

    def test_an_easy_pr_counts_as_reviewed_when_only_docs_changed_after_the_reviewed_head(self):
        gh = self.after_review(("docs/a.md", None), ("README.md", None))
        self.assertQueued(gh)  # POLICY §5: queued at the head
        self.assertEqual(gh.calls_to(f"repos/o/r/commits/{HEAD}"), 1)
        self.assertEqual(gh.calls_to(f"repos/o/r/contents/REVIEW.md"), 1)
        code, out = self.enqueue(self.after_review(("docs/a.md", None)), sha="b" * 40)  # the old reviewed head is not the head
        self.assertEqual(code, 1, out)
        self.assertIn(f"head가 {'b' * 40}가 아니라 {HEAD}다", out)
        self.assertIn(f"지금 head {HEAD}로 다시 부른다", out)

    def test_a_non_docs_change_or_any_doubt_after_the_reviewed_head_needs_a_new_review(self):
        for files, kwargs in (([("assets/app.png.import", None)], {}), ([("AGENTS.md", None)], {}), ([("prompts/x.md", None)], {}),
                              ([("skills/tdd/SKILL.md", None)], {}), ([(".claude/agents/x.md", None)], {}),
                              ([(".github/ISSUE_TEMPLATE/x.md", None)], {}), ([("requirements-dev.txt", None)], {}),
                              ([("docs/private/a.md", None)], {}), ([("docs/x.md", "src/x.py")], {}),
                              ([("docs/a.md", None)], {"status": "diverged"}), ([("docs/a.md", None)], {"total": 251})):
            self.assertRefused(self.after_review(*files, **kwargs), "「리뷰한 head」가")
        compare = f"repos/o/r/compare/{'b' * 40}...{HEAD}"
        gh = self.after_review(("docs/a.md", None))
        gh.extra[f"repos/o/r/commits/{HEAD}"]["parents"].append({"sha": "e" * 40})  # a merge brings in unreviewed work
        self.assertRefused(gh, "merge 커밋")
        gh = self.after_review(("docs/a.md", None))
        gh.extra[compare]["files"].append({"filename": "assets/app.png.import"})  # the net diff has a file no commit list shows
        self.assertRefused(gh, "리뷰한 head 뒤 변경이 문서 아닌 파일을 바꿨다")
        gh = self.after_review(("docs/a.md", None))
        gh.extra[compare]["files"] = [{"filename": f"docs/{i}.md"} for i in range(300)]  # compare cuts the list at 300
        self.assertRefused(gh, "바뀐 파일 목록을 다 읽지 못했다")
        gh = self.after_review(("docs/a.md", None))
        orig = gh.answer

        def answer(path):  # compare fails: refused, not a crash
            if path.split("?")[0] == compare:
                raise KeyError(path)
            return orig(path)
        gh.answer = answer
        self.assertRefused(gh, "리뷰한 head 뒤 변경을 읽지 못했다")

    def test_ci_not_passed_is_refused(self):
        for run in ({"status": "in_progress", "conclusion": None}, {"conclusion": "failure"},
                    {"app": {"id": 1}}, {"name": "other"}):
            gh = self.gh()
            gh.checks[0].update(run)
            self.assertRefused(gh, "ci")
        gh = self.gh()
        gh.checks.append(dict(gh.checks[0], id=2, conclusion="failure"))  # the latest run counts
        self.assertRefused(gh, "ci")
        gh = self.gh()
        gh.extra["repos/o/r/branches/main"] = {"protection": {"enabled": False}}
        self.assertRefused(gh, "필수 CI")

    def test_required_checks_from_rulesets_and_statuses_count(self):
        gh = self.gh()
        gh.extra["repos/o/r/rules/branches/main"] = [{"type": "required_status_checks", "parameters": {
            "required_status_checks": [{"context": "lint"}]}}]
        self.assertRefused(gh, "lint")
        gh.extra[f"repos/o/r/commits/{HEAD}/status"] = {"statuses": [{"context": "lint", "state": "success"}]}
        self.assertQueued(gh)

    def test_a_failing_status_with_the_check_name_counts(self):
        gh = self.gh()
        gh.extra["repos/o/r/branches/main"] = {"protection": {"required_status_checks": {"contexts": ["ci"]}}}
        gh.extra[f"repos/o/r/commits/{HEAD}/status"] = {"statuses": [{"context": "ci", "state": "failure"}]}
        self.assertRefused(gh, "ci")

    def test_changes_requested_blocks_even_a_docs_pr(self):
        gh = self.gh({"docs/a.md": b"a\n"}, grade=None)
        gh.extra["repos/o/r/pulls/7/reviews"] = [
            {"user": {"login": "helper", "type": "User"}, "state": "CHANGES_REQUESTED", "submitted_at": "2026-01-01T00:01:00Z"},
            {"user": {"login": "coderabbitai[bot]", "type": "Bot"}, "state": "CHANGES_REQUESTED",
             "submitted_at": "2026-01-01T00:02:00Z"}]
        self.assertRefused(gh, "변경 요청: helper")
        gh = self.gh({"docs/a.md": b"a\n"}, grade=None)
        gh.extra["repos/o/r/pulls/7/reviews"] = [
            {"user": {"login": "helper", "type": "User"}, "state": "CHANGES_REQUESTED", "submitted_at": "2026-01-01T00:01:00Z"},
            {"user": {"login": "helper", "type": "User"}, "state": "APPROVED", "submitted_at": "2026-01-01T00:02:00Z"},
            {"user": {"login": "helper", "type": "User"}, "state": "COMMENTED", "submitted_at": "2026-01-01T00:03:00Z"}]
        self.assertQueued(gh)

    def test_remaining_findings_are_refused(self):
        self.assertRefused(self.gh(left="[Spec] P1 assets/app.png.import:1 틀렸다"), "남은 지적")
        self.assertRefused(self.gh(left="없음\n- [Spec] P1 assets/app.png.import:1 틀렸다"), "남은 지적")
        gh = self.gh()
        gh.body = gh.body.replace("남은 지적: 없음\n", "")
        self.assertRefused(gh, "남은 지적")
        gh = self.gh()
        gh.body += "\n## Review\n남은 지적: 없음\n"
        self.assertRefused(gh, "남은 지적")

    def test_p2_only_findings_do_not_block_but_others_do(self):
        self.assertQueued(self.gh(left="\n- [Spec] P2: 이름이 낫다\n- [Standards] P2: 줄이 길다"))
        for left in ("\n- [Spec] P2: 낫다\n- [Spec] P1: 틀렸다", "\n- [Spec] P0: 깨진다", "\n- 보안 지적(비공개 전달)",
                     "\n- 외부 리뷰 미판정 댓글 5", "\n- [Spec] 심각도 없음", "\n- [Spec] P2 assets/app.png.import:1 콜론 없음",
                     "\n- [Spec] P2: 낫다\n보안 지적(비공개 전달)", "\n- [Spec] P2: 낫다\n  외부 리뷰 미판정 댓글 5",
                     "\n- [Spec] P2: 낫다\n  설명\n- [Spec] P1: 틀렸다", "\n- [Spec] P2: 보안 지적(비공개 전달)"):
            self.assertRefused(self.gh(left=left), "남은 지적")

    def test_unjudged_external_reviews_are_refused(self):
        late = "2026-01-01T00:20:00Z"
        for route, item in (("pulls/7/reviews", {"user": {"login": "coderabbitai[bot]"}, "state": "COMMENTED", "submitted_at": late}),
                            ("pulls/7/comments", {"user": {"login": "helper"}, "created_at": REPORTED,
                                                  "updated_at": late}),
                            ("issues/7/comments", {"user": {"login": "owner"}, "created_at": late})):
            gh = self.gh()
            gh.extra[f"repos/o/r/{route}"] = [item]
            self.assertRefused(gh, "판정하지 않은 외부 리뷰")
        gh = self.gh()
        gh.extra["repos/o/r/issues/7/comments"] = [{"user": {"login": "x[bot]"}, "created_at": "2026-01-01T00:05:00Z"}]
        gh.extra["repos/o/r/pulls/7/reviews"] = [{"user": {"login": "owner"}, "state": "PENDING", "submitted_at": None}]  # pending
        self.assertQueued(gh)

    def test_a_bot_rewriting_its_own_comment_after_the_report_is_not_a_new_review(self):
        late = "2026-01-01T00:20:00Z"
        for user in ({"login": "coderabbitai[bot]", "type": "Bot"}, {"login": "coderabbitai[bot]"}):
            for route in ("issues/7/comments", "pulls/7/comments"):
                gh = self.gh()
                gh.extra[f"repos/o/r/{route}"] = [{"user": user, "created_at": "2026-01-01T00:05:00Z", "updated_at": late}]
                self.assertQueued(gh)
        for route in ("issues/7/comments", "pulls/7/comments"):
            gh = self.gh()  # a new bot comment after the report still counts
            gh.extra[f"repos/o/r/{route}"] = [{"user": {"login": "coderabbitai[bot]", "type": "Bot"},
                                               "created_at": late, "updated_at": late}]
            self.assertRefused(gh, "판정하지 않은 외부 리뷰")
            gh = self.gh()  # a person's edit after the report still counts
            gh.extra[f"repos/o/r/{route}"] = [{"user": {"login": "helper", "type": "User"},
                                               "created_at": "2026-01-01T00:05:00Z", "updated_at": late}]
            self.assertRefused(gh, "판정하지 않은 외부 리뷰")

    def test_a_bot_editing_the_body_does_not_move_the_report_time(self):
        gh = self.gh()
        gh.edits.append(("2026-01-01T00:30:00Z", "Bot", "coderabbitai"))
        gh.extra["repos/o/r/issues/7/comments"] = [{"user": {"login": "coderabbitai[bot]"},
                                                    "created_at": "2026-01-01T00:20:00Z"}]
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")

    def test_unresolved_review_threads_are_named(self):
        gh = self.gh()
        gh.threads = [{"id": "T1", "isResolved": False, "comments": {"nodes": [{"databaseId": 5}]}},
                      {"id": "T2", "isResolved": True, "comments": {"nodes": [{"databaseId": 6}]}}]
        self.assertRefused(gh, "해결하지 않은 리뷰 스레드 1개")

    def test_a_bot_reply_in_a_resolved_thread_after_the_report_is_not_a_new_review(self):
        bot = {"login": "coderabbitai[bot]", "type": "Bot"}
        late = {"user": bot, "id": 9, "in_reply_to_id": 5, "pull_request_review_id": 70,
                "created_at": "2026-01-01T00:20:00Z", "updated_at": "2026-01-01T00:20:00Z"}
        review = {"user": bot, "id": 70, "state": "COMMENTED", "submitted_at": "2026-01-01T00:20:00Z"}
        gh = self.gh()
        gh.threads = [{"id": "T1", "isResolved": True, "comments": {"nodes": [{"databaseId": 5}, {"databaseId": 9}]}}]
        gh.extra["repos/o/r/pulls/7/comments"] = [late]
        gh.extra["repos/o/r/pulls/7/reviews"] = [review]  # each CodeRabbit answer is its own review (#216)
        self.assertQueued(gh)
        gh.extra["repos/o/r/pulls/7/reviews"] = [dict(review, body="새 지적")]  # a review body still counts
        gh.mutations = []
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")
        gh = self.gh()  # a new bot thread after the report still counts once someone resolves it
        gh.threads = [{"id": "T1", "isResolved": True, "comments": {"nodes": [{"databaseId": 9}]}}]
        gh.extra["repos/o/r/pulls/7/comments"] = [dict(late, in_reply_to_id=None)]
        gh.extra["repos/o/r/pulls/7/reviews"] = [review]
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")
        gh = self.gh()  # the same reply from a person still counts
        gh.threads = [{"id": "T1", "isResolved": True, "comments": {"nodes": [{"databaseId": 5}, {"databaseId": 9}]}}]
        gh.extra["repos/o/r/pulls/7/comments"] = [dict(late, user={"login": "helper", "type": "User"})]
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")

    def test_base_must_hold_the_standing_instruction(self):
        tree = core_tree()
        tree["AGENTS.md"] = b"".join(l for l in tree["AGENTS.md"].splitlines(True) if "상시 지시" not in l.decode())
        gh = EnqueueGitHub(tree, dict(tree, **{"assets/app.png.import": b"x\n"}), body=REPORT.format(head=HEAD, grade="쉬움",
                                                                                          left="없음"))
        self.assertRefused(gh, "상시 지시")

    def test_fork_and_accounts_without_write_are_refused(self):
        self.assertRefused(self.gh(fork=True), "fork")
        self.assertRefused(self.gh(author="reader"), "reader")
        gh = self.gh()
        gh.commit_author = None
        self.assertRefused(gh, "커밋")
        gh = self.gh()
        gh.commit_author = {"login": "stranger"}
        self.assertRefused(gh, "stranger")

    def test_a_cloud_session_commit_is_not_held_to_the_commit_account(self):
        for login, email in (({"login": "stranger"}, "noreply@anthropic.com"), (None, "NoReply@Anthropic.com")):
            gh = self.gh()
            gh.commit_author, gh.commit_email = login, email
            self.assertQueued(gh)
        self.assertRefused(self.gh(author="reader"), "reader")  # the PR author still has to be able to push

    def test_a_cloud_session_commit_is_not_skipped_on_a_dependabot_pr(self):
        gh = self.gh(author="dependabot[bot]")
        gh.commit_author, gh.commit_email = {"login": "helper"}, "noreply@anthropic.com"
        self.assertRefused(gh, "helper")

    def test_secret_names_stop_it(self):
        gh = self.gh()
        gh.commits["e" * 40] = ["app/.env"]
        self.assertRefused(gh, ".env")

    def test_a_bad_sha_stops_before_any_call(self):
        for remote in ("false", "true"):
            gh = self.gh()
            code, out = self.enqueue(gh, sha="c" * 39, remote=remote)
            self.assertEqual(code, 2)
            self.assertEqual(gh.calls, [])

    WORKFLOW_FILE = b"name: enqueue\n"

    def cloud(self, gh, sha=HEAD, workflow=True, answer=True):
        """Run `enqueue` as a cloud session does. answer: the workflow runs enqueue-comment on the request."""
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        import tempfile
        if workflow:
            gh.raw[("o/r", ".github/workflows/enqueue.yml", "main")] = self.WORKFLOW_FILE
        out = StringIO()

        def run_workflow(comment):
            event = {"comment": dict(comment, user={"login": "owner"}), "issue": {"number": 7, "pull_request": {}},
                     "repository": {"full_name": "o/r"}}
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder, "event.json")
                path.write_text(json.dumps(event), encoding="utf-8")
                with mock.patch.dict(b.os.environ, {"GITHUB_EVENT_PATH": str(path), "BASELINE_QUEUE_TOKEN": "app-token"}, clear=False), \
                        mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": "false"}):
                    code = b.main(["enqueue-comment"])
            gh.workflow_code = code
        gh.workflow = run_workflow if answer else None
        with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": "true"}), \
                mock.patch.object(b, "CLOUD_WAIT", 0), mock.patch.object(b.time, "sleep", lambda s: None), \
                redirect_stdout(out), redirect_stderr(out):
            code = b.main(["enqueue", PR_URL, sha])
        return code, out.getvalue()

    def test_cloud_asks_the_workflow_and_reports_its_answer(self):
        gh = self.gh()
        code, out = self.cloud(gh)
        self.assertEqual(code, 0, out)
        self.assertIn("머지 큐에 넣었다", out)
        self.assertEqual(gh.mutations[0]["sha"], HEAD)  # the workflow's GraphQL call, with expectedHeadOid
        self.assertEqual(gh.writes[0][2], {"body": f"/enqueue {HEAD}"})  # the only thing the cloud session wrote
        self.assertTrue(gh.writes[1][2]["body"].startswith("<!-- baseline-enqueue:101 result=queued -->"))

    def test_cloud_gets_the_workflows_refusal_with_its_reasons(self):
        gh = self.gh({".github/workflows/x.yml": b"on: push\n"})
        code, out = self.cloud(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("어려움", out)
        self.assertEqual(gh.mutations, [])
        gh = self.gh()
        gh.checks[0]["conclusion"] = "failure"
        code, out = self.cloud(gh)
        self.assertEqual((code, gh.mutations), (1, []))
        self.assertIn("ci", out)

    def test_cloud_stops_before_commenting_when_head_moved_or_the_workflow_is_missing(self):
        gh = self.gh()
        code, out = self.cloud(gh, sha="d" * 40)
        self.assertEqual(code, 1, out)
        self.assertEqual(gh.writes, [])
        gh = self.gh()
        code, out = self.cloud(gh, workflow=False)
        self.assertEqual(code, 1, out)
        self.assertIn("enqueue.yml", out)
        self.assertEqual(gh.writes, [])

    def test_the_workflow_only_runs_for_trusted_authors_and_never_shares_a_group_between_comments(self):
        text = (Path(__file__).parent / "github" / "enqueue.yml").read_text()
        gate = re.search(r"^    if: >-\n((?:      .*\n)+)", text, re.M)
        self.assertIsNotNone(gate, "the job's if: must stay a folded block")
        expr = " ".join(gate.group(1).split())
        self.assertTrue(expr.startswith("${{ ") and expr.endswith(" }}"), expr)
        # The job must need all three conditions: a `||`, a `!` or a trailing `|| true` would run it for anyone.
        self.assertNotIn("||", expr)
        self.assertNotIn("!", expr)
        self.assertEqual(expr[4:-3].split(" && "), [
            "github.event.issue.pull_request",
            "startsWith(github.event.comment.body, '/enqueue ')",
            "contains(fromJSON('[\"OWNER\",\"MEMBER\",\"COLLABORATOR\"]'), github.event.comment.author_association)"])
        # A group keeps one waiting job, so a group shared by a PR's comments cancels the waiting request unanswered.
        self.assertIn("group: enqueue-${{ github.event.comment.id }}", text)
        self.assertNotIn("github.event.issue.number }}\n", text.split("concurrency:")[1])

    def test_cloud_times_out_without_an_answer_and_ignores_a_forged_one(self):
        gh = self.gh()
        code, out = self.cloud(gh, answer=False)
        self.assertEqual(code, 2, out)
        self.assertIn("답이 없다", out)
        gh = self.gh()
        forged = {"id": 9, "body": "<!-- baseline-enqueue:101 result=queued -->\nenqueue: 넣었다",
                  "user": {"login": "stranger"}, "created_at": "2026-01-01T01:00:00Z"}
        gh.extra["repos/o/r/issues/7/comments"] = [forged]
        code, out = self.cloud(gh, answer=False)
        self.assertEqual(code, 2, out)
        self.assertNotIn("넣었다", out)

    def event(self, gh, body, login="owner", number=7, pull=True, env=None):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        import tempfile
        event = {"comment": {"id": 55, "body": body, "user": {"login": login}},
                 "issue": {"number": number, **({"pull_request": {}} if pull else {})}, "repository": {"full_name": "o/r"}}
        out = StringIO()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "event.json")
            path.write_text(json.dumps(event), encoding="utf-8")
            environ = {"GITHUB_EVENT_PATH": str(path), "BASELINE_QUEUE_TOKEN": "app-token", "QUEUE_TOKEN_OUTCOME": "success",
                       **(env or {})}
            with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, environ), \
                    redirect_stdout(out), redirect_stderr(out):
                code = b.main(["enqueue-comment"])
        return code, out.getvalue()

    def test_the_workflow_queues_with_the_app_token_and_answers_as_the_actions_bot(self):
        # A GITHUB_TOKEN queue entry starts no merge_group run: only the queue call takes the app token.
        gh = self.gh()
        code, out = self.event(gh, f"/enqueue {HEAD}", env={"BASELINE_QUEUE_TOKEN": "app-token", "QUEUE_TOKEN_OUTCOME": "success"})
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.queue_tokens, ["app-token"])
        self.assertEqual(gh.writes[-1][2]["body"],
                         f"<!-- baseline-enqueue:55 result=queued -->\nenqueue: o/r#7을 {HEAD}로 머지 큐에 넣었다")

    def test_the_workflow_never_queues_without_a_usable_app_token(self):
        # A GITHUB_TOKEN entry starts no merge_group run and drops out at the check timeout, so there is no fallback.
        for token, outcome in (("", "skipped"), ("", "failure"), ("app-token", "failure")):
            gh = self.gh()
            env = {"BASELINE_QUEUE_TOKEN": token, "QUEUE_TOKEN_OUTCOME": outcome}
            code, out = self.event(gh, f"/enqueue {HEAD}", env=env)
            self.assertEqual((code, gh.mutations), (2, []), out)
            answer = gh.writes[-1][2]["body"]
            self.assertTrue(answer.startswith("<!-- baseline-enqueue:55 result=error -->"))
            self.assertIn("ENQUEUE_APP_CLIENT_ID", answer)
            self.assertIn("ENQUEUE_APP_PRIVATE_KEY", answer)

    def test_the_workflow_queues_for_a_writer_and_answers_with_the_marker(self):
        gh = self.gh()
        code, out = self.event(gh, f"/enqueue {HEAD}", env={"BASELINE_QUEUE_TOKEN": "app-token"})
        self.assertEqual(code, 0, out)
        self.assertEqual(len(gh.mutations), 1)
        self.assertEqual(gh.writes[-1][2]["body"],
                         f"<!-- baseline-enqueue:55 result=queued -->\nenqueue: o/r#7을 {HEAD}로 머지 큐에 넣었다")

    def test_the_workflow_refuses_a_reader_and_does_nothing_for_other_comments(self):
        gh = self.gh()
        gh.permission["reader"] = "read"
        code, out = self.event(gh, f"/enqueue {HEAD}", login="reader")
        self.assertEqual((code, gh.mutations), (1, []))
        self.assertIn("쓰기 권한", gh.writes[-1][2]["body"])
        for body, pull in (("hello", True), ("/enqueued", True), (f"/enqueue {HEAD}", False)):  # not a request: no answer
            gh = self.gh()
            code, out = self.event(gh, body, pull=pull)
            self.assertEqual((code, gh.mutations, gh.writes), (0, [], []), body)

    SIGNATURE = "\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_"
    REAL = ("/enqueue 00" + "a" * 38 + "\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_\n")  # a comment as GitHub returns it

    def test_the_workflow_accepts_the_signature_a_cloud_session_appends(self):
        for body in (f"/enqueue {HEAD}{self.SIGNATURE}", f"/enqueue {HEAD}{self.SIGNATURE}".replace("\n", "\r\n"),
                     f"/enqueue {HEAD}{self.SIGNATURE}\n"):  # the real comment ends with a newline
            gh = self.gh()
            code, out = self.event(gh, body)
            self.assertEqual((code, len(gh.mutations)), (0, 1), (body, out))
            self.assertIn("result=queued", gh.writes[-1][2]["body"])

    def test_the_workflow_answers_a_request_it_cannot_read_instead_of_staying_silent(self):
        long_label = "x" * 41
        for body in (f"/enqueue {HEAD} extra", "/enqueue abc", f"/enqueue {HEAD}\n\none more line",
                     f"/enqueue {HEAD}{self.SIGNATURE}\nmore", f"/enqueue {HEAD}\n\n---\n_Other_",
                     f"/enqueue {HEAD}{self.SIGNATURE}{self.SIGNATURE}",  # two signatures
                     f"/enqueue {HEAD}\n\n---\n_Generated by [{long_label}](https://claude.ai/code)_",  # a long label hides text
                     f"/enqueue {HEAD}\n\n---\n_Generated by [x<!-- P0 -->](https://claude.ai/code)_",  # an HTML comment
                     f"/enqueue {HEAD}\n\n---\n_Generated by P0: leak in a.py:1_",  # free text instead of a link
                     f"/enqueue {HEAD}\n\n---\n_Generated by [x\ry](https://a.b/c)_",  # a CR inside the line
                     f"/enqueue {HEAD}\n\n---\n_Generated by [x](https://a.b/<!-- P0 -->)_"):  # an HTML comment in the link
            gh = self.gh()
            code, out = self.event(gh, body)
            self.assertEqual((code, gh.mutations), (1, []), body)
            self.assertEqual(len(gh.writes), 1, body)
            self.assertTrue(gh.writes[0][2]["body"].startswith("<!-- baseline-enqueue:55 result=refused -->"), body)
            self.assertIn("서명", gh.writes[0][2]["body"])

    def test_the_real_comment_shape_is_a_request(self):
        import baseline as b
        self.assertEqual(b.ENQUEUE_COMMENT.fullmatch(self.REAL.strip())[1], "00" + "a" * 38)

    def test_a_request_with_a_signature_is_traffic_but_other_text_after_it_is_a_finding(self):
        late = "2026-01-01T00:20:00Z"
        gh = self.gh()
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 1, "body": f"/enqueue {HEAD}{self.SIGNATURE}", "user": {"login": "owner"}, "created_at": late}]
        self.assertQueued(gh)
        gh = self.gh()
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 1, "body": f"/enqueue {HEAD}{self.SIGNATURE}\n이 줄은 지적이다", "user": {"login": "owner"}, "created_at": late}]
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")

    def test_the_workflow_reports_a_failure_it_could_not_check(self):
        gh = self.gh()
        gh.extra["repos/o/r/pulls/7"] = {"head": {}}  # a broken answer
        code, out = self.event(gh, f"/enqueue {HEAD}")
        self.assertEqual((code, gh.mutations), (2, []))
        self.assertIn("result=error", gh.writes[-1][2]["body"])

    def test_enqueue_requests_and_answers_are_not_unjudged_external_reviews(self):
        gh = self.gh()
        late = "2026-01-01T00:20:00Z"
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 1, "body": f"/enqueue {HEAD}", "user": {"login": "owner"}, "created_at": late},
            {"id": 2, "body": "<!-- baseline-enqueue:1 result=refused -->\nenqueue: 넣지 않는다: ci",
             "user": {"login": "github-actions[bot]"}, "created_at": late}]
        self.assertQueued(gh)
        for comment in ({"body": f"/enqueue {HEAD} 이 줄은 지적이다", "user": {"login": "owner"}},  # text beyond the command counts
                        {"body": "<!-- baseline-enqueue:1 result=queued -->", "user": {"login": "owner"}}):  # not from the bot
            gh = self.gh()
            gh.extra["repos/o/r/issues/7/comments"] = [dict(comment, id=3, created_at=late)]
            self.assertRefused(gh, "판정하지 않은 외부 리뷰")

    def test_claude_review_state_comment_is_not_an_unjudged_external_review(self):
        gh = self.gh()
        state = '<!-- claude-review-state:v1 {"code_review":{"commit_sha":"%s","status":"completed"}} -->\nx' % HEAD
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 1, "body": state, "user": {"login": "github-actions[bot]"}, "created_at": "2026-01-01T00:20:00Z"}]
        self.assertQueued(gh)
        gh = self.gh()
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 1, "body": state, "user": {"login": "owner"}, "created_at": "2026-01-01T00:20:00Z"}]
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")

    def test_merge_queue_dequeued_notice_is_not_an_unjudged_external_review(self):
        marker = "<!-- merge-queue-dequeued:v1 -->"
        late = "2026-01-01T00:20:00Z"
        notice = f"{marker}\nPR이 머지 큐에서 빠졌다. 이유: CI 실패"
        gh = self.gh()
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 1, "body": notice, "user": {"login": "github-actions[bot]"}, "created_at": late}]
        self.assertQueued(gh)
        for comment in ({"body": notice, "user": {"login": "owner"}},  # not from the workflow's bot
                        {"body": notice, "user": {"login": "coderabbitai[bot]"}},  # another bot
                        {"body": f"새 지적\n{marker}", "user": {"login": "github-actions[bot]"}},  # not at the start
                        {"body": f" {marker}", "user": {"login": "github-actions[bot]"}},
                        {"body": f"{marker} P1: 지적\n이 줄은 틀렸다", "user": {"login": "github-actions[bot]"}}):  # same line
            gh = self.gh()
            gh.extra["repos/o/r/issues/7/comments"] = [dict(comment, id=1, created_at=late)]
            self.assertRefused(gh, "판정하지 않은 외부 리뷰")
        gh = self.gh()  # a real late comment beside the notice still counts
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 1, "body": notice, "user": {"login": "github-actions[bot]"}, "created_at": late},
            {"id": 2, "body": "이 줄은 틀렸다", "user": {"login": "owner"}, "created_at": late}]
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")

    def test_open_threads_are_listed_by_comment_id_with_the_review_report_command(self):
        gh = self.gh()
        gh.threads = [{"id": "T1", "isResolved": False, "comments": {"nodes": [{"databaseId": 5}, {"databaseId": 9}]}},
                      {"id": "T2", "isResolved": True, "comments": {"nodes": [{"databaseId": 6}]}},
                      {"id": "T3", "isResolved": False, "comments": {"nodes": [{"databaseId": 7}]}}]
        code, out = self.enqueue(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("해결하지 않은 리뷰 스레드 2개(스레드 첫 댓글 id: 5, 7)", out)
        self.assertIn("review-report <PR> --file <git rev-parse --git-path baseline-review.md가 출력한 경로> --thread 5=<판정>", out)
        self.assertNotIn("6", out.split("스레드 첫 댓글 id:")[1].split(")")[0])

    def test_a_missing_or_stale_review_field_points_at_review_report(self):
        for gh, reason in ((self.gh(grade=None), "「등급」이 없다"), (self.gh(reviewed="a" * 40), "「리뷰한 head」가")):
            code, out = self.enqueue(gh)
            self.assertEqual(code, 1, out)
            self.assertIn(reason, out)
            self.assertIn("손으로 쓰지 않고 `review-report`로 쓴다", out)

    def test_a_running_code_rabbit_review_is_a_note_not_a_refusal(self):
        gh = self.gh()
        gh.checks.append({"id": 2, "name": "CodeRabbit", "status": "in_progress", "conclusion": None, "app": {"id": 1}})
        self.assertQueued(gh)
        code, out = self.enqueue(self.gh())
        self.assertNotIn("알림", out)
        gh = self.gh()
        gh.checks.append({"id": 2, "name": "CodeRabbit", "status": "in_progress", "conclusion": None, "app": {"id": 1}})
        code, out = self.enqueue(gh)
        self.assertIn("enqueue: 알림: CodeRabbit이 아직 리뷰 중이다(CodeRabbit)", out)

    def test_a_bot_status_notice_after_the_report_is_not_a_finding(self):
        late = "2026-01-01T00:20:00Z"
        bot = {"login": "coderabbitai[bot]", "type": "Bot"}
        for marker in ("skip review", "rate limited"):
            gh = self.gh()
            gh.extra["repos/o/r/issues/7/comments"] = [{"id": 3, "user": bot, "created_at": late,
                                                         "body": f"<!-- This is an auto-generated comment: {marker} by coderabbit.ai -->\n> Review skipped"}]
            self.assertQueued(gh)
        gh = self.gh()
        gh.extra["repos/o/r/issues/7/comments"] = [{"id": 3, "user": bot, "created_at": late, "body": "여기가 틀렸다"}]
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")
        gh = self.gh()  # a person cannot hide a finding behind the marker
        gh.extra["repos/o/r/issues/7/comments"] = [{"id": 3, "user": {"login": "someone"}, "created_at": late,
                                                     "body": "<!-- This is an auto-generated comment: skip review by coderabbit.ai -->\n여기가 틀렸다"}]
        self.assertRefused(gh, "판정하지 않은 외부 리뷰")

    def test_a_finished_code_rabbit_review_and_a_pending_status_are_told_apart(self):
        gh = self.gh()
        gh.checks.append({"id": 2, "name": "CodeRabbit", "status": "completed", "conclusion": "success", "app": {"id": 1}})
        code, out = self.enqueue(gh)
        self.assertEqual(code, 0, out)
        self.assertNotIn("알림", out)
        gh = self.gh()
        gh.extra[f"repos/o/r/commits/{HEAD}/status"] = {"statuses": [{"context": "CodeRabbit", "state": "pending"}]}
        code, out = self.enqueue(gh)
        self.assertEqual(code, 0, out)
        self.assertIn("알림: CodeRabbit이 아직 리뷰 중이다(CodeRabbit)", out)


def main_baseline(test):
    """origin/main's baseline.py as a module, or skip the test when origin/main is not fetched."""
    import importlib.util
    source = subprocess.run(["git", "show", "origin/main:baseline.py"], cwd=ROOT, capture_output=True)
    if source.returncode:
        test.skipTest("origin/main is not fetched")
    main = importlib.util.module_from_spec(importlib.util.spec_from_loader("baseline_main", loader=None))
    exec(compile(source.stdout, "origin/main:baseline.py", "exec"), main.__dict__)
    return main


class OrdinaryGradeTests(unittest.TestCase):
    """POLICY §3 「일반 등급」: opt-in, reviewed like 어려움, queued by the agent only when nothing rests on the owner."""

    LINE = "\n- 상시 지시(일반 등급): `python3 -I .baseline/baseline.py enqueue <PR> <리뷰한 head>`\n".encode()
    CODE = {"src/a.py": b"x = 1\n"}

    def gh(self, changes=None, on=True, left="없음", grade="일반", reviewed=HEAD, model="Gemini 4 Neon"):
        tree = core_tree()
        if on:
            tree["AGENTS.md"] += self.LINE
        body = REPORT.format(head=reviewed, grade=grade, left=left).replace("고친 것:", f"리뷰한 모델: {model}\n고친 것:", 1)
        gh = EnqueueGitHub(tree, dict(tree, **(changes or self.CODE)), body=body)
        for path, data in (changes or self.CODE).items():
            gh.patches.setdefault(path, "@@ -0,0 +1 @@\n" + "".join(f"+{x}\n" for x in data.decode().splitlines()))
        commit = {"sha": HEAD, "commit": {"message": "x\n\nCo-Authored-By: Claude Code <noreply@anthropic.com>",
                                         "author": {"name": "o", "email": "someone@example.com"}},
                  "author": {"login": "owner"}, "committer": {"login": "owner"}}
        gh.pr_commits = lambda: [commit]
        gh.extra["repos/o/r/pulls/7/reviews"] = [{"id": 3, "user": {"login": "gemini-code-assist[bot]", "type": "Bot"}, "state": "COMMENTED",
                                                  "commit_id": HEAD, "submitted_at": "2026-01-01T00:05:00Z", "body": ""}]
        return gh

    def grade(self, gh):
        code, report, err = PreflightTests.preflight(self, gh)
        return report["grade"], " ".join(report["reasons"])

    def test_code_is_ordinary_only_in_a_repo_that_opted_in(self):
        self.assertEqual(self.grade(self.gh())[0], "일반")
        self.assertEqual(self.grade(self.gh(on=False))[0], "어려움")
        gh = self.gh(on=False)  # the PR itself cannot turn it on
        gh.head["AGENTS.md"] += self.LINE
        gh.raw[("o/r", "AGENTS.md", HEAD)] = gh.head["AGENTS.md"]
        self.assertEqual(self.grade(gh)[0], "어려움")
        inside = self.gh(on=False)  # a line inside the managed block does not opt in (POLICY §3)
        inside.base["AGENTS.md"] = inside.base["AGENTS.md"].replace(b"<!-- baseline:end -->", self.LINE + b"<!-- baseline:end -->")
        inside.raw[("o/r", "AGENTS.md", BASE)] = inside.base["AGENTS.md"]
        self.assertEqual(self.grade(inside)[0], "어려움")

    def test_sensitive_instruction_large_and_unreadable_changes_stay_hard(self):
        for path in (".github/workflows/x.yml", "package.json", "sub/notes.md", "prompts/a.txt", "skills/a.py", ".hooks/pre-push"):
            with self.subTest(path=path):
                self.assertEqual(self.grade(self.gh({path: b"x\n", **self.CODE}))[0], "어려움")
        self.assertEqual(self.grade(self.gh({"src/a.py": b"x\n" * 300}))[0], "일반")
        self.assertIn("301줄", self.grade(self.gh({"src/a.py": b"x\n" * 301}))[1])
        self.assertEqual(self.grade(self.gh({f"src/{i}.py": b"x\n" for i in range(15)}))[0], "일반")
        self.assertEqual(self.grade(self.gh({f"src/{i}.py": b"x\n" for i in range(16)}))[0], "어려움")
        gh = self.gh()
        gh.patches["src/a.py"] = ""
        self.assertIn("읽을 수 없는", self.grade(gh)[1])

    def test_a_fully_reviewed_ordinary_pr_is_queued(self):
        code, out = EnqueueTests.enqueue(self, self.gh())
        self.assertEqual(code, 0, out)

    def test_a_handled_p2_and_an_other_family_app_are_enough(self):
        for handling in ("#12로 옮김", "넘김, 화면에 드러나지 않는다"):
            code, out = EnqueueTests.enqueue(self, self.gh(left=f"\n- [Spec] P2: src/a.py:1 이름 (처리: {handling})"))
            self.assertEqual(code, 0, out)
        # Mentioning 소유자 in the finding text is still allowed when (처리: ...) does not defer to the owner.
        code, out = EnqueueTests.enqueue(self, self.gh(left="\n- [Spec] P2: src/a.py:1 소유자 안내 문구 (처리: #12로 옮김)"))
        self.assertEqual(code, 0, out)
        for login, queued in (("gemini-code-assist[bot]", 0), ("claude[bot]", 1), ("coderabbitai[bot]", 1)):  # a same-family reviewer
            gh = self.gh(model="Claude Opus 5.6")
            gh.extra["repos/o/r/pulls/7/reviews"][0]["user"]["login"] = login
            code, out = EnqueueTests.enqueue(self, gh)
            self.assertEqual(code, queued, out)

    def test_enqueue_and_status_name_the_owner_when_a_condition_is_missing(self):
        def no_app(gh):
            gh.extra["repos/o/r/pulls/7/reviews"] = []
        def foreign(gh):
            gh.extra["repos/o/r/pulls/7/reviews"][0]["commit_id"] = "e" * 40
        def earlier(gh):  # the app saw only an earlier commit of the PR
            first = dict(gh.pr_commits()[0], sha="9" * 40)
            commits = [first] + gh.pr_commits()
            gh.pr_commits = lambda: commits
            gh.extra["repos/o/r/pulls/7/reviews"][0]["commit_id"] = "9" * 40
            gh.commits["9" * 40] = ["src/a.py"]
        def unsigned(gh):
            gh.pr_commits()[0]["commit"]["message"] = "x"
        def rabbit(gh):  # an optional bot is not an independent review
            gh.extra["repos/o/r/pulls/7/reviews"][0]["user"]["login"] = "coderabbitai[bot]"
        def person(gh):
            gh.extra["repos/o/r/pulls/7/reviews"][0]["user"] = {"login": "owner", "type": "User"}
        cases = [({"left": "\n- [Spec] P2: src/a.py:1 이름"}, None, "남은 지적"), ({"left": "\n- [Spec] P2: src/a.py:1 이름 (처리: 소유자가 정한다)"}, None, "남은 지적"),
                 ({"left": "\n- [Spec] P2: src/a.py:1 이름 (처리: <까닭>)"}, None, "남은 지적"),
                 ({"left": "\n- [Spec] P1: src/a.py:1 깨짐 (처리: 넘김, 드물다)"}, None, "남은 지적"),
                 ({}, unsigned, "패밀리를 알 수 없다"), ({}, rabbit, "앱이 없다"), ({}, no_app, "앱이 없다"),
                 ({}, foreign, "앱이 없다"), ({}, earlier, "앱이 없다"), ({}, person, "앱이 없다")]
        for kwargs, change, reason in cases:
            with self.subTest(reason=reason, change=change and change.__name__):
                gh = self.gh(**kwargs)
                if change:
                    change(gh)
                code, out = EnqueueTests.enqueue(self, gh)
                self.assertEqual((code, gh.mutations), (1, []), out)
                self.assertIn(reason, out)
        gh = self.gh()
        no_app(gh)
        code, out = ReviewStatusTests.status(self, gh)
        self.assertEqual(code, 0, out)
        self.assertIn("큐에 넣는 사람: 소유자", out)
        code, out = ReviewStatusTests.status(self, self.gh())
        self.assertIn("큐에 넣는 사람: 에이전트", out)

    def test_status_and_enqueue_agree_on_a_late_review(self):
        late = [{"id": 8, "user": {"login": "coderabbitai[bot]", "type": "Bot"}, "created_at": "2026-01-01T00:20:00Z",
                 "updated_at": "2026-01-01T00:20:00Z", "body": "새 지적"}]
        for call in (EnqueueTests.enqueue, ReviewStatusTests.status):
            gh = self.gh()
            gh.extra["repos/o/r/issues/7/comments"] = late
            code, out = call(self, gh)
            self.assertEqual(code, 1, out)
            self.assertIn("판정하지 않은 외부 리뷰", out)

    def test_a_new_head_may_ask_the_same_app_again(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        import baseline as b
        old = "9" * 40
        for grade, seen, asks in (("일반", old, True), ("일반", HEAD, False), ("어려움", old, False)):
            with self.subTest(grade=grade, seen=seen[:1]):
                gh = self.gh(grade=grade)
                commits = [dict(gh.pr_commits()[0], sha=old)] + gh.pr_commits()
                gh.pr_commits = lambda: commits
                gh.commits[old] = ["src/a.py"]
                gh.extra["user"] = {"login": "owner"}
                gh.extra["repos/o/r/pulls/7/reviews"] = [{"id": 4, "user": {"login": "chatgpt-codex-connector[bot]"}, "state": "COMMENTED",
                                                          "commit_id": seen, "submitted_at": "2026-01-01T00:05:00Z"}]
                gh.extra["repos/o/r/issues/7/comments"] = [{"id": 5, "user": {"login": "owner"}, "author_association": "OWNER",
                                                            "created_at": "2026-01-01T00:04:00Z",
                                                            "body": f"@codex review\n\n<!-- baseline:cross-review head={seen} app=codex effort=- why=x -->"}]
                out = StringIO()
                with mock.patch.object(b.subprocess, "run", gh.run), redirect_stdout(out), redirect_stderr(out):
                    b.main(["cross-review", PR_URL, "--app", "codex", "--why", "x", "--dry-run"])
                self.assertEqual("달 댓글" in out.getvalue(), asks, out.getvalue())

    def test_ordinary_cross_review_skips_claude_falls_back_and_caps_at_three_rounds(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        import baseline as b

        def ask(gh, app):
            out = StringIO()
            with mock.patch.object(b.subprocess, "run", gh.run), redirect_stdout(out), redirect_stderr(out):
                code = b.main(["cross-review", PR_URL, "--app", app, "--why", "x", "--dry-run"])
            return code, out.getvalue()

        # Non-Anthropic implementer (openai): 일반 skips claude and picks gemini directly.
        gh = self.gh()
        gh.pr_commits()[0]["commit"]["message"] = "x\n\nCo-Authored-By: Codex <noreply@openai.com>"
        gh.extra["user"] = {"login": "owner"}
        gh.extra["repos/o/r/pulls/7/reviews"] = []
        self.assertEqual(ask(gh, "claude")[0], 1)
        code, out = ask(gh, "gemini")
        self.assertEqual((code, "달 댓글" in out), (0, True), out)

        # codex succeeded on an earlier head, then failed on head: falls back to gemini on head, and review-status passes.
        old = "9" * 40
        gh = self.gh()
        commits = [dict(gh.pr_commits()[0], sha=old)] + gh.pr_commits()
        gh.pr_commits = lambda: commits
        gh.commits[old] = ["src/a.py"]
        gh.extra["user"] = {"login": "owner"}
        gh.extra["repos/o/r/pulls/7/reviews"] = [{"id": 4, "user": {"login": "chatgpt-codex-connector[bot]"}, "state": "COMMENTED",
                                                  "commit_id": old, "submitted_at": "2026-01-01T00:05:00Z"}]
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 5, "user": {"login": "owner"}, "author_association": "OWNER", "created_at": "2026-01-01T00:04:00Z",
             "body": f"@codex review\n\n<!-- baseline:cross-review head={old} app=codex effort=- why=x -->"},
            {"id": 6, "user": {"login": "owner"}, "author_association": "OWNER", "created_at": "2026-01-01T00:06:00Z",
             "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=x -->"},
            {"id": 7, "user": {"login": "chatgpt-codex-connector[bot]"}, "created_at": "2026-01-01T00:07:00Z",
             "body": f'<!-- codex-review-state:v1 {{"code_review": {{"commit_sha": "{HEAD}", "status": "failed"}}}} -->'},
        ]
        code, out = ask(gh, "gemini")
        self.assertEqual((code, "달 댓글" in out), (0, True), out)
        gh.extra["repos/o/r/pulls/7/reviews"].append({"id": 8, "user": {"login": "gemini-code-assist[bot]"}, "state": "COMMENTED",
                                                      "commit_id": HEAD, "submitted_at": "2026-01-01T00:08:00Z"})
        code, out = ReviewStatusTests.status(self, gh)
        self.assertEqual(code, 0, out)
        self.assertIn("큐에 넣는 사람: 에이전트", out)

        # Max 3 rounds for the same app on 일반 PRs (POLICY §3).
        shas = ["7" * 40, "8" * 40, "9" * 40]
        gh = self.gh()
        head_commit = gh.pr_commits()[0]
        commits = [dict(head_commit, sha=s) for s in shas] + [head_commit]
        gh.pr_commits = lambda: commits
        for s in shas:
            gh.commits[s] = ["src/a.py"]
        gh.extra["user"] = {"login": "owner"}
        gh.extra["repos/o/r/pulls/7/reviews"] = [{"id": i, "user": {"login": "chatgpt-codex-connector[bot]"}, "state": "COMMENTED",
                                                  "commit_id": s, "submitted_at": "2026-01-01T00:05:00Z"} for i, s in enumerate(shas, 10)]
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": i, "user": {"login": "owner"}, "author_association": "OWNER", "created_at": "2026-01-01T00:04:00Z",
             "body": f"@codex review\n\n<!-- baseline:cross-review head={s} app=codex effort=- why=x -->"} for i, s in enumerate(shas, 20)]
        code, out = ask(gh, "codex")
        self.assertEqual(code, 1, out)
        self.assertIn("최대 3라운드", out)

    def test_an_older_reviewed_head_or_a_raised_grade_is_refused(self):
        self.assertEqual(EnqueueTests.enqueue(self, self.gh(reviewed="d" * 40))[0], 1)
        self.assertEqual(EnqueueTests.enqueue(self, self.gh(grade="어려움"))[0], 1)
        self.assertEqual(EnqueueTests.enqueue(self, self.gh(on=False))[0], 1)


class ReviewStatusTests(unittest.TestCase):
    def gh(self, reviewed=HEAD, changes=None, grade="쉬움", left="없음"):
        tree = core_tree()
        body = REPORT.format(head=reviewed, grade=grade, left=left) if grade else DOC_BODY
        gh = EnqueueGitHub(tree, dict(tree, **(changes or {"assets/app.png.import": b"x\n"})), body=body)
        gh.threads = [{"id": "T1", "isResolved": False, "comments": {"nodes": [{"databaseId": 5}, {"databaseId": 9}]}},
                      {"id": "T2", "isResolved": True, "comments": {"nodes": [{"databaseId": 6}]}}]
        bot = {"login": "coderabbitai[bot]", "type": "Bot"}
        gh.extra["repos/o/r/pulls/7/comments"] = [
            {"id": 5, "created_at": "2026-01-01T00:05:00Z", "user": bot, "path": "assets/app.png.import", "line": 3, "body": "첫 줄 지적\n둘째 줄", "html_url": "https://github.com/o/r/pull/7#r5"},
            {"id": 9, "created_at": "2026-01-01T00:05:00Z", "user": bot, "in_reply_to_id": 5, "path": "assets/app.png.import", "line": 3, "body": "답"},
            {"id": 6, "created_at": "2026-01-01T00:05:00Z", "user": bot, "path": "assets/app.png.import", "line": 8, "body": "닫힌 지적"}]
        return gh

    def resolved(self, gh):
        gh.threads[0]["isResolved"] = True
        return gh

    def status(self, gh, remote="false"):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        out = StringIO()
        with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": remote}), \
                redirect_stdout(out), redirect_stderr(out):
            code = b.main(["review-status", PR_URL])
        return code, out.getvalue()

    @staticmethod
    def bot(state, started):
        done = state != "in_progress"
        return {"id": 2, "name": "CodeRabbit", "status": "completed" if done else "in_progress",
                "conclusion": state if done else None, "app": {"id": 1}, "started_at": started}

    def test_review_status_and_enqueue_agree_on_a_late_external_review_and_empty_fields(self):
        late = {"user": {"login": "coderabbitai[bot]"}, "created_at": "2026-01-01T00:20:00Z", "body": "새 지적"}
        enq = EnqueueTests()
        for change, text in (("late", "판정하지 않은 외부 리뷰"), ("empty", "「완료 기준:」"), ("none", None)):
            gh = self.resolved(self.gh())
            if change == "late":
                gh.extra["repos/o/r/issues/7/comments"] = [late]
            if change == "empty":
                gh.body = gh.body.replace("완료 기준: x", "완료 기준:")
            code, out = self.status(gh)
            enqueued, said = enq.enqueue(gh)
            self.assertEqual(code, enqueued, (change, out, said))
            self.assertEqual(code, 0 if text is None else 1, out)
            if text:
                self.assertIn("병합 준비: 아니요", out)
                self.assertIn(text, out)
                self.assertIn(text, said)
            else:
                self.assertIn("병합 준비: 예", out)

    def test_review_status_and_enqueue_agree_on_the_merge_queue_dequeued_notice(self):
        notice = "<!-- merge-queue-dequeued:v1 -->\nPR이 머지 큐에서 빠졌다."
        enq = EnqueueTests()
        for login, body, ready in (("github-actions[bot]", notice, True), ("owner", notice, False),
                                   ("github-actions[bot]", "새 지적\n" + notice, False)):
            gh = self.resolved(self.gh())
            gh.extra["repos/o/r/issues/7/comments"] = [
                {"id": 1, "body": body, "user": {"login": login}, "created_at": "2026-01-01T00:20:00Z"}]
            code, out = self.status(gh)
            enqueued, said = enq.enqueue(gh)
            self.assertEqual(code, enqueued, (login, out, said))
            self.assertEqual(code, 0 if ready else 1, out)
            self.assertIn("병합 준비: 예" if ready else "판정하지 않은 외부 리뷰", out)

    def test_shows_each_open_thread_once_without_the_comment_text(self):
        gh = self.gh()
        code, out = self.status(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("열린 리뷰 스레드: 1개", out)
        self.assertIn("댓글 5 assets/app.png.import:3 coderabbitai[bot] https://github.com/o/r/pull/7#r5", out)
        self.assertNotIn("첫 줄 지적", out)  # written by anyone, read by an agent
        self.assertNotIn("닫힌 지적", out)
        self.assertIn("병합 준비: 아니요", out)
        self.assertIn("--thread 5=<판정>", out)
        self.assertEqual(gh.writes, [])  # reads only

    def test_cloud_reads_threads_from_the_proxy_route(self):
        code, out = self.status(self.gh(), remote="true")
        self.assertEqual(code, 1, out)
        self.assertIn("댓글 5 assets/app.png.import:3", out)

    def test_is_ready_with_ci_passed_no_open_thread_and_the_reviewed_head(self):
        code, out = self.status(self.resolved(self.gh()))
        self.assertEqual(code, 0, out)
        self.assertIn("병합 준비: 예", out)
        self.assertIn("CodeRabbit: 이 head에 check가 없다", out)

    def test_a_required_ci_that_is_running_or_failed_is_not_ready(self):
        for state in ("failure", None):
            gh = self.resolved(self.gh())
            gh.checks[0].update(conclusion=state, status="completed" if state else "in_progress")
            code, out = self.status(gh)
            self.assertEqual(code, 1, out)
            self.assertIn("필수 CI ci", out)

    def test_a_bot_review_is_waited_for_only_in_its_first_fifteen_minutes(self):
        from datetime import datetime, timedelta, timezone
        stamp = lambda ago: (datetime.now(timezone.utc) - ago).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        gh = self.resolved(self.gh())
        gh.checks.append(self.bot("in_progress", stamp(timedelta(minutes=3))))
        code, out = self.status(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("CodeRabbit이 아직 리뷰 중이다", out)
        gh = self.resolved(self.gh())
        gh.checks.append(self.bot("in_progress", stamp(timedelta(minutes=40))))
        code, out = self.status(gh)
        self.assertEqual(code, 0, out)
        self.assertIn("알림: CodeRabbit이 15분 넘게 끝나지 않았거나 시작 시각을 알 수 없다. 기다리지 않는다", out)

    def test_a_failed_bot_review_never_holds_the_pr(self):
        for state in ("failure", "timed_out", "cancelled"):  # a free plan's limit or an error
            gh = self.resolved(self.gh())
            gh.checks.append(self.bot(state, "2026-01-01T00:00:00Z"))
            code, out = self.status(gh)
            self.assertEqual(code, 0, out)
            self.assertIn("CodeRabbit이 실패로 끝났다", out)
            self.assertIn("병합 준비: 예", out)

    def test_a_neutral_bot_check_is_no_review_and_never_holds_the_pr(self):
        bot, rate = {"login": "coderabbitai[bot]"}, "<!-- This is an auto-generated comment: rate limited by coderabbit.ai -->"
        skip = "<!-- This is an auto-generated comment: skip review by coderabbit.ai -->"
        edited = [{"user": bot, "body": rate, "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:09:00Z"},
                  {"user": bot, "body": skip, "created_at": "2026-01-01T00:05:00Z", "updated_at": "2026-01-01T00:05:00Z"}]
        for comments, label in (([{"user": bot, "body": "", "created_at": "2026-01-01T00:00:00Z"}], "리뷰 없음"),
                                ([{"user": bot, "body": rate, "created_at": "2026-01-01T00:00:00Z"}], "리뷰 없음(한도 초과)"),
                                (edited, "리뷰 없음(한도 초과)"),  # an older comment edited into the notice last
                                (edited[1:], "리뷰 없음")):
            gh = self.resolved(self.gh())
            gh.checks.append(self.bot("neutral", "2026-01-01T00:00:00Z"))
            gh.extra["repos/o/r/issues/7/comments"] = comments
            code, out = self.status(gh)
            self.assertIn(f"CodeRabbit: CodeRabbit {label}\n", out)
            self.assertNotIn("CodeRabbit 통과", out)
            self.assertEqual(code, 0, out)  # POLICY §3: a bot that does not review never holds the PR
            self.assertIn("병합 준비: 예", out)

    def test_another_reviewed_head_or_left_findings_are_not_ready_for_an_easy_pr(self):
        code, out = self.status(self.resolved(self.gh(reviewed="b" * 40)))
        self.assertEqual(code, 1, out)
        self.assertIn("Review 칸의 리뷰한 head: 다름", out)
        self.assertIn("손으로 쓰지 않고 `review-report`로 쓴다", out)
        code, out = self.status(self.resolved(self.gh(left="- [Spec] 남음")))
        self.assertEqual(code, 1, out)
        self.assertIn("「남은 지적」이 「남은 지적: 없음」 한 줄이 아니다", out)

    def test_an_easy_pr_with_only_docs_after_the_reviewed_head_is_ready(self):
        reviewed = "b" * 40
        for path, ready in (("docs/a.md", True), ("src/b.py", False)):
            gh = self.resolved(self.gh(reviewed=reviewed))
            gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": "ahead", "total_commits": 1, "commits": [{"sha": HEAD}],
                                                                  "files": [{"filename": path}]}
            gh.extra[f"repos/o/r/commits/{HEAD}"] = {"parents": [{"sha": reviewed}], "files": [{"filename": path}]}
            code, out = self.status(gh)
            self.assertEqual(code, 0 if ready else 1, out)
            self.assertIn("문서만 바꿨거나 PR 자신의 변경이 같아 지금 head를 리뷰한 것으로 본다" if ready else f"문서 아닌 파일을 바꿨다: \"{path}\"", out)

    def test_findings_that_are_only_p2_do_not_block_an_easy_or_a_hard_pr(self):
        left = "\n- [Spec] P2: 이름이 낫다\n- [Standards] P2: 줄이 길다"
        code, out = self.status(self.resolved(self.gh(left=left)))
        self.assertEqual(code, 0, out)
        self.assertIn("알림: 「남은 지적」에 막지 않는 지적이 2개 있다", out)
        code, out = self.status(self.hard(left=left))
        self.assertEqual(code, 0, out)

    def exempt(self, left, covered=True):
        reviewed = "b" * 40
        gh = self.hard(reviewed=reviewed, left=left)
        gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": "ahead", "total_commits": 1, "commits": [{"sha": HEAD}]}
        if covered:
            gh.body = gh.body.replace("외부 리뷰 판정: 없음\n", f"외부 리뷰 판정: 없음\n재리뷰 예외: {HEAD[:7]} 지적을 그대로 고쳤다\n")
        return self.status(gh)

    def test_p1_blocks_unless_a_hard_pr_s_re_review_exception_covers_every_later_commit(self):
        p1 = "\n- [Spec] P1: 틀렸다\n- [Standards] P2: 줄이 길다"
        code, out = self.status(self.resolved(self.gh(left=p1)))  # easy: the reviewed head is the head, the fix needs a new review
        self.assertEqual(code, 1, out)
        code, out = self.exempt(p1, covered=False)
        self.assertEqual(code, 1, out)
        self.assertIn("재리뷰 예외:", out)
        code, out = self.exempt(p1)
        self.assertEqual(code, 0, out)
        self.assertIn(f"git diff {'b' * 40}..{HEAD}", out)  # the owner still views the diff

    def test_p0_security_unjudged_and_unrecognized_findings_block_even_with_the_exception(self):
        for left in ("\n- [Spec] P0: 깨진다", "\n- 보안 지적(비공개 전달)", "보안 지적(비공개 전달)", "\n- 외부 리뷰 미판정 댓글 5",
                     "\n- [Spec] 심각도 없음", "\n- [Spec] P1 a.py:1 x", "\n- [Spec] P1: 틀렸다\n- 그냥 의견", "\n- [Spec] P1: 틀렸다\n보안 지적(비공개 전달)",
                     "\n- [Spec] P1: 보안 지적(비공개 전달)", "\n- [Spec] P2: 외부 리뷰 미판정 댓글 5"):
            code, out = self.exempt(left)
            self.assertEqual(code, 1, out + left)
            self.assertIn("「남은 지적」이", out)
        code, out = self.status(self.resolved(self.gh(left="\n- 보안 지적(비공개 전달)")))
        self.assertEqual(code, 1, out)

    def test_an_owner_decision_p1_leaves_a_hard_pr_waiting_for_the_owner_never_ready(self):
        left = "\n- [소유자 판단] P1: assets/app.png.import:1 불확실: 소유자가 고른다\n- [Spec] P2: 이름이 낫다"
        code, out = self.status(self.hard(left=left))
        self.assertEqual(code, 1, out)
        self.assertIn("병합 준비: 소유자 판단 대기\n", out)
        self.assertIn("  - [소유자 판단] P1: assets/app.png.import:1 불확실: 소유자가 고른다", out.split("병합 준비:")[1])
        self.assertIn("막지 않는 지적이 1개", out)
        code, out = self.exempt(left)  # later commits all carry a 재리뷰 예외: still the owner's call, with the diff named
        self.assertEqual(code, 1, out)
        self.assertIn("병합 준비: 소유자 판단 대기", out)
        self.assertIn(f"git diff {'b' * 40}..{HEAD}", out.split("병합 준비:")[1])
        code, out = self.exempt(left, covered=False)  # a later commit with no line is not hidden behind the owner's call
        self.assertIn("병합 준비: 아니요", out)
        code, out = self.status(self.resolved(self.gh(left=left)))  # easy PRs have no owner path
        self.assertIn("병합 준비: 아니요", out)
        self.assertEqual(EnqueueTests().enqueue(self.resolved(self.gh(left=left)))[0], 1)
        for blocking in ("\n- [소유자 판단] P0: 깨진다", "\n- [소유자 판단] 심각도 없음", "\n- [소유자 판단] P1: 보안 지적(비공개 전달)",
                         "\n- [소유자 판단] P1: x\n- 보안 지적(비공개 전달)", "\n- [소유자 판단] P1: 외부 리뷰 미판정 댓글 5",
                         "\n- [소유자 판단] P1: x\n- [Spec] P1: y"):
            code, out = self.status(self.hard(left=blocking))
            self.assertEqual(code, 1, out + blocking)
            self.assertIn("병합 준비: 아니요", out, blocking)

    def test_pr_358_s_remaining_findings_still_block_with_the_owner_path(self):
        import baseline as b  # its 「남은 지적」 (shortened): a security item and P3, which REVIEW.md does not define
        left = ("\n- 보안 지적(비공개 전달)\n- [Standards] P3 baseline.py:1308 불확실: 정한 경로 목록이 코드 리터럴로만 있다"
                "\n- [Spec] P3 POLICY.md:27 불확실: 사이트 빌드 안내가 `.md`만 말한다")
        self.assertTrue(b.findings_block(REPORT.format(head=HEAD, grade="어려움", left=left), relax=True, owner=True)[0])

    def test_a_line_after_없음_is_checked_like_one_after_a_list(self):
        import baseline as b
        head = "## Review\n리뷰한 head: x\n등급: 쉬움\n남은 지적: 없음\n{}"
        self.assertEqual(b.findings_block(head.format("보안 지적(비공개 전달)\n")), (True, []))
        self.assertEqual(b.findings_block(head.format("외부 리뷰 판정: 없음\n")), (False, []))
        self.assertEqual(b.findings_block(head.format("")), (False, []))

    def test_coderabbit_html_comment_after_the_findings_is_not_stray(self):
        import baseline as b
        note = "<!-- This is an auto-generated comment: release notes by coderabbit.ai -->\n"
        head = "## Review\n리뷰한 head: x\n등급: 쉬움\n남은 지적: {}\n"
        for left in ("없음", "\n- [Spec] P2: 낫다"):
            for tail in (note, "\n" + note):
                self.assertFalse(b.findings_block(head.format(left) + tail)[0], (left, tail))
        self.assertTrue(b.findings_block(head.format("없음") + "보안 지적(비공개 전달)\n" + note)[0])
        self.assertTrue(b.findings_block(head.format("\n- [Spec] P2: 낫다") + "보안 지적(비공개 전달)\n" + note)[0])

    def test_only_a_one_line_coderabbit_comment_is_skipped_after_the_findings(self):
        import baseline as b
        head = "## Review\n리뷰한 head: x\n등급: 쉬움\n남은 지적: 없음\n"
        for tail in ("<!-- c -->\n보안 지적(비공개 전달)\n", "<!--\n- [Spec] P0: 숨김\n-->\n",
                     "<!-- coderabbit -->\n<!-- c -->\n보안 지적(비공개 전달)\n", "<!-- a\ncoderabbit -->\n"):
            self.assertTrue(b.findings_block(head + tail)[0], tail)
        for tail in ("<!-- coderabbit-ai-generated:v1 -->\n\n<!-- coderabbit-ai-generated:v1 -->\n", "\n<!-- coderabbit-ai-generated:v1 -->\n"):
            self.assertFalse(b.findings_block(head + tail)[0], tail)

    def test_the_real_pr_body_with_coderabbit_comments_is_not_stray(self):
        import baseline as b
        body = (
            "## Review\n\n리뷰어(구현과 다른 컨텍스트): 새 세션\n리뷰한 head: f05f1b5\n등급: 어려움\n고친 것: 없음\n남은 지적: 없음\n"
            "외부 리뷰 판정: CodeRabbit 4건을 판정했다.\n\n<!-- This is an auto-generated comment: release notes by coderabbit.ai -->\n\n"
            "<!-- coderabbit-ai-generated:v1 -->\n\n## Summary by CodeRabbit\n\n* **버그 수정**\n\n"
            "<!-- end of auto-generated comment: release notes by coderabbit.ai -->\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_\n")
        self.assertEqual(b.findings_block(body), (False, []))
        self.assertEqual(b.findings_block(body.replace("외부 리뷰 판정: CodeRabbit 4건을 판정했다.\n", "")), (False, []))

    def test_a_running_bot_review_without_a_start_time_is_not_waited_for(self):
        gh = self.resolved(self.gh())
        run = self.bot("in_progress", None)
        run.pop("started_at")
        gh.checks.append(run)
        code, out = self.status(gh)
        self.assertEqual(code, 0, out)
        self.assertIn("시작 시각을 알 수 없다. 기다리지 않는다", out)

    def test_an_easy_pr_needs_the_grade_line_and_a_findings_line_like_enqueue(self):
        for old, new, reason in (("등급: 쉬움\n", "", "「등급」이 없다"), ("남은 지적: 없음\n", "", "「남은 지적」이"),
                                 ("남은 지적: 없음\n", "남은 지적:\n", "「남은 지적」이"), ("등급: 쉬움\n", "등급: 보통\n", "「등급」이")):
            gh = self.resolved(self.gh())
            self.assertIn(old, gh.body)
            gh.body = gh.body.replace(old, new, 1)
            code, out = self.status(gh)
            self.assertEqual(code, 1, (old, new, out))
            self.assertIn(reason, out)

    def test_a_head_that_moves_while_reading_is_an_error(self):
        gh = self.resolved(self.gh())
        reads, answer = [], gh.answer

        def moving(path):
            result = answer(path)
            if path.split("?")[0] == "repos/o/r/pulls/7" and "page=" not in path:
                reads.append(1)
                if len(reads) >= 3:  # preflight reads the PR twice; the last read is review-status's own
                    result = dict(result, head=dict(result["head"], sha="d" * 40))
            return result
        gh.answer = moving
        code, out = self.status(gh)
        self.assertEqual(code, 2, out)
        self.assertIn("실행 중에 head가", out)

    def test_a_docs_pr_needs_no_review_field(self):
        gh = self.resolved(self.gh(changes={"docs/a.md": b"a\n"}, grade=None))
        code, out = self.status(gh)
        self.assertEqual(code, 0, out)
        self.assertIn("Review 칸: 문서 등급이라 필요 없다", out)

    def test_a_hard_pr_may_be_ahead_of_the_reviewed_head_by_the_re_review_exception(self):
        reviewed = "b" * 40
        hard = {".github/workflows/x.yml": b"x\n"}
        gh = self.resolved(self.gh(reviewed=reviewed, changes=hard, grade="어려움"))
        gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": "ahead", "total_commits": 1, "commits": [{"sha": HEAD}]}
        gh.body = gh.body.replace("외부 리뷰 판정: 없음\n", f"외부 리뷰 판정: 없음\n재리뷰 예외: {HEAD[:7]} 문서만 고쳤다\n")
        code, out = self.status(gh)
        self.assertEqual(code, 0, out)
        self.assertIn("알림: 리뷰한 head 뒤에 커밋이 있고", out)
        self.assertIn(f"git diff {reviewed}..{HEAD}", out)
        gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": "diverged"}
        code, out = self.status(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("「리뷰한 head」가 지금 head가 아니다", out)

    HARD = {".github/workflows/x.yml": b"x\n"}

    def hard(self, **kwargs):
        return self.resolved(self.gh(changes=dict(self.HARD, **kwargs.pop("more", {})), grade="어려움", **kwargs))

    def test_a_skipped_bot_check_is_not_a_review(self):
        gh = self.hard()
        gh.checks.append(self.bot("skipped", "2026-01-01T00:00:00Z"))
        code, out = self.status(gh)
        self.assertIn("CodeRabbit: CodeRabbit 건너뜀", out)
        self.assertNotIn("CodeRabbit 통과", out)
        self.assertIn("알림: CodeRabbit이 이 head를 리뷰하지 않았다", out)  # no .coderabbit.yaml: nothing says a request is needed
        self.assertEqual(code, 0, out)

    def test_a_hard_pr_without_a_review_request_is_blocked_when_auto_review_is_off(self):
        for requested, ready in ((False, False), (True, True)):
            gh = self.hard()
            gh.raw[("o/r", ".coderabbit.yaml", BASE)] = b"reviews:\n  auto_review:\n    enabled: false\n"
            gh.checks.append(self.bot("skipped", "2026-01-01T00:00:00Z"))
            if requested:
                gh.extra["repos/o/r/issues/7/comments"] = [{"id": 1, "user": {"login": "owner"}, "body": "@coderabbitai review",
                                                            "created_at": "2026-01-01T00:00:00Z"}]
            code, out = self.status(gh)
            self.assertEqual(code, 0 if ready else 1, out)
            self.assertEqual("`@coderabbitai review`" in out and "요청이 없다" in out, not ready, out)

    def test_a_failed_bot_run_or_a_full_review_request_never_holds_a_hard_pr(self):
        # A failed run means the bot was asked, by comment or by the checkbox on its own comment (which leaves no comment).
        for conclusion, comment, ready in (("failure", None, True), ("neutral", None, True), ("skipped", "@coderabbitai full review", True),
                                           ("skipped", "@coderabbitai review 부탁합니다", False)):
            gh = self.hard()
            gh.raw[("o/r", ".coderabbit.yaml", BASE)] = b"reviews:\n  auto_review:\n    enabled: false\n"
            gh.checks.append(self.bot(conclusion, "2026-01-01T00:00:00Z"))
            if comment:
                gh.extra["repos/o/r/issues/7/comments"] = [{"id": 1, "user": {"login": "owner"}, "body": comment,
                                                            "created_at": "2026-01-01T00:00:00Z"}]
            code, out = self.status(gh)
            self.assertEqual(code, 0 if ready else 1, (conclusion, comment, out))
            self.assertEqual("요청이 없다" in out, not ready, out)

    def test_a_person_s_change_request_closed_merged_and_draft_prs_are_not_ready(self):
        gh = self.resolved(self.gh())
        gh.extra["repos/o/r/pulls/7/reviews"] = [{"id": 1, "user": {"login": "owner"}, "state": "CHANGES_REQUESTED",
                                                  "submitted_at": "2026-01-01T00:00:00Z", "body": ""}]
        code, out = self.status(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("사람의 변경 요청이 남아 있다: owner", out)
        for attr, value, reason in (("pr_state", "closed", "열려 있지 않다"), ("draft", True, "draft PR이다")):
            gh = self.resolved(self.gh())
            setattr(gh, attr, value)
            code, out = self.status(gh)
            self.assertEqual(code, 1, out)
            self.assertIn(reason, out)

    def test_a_base_that_moved_to_another_commit_of_the_same_branch_is_an_error(self):
        gh = self.resolved(self.gh())
        reads, answer = [], gh.answer

        def moving(path):
            result = answer(path)
            if path.split("?")[0] == "repos/o/r/pulls/7" and "page=" not in path:
                reads.append(1)
                if len(reads) >= 3:  # same branch name, other commit: only the last read sees it
                    result = dict(result, base=dict(result["base"], sha="e" * 40))
            return result
        gh.answer = moving
        code, out = self.status(gh)
        self.assertEqual(code, 2, out)
        self.assertIn("실행 중에 base가", out)

    def test_a_body_edit_during_the_reads_is_an_error(self):
        gh = self.resolved(self.gh())
        seen, answer = [], gh.answer

        def moving(path):
            result = answer(path)
            if path.startswith("repos/o/r/issues/7/comments"):
                seen.append(1)  # the last read before the final PR read
            elif seen and path.split("?")[0] == "repos/o/r/pulls/7" and "page=" not in path:
                result = dict(result, body=result["body"] + "\n- 보안 지적(비공개 전달)")
            return result
        gh.answer = moving
        code, out = self.status(gh)
        self.assertTrue(seen, out)
        self.assertEqual(code, 2, out)
        self.assertIn("실행 중에 PR 본문이 바뀌었다", out)

    def test_a_push_during_the_last_reads_is_an_error(self):
        gh = self.hard()
        gh.raw[("o/r", ".coderabbit.yaml", BASE)] = b"reviews:\n  auto_review:\n    enabled: false\n"
        seen, answer = [], gh.answer

        def moving(path):
            result = answer(path)
            if path.startswith("repos/o/r/issues/7/comments"):
                seen.append(1)  # the last read before the final PR read
            elif seen and path.split("?")[0] == "repos/o/r/pulls/7" and "page=" not in path:
                result = dict(result, head=dict(result["head"], sha="d" * 40))
            return result
        gh.answer = moving
        code, out = self.status(gh)
        self.assertTrue(seen, out)
        self.assertEqual(code, 2, out)
        self.assertIn("실행 중에 head가", out)

    def test_a_commit_after_the_reviewed_head_must_be_written_in_the_review_field(self):
        reviewed = "b" * 40
        for written, ready in ((None, False), ("outside", False), ("bare", False), ("inside", True)):
            gh = self.hard(reviewed=reviewed)
            gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": "ahead", "commits": [{"sha": HEAD}]}
            line = f"재리뷰 예외: {HEAD[:7]} 문서만 고쳤다\n"
            if written == "outside":  # in another section (Summary, a bot's summary): not the Review field
                gh.body += "\n" + line
            elif written == "bare":  # the SHA in the Review section but not as a `재리뷰 예외:` line with a reason
                gh.body = gh.body.replace("고친 것: 없음\n", f"고친 것: {HEAD[:7]}\n")
            elif written == "inside":
                gh.body = gh.body.replace("외부 리뷰 판정: 없음\n", "외부 리뷰 판정: 없음\n" + line)
            code, out = self.status(gh)
            self.assertEqual(code, 0 if ready else 1, out)
            self.assertEqual("Review 칸에 없다" in out, not ready, out)

    PATCH = "@@ -0,0 +1 @@\n+x"
    OLD_BASE = "a" * 40  # the merge base at the reviewed head; BASE is the one at head

    def merged(self, reviewed_patch=PATCH, merged_in=(), between=("docs/other.md",), old_base=OLD_BASE):
        """A hard PR reviewed at 9…, then updated by merges: merged_in are commits the base branch already has, between
        the files the base branch changed from the old merge base to the new one."""
        reviewed = "9" * 40
        gh = self.hard(reviewed=reviewed)
        gh.patches[".github/workflows/x.yml"] = self.PATCH
        gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {
            "status": "ahead", "total_commits": len(merged_in) + 1, "commits": [{"sha": sha} for sha in (*merged_in, HEAD)]}
        file = {"filename": ".github/workflows/x.yml", "status": "added"}
        if reviewed_patch is not None:
            file["patch"] = reviewed_patch
        gh.extra[f"repos/o/r/compare/{BASE}...{reviewed}"] = {"status": "ahead", "files": [file],
                                                              "merge_base_commit": {"sha": old_base}}
        gh.extra[f"repos/o/r/compare/{old_base}...{BASE}"] = {"status": "ahead", "files": [{"filename": f} for f in between]}
        return gh

    def test_merges_that_leave_the_pr_s_own_change_unchanged_need_no_exception_line(self):  # smallnext#575
        main = "e" * 40  # a commit of the base branch that a merge brought in
        code, out = self.status(self.merged(merged_in=(main,)))
        self.assertEqual(code, 0, out)
        self.assertIn("PR 자신의 변경(diff 줄)이 같다. 지금 head를 리뷰한 것으로 본다", out)
        self.assertNotIn("재리뷰 예외:", out)
        gh = self.merged(merged_in=(main,))
        gh.body = gh.body.replace("남은 지적: 없음", "남은 지적:\n- [Spec] P1: 틀렸다")
        code, out = self.status(gh)  # the usual rules: a P1 still blocks
        self.assertEqual(code, 1, out)
        gh = self.merged(old_base=BASE)  # the same merge base: nothing in between to read
        code, out = self.status(gh)
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.calls_to(f"repos/o/r/compare/{BASE}...{BASE}"), 0)

    def test_a_base_change_to_a_file_the_pr_changes_is_not_the_same_change(self):
        for between in ((".github/workflows/x.yml",), ("docs/other.md",) * 300):  # a PR file, or a cut list
            code, out = self.status(self.merged(between=between))
            self.assertEqual(code, 1, out)
            self.assertNotIn("PR 자신의 변경(diff 줄)이 같다", out)

    def test_a_change_after_the_review_still_needs_lines_for_the_pr_s_own_commits_only(self):
        main = "e" * 40
        code, out = self.status(self.merged("@@ -0,0 +1 @@\n+y", (main,)))
        self.assertEqual(code, 1, out)
        self.assertIn(f"`재리뷰 예외:` 줄이 Review 칸에 없다: {HEAD[:7]}.", out)
        self.assertNotIn(main[:7], out)

    def test_a_change_moved_elsewhere_with_the_same_context_is_not_the_same_change(self):
        gh = self.merged("@@ -10,2 +10,3 @@\n a\n+x\n b")  # reviewed: x between a and b at line 10
        gh.patches[".github/workflows/x.yml"] = "@@ -40,2 +40,3 @@\n a\n+x\n b"  # head: the same lines at line 40
        code, out = self.status(gh)
        self.assertEqual(code, 1, out)
        self.assertNotIn("PR 자신의 변경(diff 줄)이 같다", out)
        self.assertIn(f"`재리뷰 예외:` 줄이 Review 칸에 없다: {HEAD[:7]}", out)

    def test_a_file_without_a_patch_falls_back_to_exception_lines(self):
        code, out = self.status(self.merged(None))
        self.assertEqual(code, 1, out)
        self.assertIn(f"`재리뷰 예외:` 줄이 Review 칸에 없다: {HEAD[:7]}", out)
        self.assertNotIn("PR 자신의 변경(diff 줄)이 같다", out)

    def folded_and_old(self):
        import baseline as b
        old = REPORT.format(head=HEAD, grade="어려움", left="\n- [Spec] P2: 이름").replace(
            "외부 리뷰 판정: 없음\n", f"외부 리뷰 판정: 없음\n재리뷰 예외: {HEAD[:7]} 문서만 고쳤다\n")
        _, report, _, _ = b.review_parts(old)
        return b.replace_review(old, b.fold_review("\n\n".join(report))), old, report

    def test_a_folded_review_section_and_an_old_unfolded_one_read_the_same(self):
        import baseline as b
        folded, old, report = self.folded_and_old()
        self.assertIn("## Review\n\n등급: 어려움\n\n<details><summary>리뷰 기록</summary>\n\n", folded)
        self.assertIn("\n\n</details>\n\n남은 지적: \n- [Spec] P2: 이름\n\n## Summary by CodeRabbit", folded)
        for body in (old, folded):
            lines = b.section(body.encode(), "Review")
            self.assertEqual(b.review_fields(body), {"리뷰한 head": HEAD, "등급": "어려움", "남은 지적": " (목록이 이어진다)"})
            self.assertEqual(b.findings_block(body), (False, ["[Spec] P2: 이름"]))
            self.assertEqual(b.exception_reasons(lines), {HEAD[:7]: "문서만 고쳤다"})
            self.assertEqual(b.report_problems("\n\n".join(b.review_parts(body)[1]), HEAD), [])
        self.assertEqual(b.fold_review("\n\n".join(b.review_parts(folded)[1])), b.fold_review("\n\n".join(report)))  # folds once

    def test_origin_main_s_parser_reads_a_folded_body(self):
        """A revert, or an older copy (a cloud /enqueue on an old `.baseline/`), must read new bodies the same way."""
        main = main_baseline(self)
        import baseline as b
        for left, items in (("없음", []), ("\n- [Spec] P2: 이름", ["[Spec] P2: 이름"])):
            old = REPORT.format(head=HEAD, grade="쉬움", left=left)
            body = b.replace_review(old, b.fold_review("\n\n".join(b.review_parts(old)[1])))
            self.assertIn(b.REVIEW_FOLD[0], body)
            self.assertEqual(main.review_fields(body), b.review_fields(body))
            self.assertEqual(main.findings_block(body), (False, items), body)

    def test_a_field_with_leading_spaces_stays_visible(self):
        import baseline as b
        folded = b.fold_review("리뷰어: x\n검토 범위: 1/1\n  등급: 어려움\n  남은 지적: 없음\n")
        self.assertEqual(folded, f"  등급: 어려움\n\n{b.REVIEW_FOLD[0]}\n\n리뷰어: x\n검토 범위: 1/1\n\n{b.REVIEW_FOLD[1]}\n\n  남은 지적: 없음")

    def test_an_ahead_compare_that_lists_no_commit_is_never_an_exception(self):
        reviewed = "b" * 40
        gh = self.hard(reviewed=reviewed)
        gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": "ahead", "commits": []}
        code, out = self.status(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("「리뷰한 head」가 지금 head가 아니다", out)

    def test_more_later_commits_than_compare_lists_are_never_an_exception(self):
        reviewed = "b" * 40  # compare lists at most 250 commits
        gh = self.hard(reviewed=reviewed)
        gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": "ahead", "total_commits": 251, "commits": [{"sha": HEAD}]}
        gh.body = gh.body.replace("외부 리뷰 판정: 없음\n", f"외부 리뷰 판정: 없음\n재리뷰 예외: {HEAD} 문서만 고쳤다\n")
        code, out = self.status(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("「리뷰한 head」가 지금 head가 아니다", out)

    def test_a_short_sha_that_names_two_later_commits_covers_neither(self):
        reviewed, twin = "b" * 40, HEAD[:7] + "0" * 33
        for line, ready in ((f"재리뷰 예외: {HEAD[:7]} 문서만 고쳤다\n", False),
                            (f"재리뷰 예외: {HEAD} 문서만 고쳤다\n재리뷰 예외: {twin} 문서만 고쳤다\n", True)):
            gh = self.hard(reviewed=reviewed)
            gh.commits = {twin: [], **gh.commits}  # both are the PR's own commits
            gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = {"status": "ahead", "commits": [{"sha": twin}, {"sha": HEAD}]}
            gh.body = gh.body.replace("외부 리뷰 판정: 없음\n", "외부 리뷰 판정: 없음\n" + line)
            code, out = self.status(gh)
            self.assertEqual(code, 0 if ready else 1, out)

    def test_more_threads_than_one_page_is_an_error_not_ready(self):
        gh = self.resolved(self.gh())
        gh.thread_total = 101
        code, out = self.status(gh)
        self.assertEqual(code, 2, out)
        self.assertIn("101개라 처음 2개만 읽었다", out)

    def test_a_docs_pr_with_a_wrong_grade_or_remaining_finding_is_not_ready(self):
        for kwargs, text in (({"grade": "중간"}, "「등급」이"), ({"left": "스레드 하나"}, "「남은 지적」이")):
            gh = self.resolved(self.gh(changes={"README.md": b"x\n"}, **kwargs))
            code, out = self.status(gh)
            self.assertEqual(code, 1, out)
            self.assertIn(text, out)

    def test_cloud_thread_list_that_misses_a_review_comment_is_an_error(self):
        gh = self.resolved(self.gh())
        gh.threads = gh.threads[1:]  # the proxy list was cut: comment 5 has no thread
        code, out = self.status(gh, remote="true")
        self.assertEqual(code, 2, out)
        self.assertIn("스레드 목록에 없는 리뷰 댓글", out)

    def test_a_base_that_moved_during_the_run_is_an_error(self):
        gh = self.resolved(self.gh())
        orig, reads = gh.answer, []

        def answer(path):
            result = orig(path)
            if path.split("?")[0] == "repos/o/r/pulls/7" and "page=" not in path:
                reads.append(1)
                if len(reads) >= 3:
                    result = dict(result, base=dict(result["base"], ref="other"))
            return result
        gh.answer = answer
        code, out = self.status(gh)
        self.assertEqual(code, 2, out)
        self.assertIn("base가 other로 바뀌었다", out)


@slow
class ApiCountTests(unittest.TestCase):
    """Reading a PR costs a fixed number of REST calls: git lists its commits and files and reads the files.
    The consumer's origin is a local bare repository; REST answers come from EnqueueGitHub with its fake SHAs."""

    def setUp(self):
        import baseline as b
        from unittest import mock
        self.b = b
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.origins = {}  # pr(): (files, commits, hard) -> (origin shas, listed commits)
        for name in ("GIT_TREES", "GIT_DIRS", "GIT_SIZES"):  # each test fetches into its own bare repos
            patcher = mock.patch.dict(getattr(b, name), clear=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def origin(self, base, commits):
        """(base SHA, head SHA, host): o/r with base on main and one commit per {path: bytes or None} in commits."""
        self.b.GIT_TREES.clear()  # a new host: the bare repos of the last one point elsewhere
        self.b.GIT_DIRS.clear()
        self.b.GIT_SIZES.clear()
        root = Path(tempfile.mkdtemp(dir=self.tmp.name))
        host, work = root / "host", root / "work"
        work.mkdir()

        def git(*args):
            return REAL_RUN(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                             "-c", "gc.auto=0", "-c", "maintenance.auto=false", *args],  # no detached gc under the clone
                            cwd=work, check=True, capture_output=True).stdout.decode().strip()
        git("init", "-q", "-b", "main")
        for tree in [base] + commits:
            for rel, data in tree.items():
                if data is None:
                    (work / rel).unlink()
                    continue
                (work / rel).parent.mkdir(parents=True, exist_ok=True)
                if isinstance(data, str):  # a symlink to that target
                    os.symlink(data, work / rel)
                else:
                    (work / rel).write_bytes(data)
            git("add", "-A")
            git("commit", "-q", "--allow-empty", "-m", "c")
            if tree is base:
                base_sha = git("rev-parse", "HEAD")
        self.listed = git("rev-list", "--reverse", f"{base_sha}..HEAD").split()  # the PR's commits, oldest first
        bare = host / "o" / "r.git"
        REAL_RUN(["git", "clone", "-q", "--bare", str(work), str(bare)], check=True, capture_output=True)
        for key, value in (("uploadpack.allowFilter", "true"), ("uploadpack.allowAnySHA1InWant", "true")):
            REAL_RUN(["git", "--git-dir", str(bare), "config", key, value], check=True, capture_output=True)
        return base_sha, git("rev-parse", "HEAD"), str(host)

    def run_main(self, gh, argv, shas=None, host=None):
        """(code, output) of main(argv). shas: (base, head) of the origin; REST paths and answers swap them for
        the fake BASE and HEAD, so EnqueueGitHub answers as usual. Only the bare-repo git calls run for real."""
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        swap = list(zip(shas, (BASE, HEAD))) if shas else []
        self.fetches = []  # the git fetches, each a network round trip

        def run(argv, **kwargs):
            if argv[:1] == ["git"] and "--git-dir" in argv:
                self.fetches += [argv] if "fetch" in argv else []
                return REAL_RUN(argv, **kwargs) if host else subprocess.CompletedProcess(argv, 1, b"", b"no git")
            for real, fake in swap:
                argv = [a.replace(real, fake) for a in argv]
            done = gh.run(argv, **kwargs)
            out = done.stdout
            for real, fake in swap:
                out = out.replace(fake.encode(), real.encode()) if isinstance(out, bytes) else out.replace(fake, real)
            return subprocess.CompletedProcess(argv, done.returncode, out, done.stderr)
        out = StringIO()
        with mock.patch.object(self.b.subprocess, "run", run), mock.patch.object(self.b, "GIT_HOST", host or "none"), \
                mock.patch.dict(self.b.os.environ, {"CLAUDE_CODE_REMOTE": "false"}), redirect_stdout(out), redirect_stderr(out):
            code = self.b.main(argv)
        return code, out.getvalue()

    @staticmethod
    def rest(gh):
        return [argv[-1] for argv in gh.calls if argv[:2] == ["gh", "api"] and argv[2] != "graphql"]

    @staticmethod
    def split(files, commits, hard=False):
        """(base, per, head): `files` docs split over `commits` commits, and the tree they add up to. hard: the first
        commit also adds src/run.py. Both `pr` and `memory_pr` build from this, so they run on the same input."""
        base = core_tree()
        per = [{f"docs/c{c}/f{i}.md": b"x\n" for i in range(files) if i % commits == c} for c in range(commits)]
        if hard:
            per[0]["src/run.py"] = b"x\n"
        return base, per, dict(base, **{rel: data for tree in per for rel, data in tree.items()})

    @staticmethod
    def compare_after(listed, per):
        """The REST compare response from the first commit to HEAD: the commits after it and the files they add."""
        return {"status": "ahead", "total_commits": len(listed) - 1, "commits": [{"sha": sha} for sha in listed[1:]],
                "files": [{"filename": rel} for tree in per[1:] for rel in sorted(tree)]}

    def pr(self, files, commits, after_first=False, hard=False):
        """(gh, shas, host): an easy PR whose head adds `files` docs over `commits` commits, and its origin.
        REST lists the origin's commits, the head as HEAD. after_first: the report names the first commit, so the
        commits after it must be docs only. hard: the first commit adds src/run.py and the report is a hard one on the
        first commit; the commits carry a model trailer."""
        base, per, head = self.split(files, commits, hard)
        # Building the origin's commits is the slow part, and a run only reads it: one origin per shape, fresh caches per run.
        key = (files, commits, hard)
        if key in self.origins:
            for cache in (self.b.GIT_TREES, self.b.GIT_DIRS, self.b.GIT_SIZES):
                cache.clear()
        else:
            self.origins[key] = self.origin(base, per), self.listed
        shas, self.listed = self.origins[key]
        listed = self.listed[:-1] + [HEAD]
        reviewed = listed[0] if after_first or hard else HEAD
        body = (REPORT.format(head=reviewed, grade="쉬움", left="없음") if not hard else
                DOC_BODY + "\n## Review\n\n" + ReviewReportTests.HARD.format(head=reviewed) + "\n🤖 footer\n")
        gh = EnqueueGitHub(base, head, body=body)
        gh.commits = {sha: sorted(tree) for sha, tree in zip(listed, per)}
        if hard:
            plain = gh.pr_commits
            gh.pr_commits = lambda: [dict(c, commit=dict(c["commit"], message=CrossReviewTests.CLAUDE)) for c in plain()]
        if reviewed != HEAD:
            gh.extra[f"repos/o/r/compare/{reviewed}...{HEAD}"] = self.compare_after(listed, per)
        return gh, shas[:2], shas[2]

    def memory_pr(self, files, commits, after_first=False):
        """(gh, io, reviewed): an easy PR in memory (MemoryReads) with `files` docs over `commits` commits."""
        base, per, head = self.split(files, commits)
        listed = [f"{i:040x}" for i in range(1, commits)] + [HEAD]
        reviewed = listed[0] if after_first else HEAD
        body = REPORT.format(head=reviewed, grade="쉬움", left="없음")
        gh = EnqueueGitHub(base, head, body=body)
        gh.commits = {sha: sorted(tree) for sha, tree in zip(listed, per)}
        pr = gh.answer("repos/o/r/pulls/7")
        paths = {rel for tree in per for rel in tree}
        rest = {"repos/o/r/pulls/7": pr,
                f"repos/o/r/compare/{BASE}...{HEAD}": {"commits": gh.pr_commits(), "total_commits": len(listed)}}
        if after_first:
            rest[f"repos/o/r/compare/{reviewed}...{HEAD}"] = self.compare_after(listed, per)
        log = {sha: ([parent], [{"filename": rel} for rel in sorted(tree)])
               for parent, sha, tree in zip([BASE] + listed[:-1], listed, per)}
        base_tree = {rel: ("100644", "0" * 40) for rel in base}
        head_tree = {rel: ("100644", "0" * 40) for rel in head}
        mem_files = {(BASE, rel): data for rel, data in base.items()}
        mem_files.update({(HEAD, rel): data for rel, data in head.items()})
        io = MemoryReads(rest=rest, git=(paths, set(paths), len(listed)),
                         trees={BASE: base_tree, HEAD: head_tree}, files=mem_files, log=log)
        return gh, io, reviewed

    def test_preflight_rest_calls_do_not_grow_with_commits_or_files(self):
        counts = {}
        for files, commits in ((3, 1), (400, 40)):
            gh, shas, host = self.pr(files, commits)
            code, out = self.run_main(gh, ["review-preflight", PR_URL, "--json"], shas, host)
            self.assertEqual(code, 0, out)
            report = json.loads(out)
            self.assertEqual(report["grade"], "문서", out)
            calls = self.rest(gh)
            self.assertFalse([c for c in calls if any(part in c for part in ("/contents/", "/commits", "/files"))], calls)
            counts[files] = len(calls), len(self.fetches)
        self.assertEqual(counts[3], counts[400], counts)
        self.assertEqual(counts[400][0], 3)  # the PR, read before and after, and the head's blob sizes

    def test_many_files_come_in_one_blob_fetch(self):
        files = {f"src/f{i}.txt": f"{i}\n".encode() for i in range(300)}
        base, head, host = self.origin(core_tree(), [files])
        gh = EnqueueGitHub(core_tree(), core_tree())
        from unittest import mock

        def run(argv, **kwargs):
            if argv[:1] == ["git"]:
                self.fetches += [argv] if "fetch" in argv else []
                return REAL_RUN(argv, **kwargs)
            return gh.run(argv, **kwargs)
        self.fetches = []
        with mock.patch.object(self.b.subprocess, "run", run), mock.patch.object(self.b, "GIT_HOST", host):
            self.b.git_files("o/r", head, set(files))
            for rel, data in files.items():
                self.assertEqual(self.b.contents("o/r", rel, head), data)
            self.assertIsNone(self.b.contents("o/r", "missing.txt", head))
        self.assertEqual(len(self.fetches), 2, self.fetches)  # the tree, then every blob at once
        self.assertEqual(gh.calls, [])

    def test_git_and_rest_grade_alike(self):
        changes = {"docs/a.md": b"a\n", "src/run.py": b"x\n", "AGENTS.md": core_tree()["AGENTS.md"] + b"\n- x\n"}
        base = core_tree()
        shas = self.origin(base, [dict(changes, **{"docs/link.md": "a.md"})])
        gh = EnqueueGitHub(base, dict(base, **changes, **{"docs/link.md": b"a\n"}))  # REST follows the link
        gh.modes["docs/link.md"] = "120000"
        code, out = self.run_main(gh, ["review-preflight", PR_URL, "--json"], shas[:2], shas[2])
        self.assertEqual(code, 0, out)
        via_git = json.loads(out)
        self.assertFalse([c for c in self.rest(gh) if "/contents/" in c])
        gh = EnqueueGitHub(base, dict(base, **changes, **{"docs/link.md": b"a\n"}))
        gh.modes["docs/link.md"] = "120000"
        code, out = self.run_main(gh, ["review-preflight", PR_URL, "--json"])  # git fails: REST as before
        self.assertEqual(code, 0, out)
        via_rest = json.loads(out.splitlines()[-1])
        self.assertTrue([c for c in self.rest(gh) if "/contents/" in c])
        for key in ("grade", "reasons", "env_file_hits", "review_tier"):
            self.assertEqual(via_git[key], via_rest[key], key)
        self.assertIn("symlink·submodule: docs/link.md", via_git["reasons"])

    def test_dependabot_exception_needs_the_whole_rest_file_list(self):
        """git sees every path, but the exception reads patches from REST, which lists at most 3000 files."""
        from unittest import mock
        core = core_tree()
        patch = '@@ -1,1 +1,1 @@\n-  "version": "1.2.3"\n+  "version": "1.2.4"\n'

        def grade(count, listed):
            paths = {f"p{i}/package-lock.json" for i in range(count)}
            files = [{"filename": p, "status": "modified", "patch": patch} for p in sorted(paths)][:listed]
            gh = FakeGitHub(core, core, author=BOT)
            pr = gh.answer("repos/o/r/pulls/7")
            tree = {rel: ("100644", "0" * 40) for rel in set(core) | paths}
            mem_files = {(ref, rel): data for ref in (BASE, HEAD) for rel, data in core.items()}
            io = MemoryReads(rest={"repos/o/r/pulls/7": pr}, lists={"repos/o/r/pulls/7/files": files},
                             git=(paths, set(paths), 1), trees={BASE: tree, HEAD: tree}, files=mem_files)
            with mock.patch.object(self.b, "PR_READS", io):
                code, out = self.run_main(gh, ["review-preflight", PR_URL, "--json"])
            self.assertEqual(code, 0, out)
            return json.loads(out)["grade"]
        self.assertEqual(grade(2, 2), "쉬움")  # the whole list: the exception as before
        self.assertEqual(grade(2, 1), "어려움")  # a path git sees is missing from the list
        self.assertEqual(grade(3001, 3000), "어려움")  # REST cut the list at 3000

    def test_a_head_blob_over_the_read_limit_is_never_fetched(self):
        """git cannot tell a blob's size before it has it: REST's tree tells it, and the blob stays on the server.
        Grading ends as over REST: a file it never reads changes nothing, and reading one fails the same way."""
        base = core_tree()
        big = b"x" * (self.b.MAX_READ + 1)
        argv = ["review-preflight", PR_URL, "--json"]
        for changes, read in (({".baseline/baseline.json": base[".baseline/baseline.json"] + b"\n", ".github/big.txt": big}, False),
                              ({"REVIEW.md": big}, True)):
            shas = self.origin(base, [changes])
            code, out = self.run_main(EnqueueGitHub(base, dict(base, **changes)), argv, shas[:2], shas[2])
            here = REAL_RUN(["git", "--git-dir", self.b.GIT_DIRS[shas[2], "o/r"], "cat-file", "-e", blob(big)["sha"]],
                            capture_output=True, env=dict(os.environ, GIT_NO_LAZY_FETCH="1"))
            self.assertNotEqual(here.returncode, 0, "the big blob was fetched")
            rest_code, rest_out = self.run_main(EnqueueGitHub(base, dict(base, **changes)), argv)  # git fails: REST
            self.assertEqual(code, rest_code, (out, rest_out))
            if read:
                self.assertEqual(code, 2, out)
                self.assertIn(f"REVIEW.md: {self.b.MAX_READ}바이트를 넘는다", out)
                self.assertIn(f"{self.b.MAX_READ}바이트를 넘는다", rest_out)
            else:
                via_git, via_rest = json.loads(out.splitlines()[-1]), json.loads(rest_out.splitlines()[-1])
                self.assertEqual((via_git["grade"], via_git["reasons"]), (via_rest["grade"], via_rest["reasons"]))

    def test_contents_refuses_a_big_blob_outside_the_fetched_paths_without_fetching_it(self):
        """contents() of a path git_files did not fetch would fetch the blob on its own (a partial clone does)."""
        from unittest import mock
        big = b"x" * (self.b.MAX_READ + 1)
        files = {"docs/a.md": b"a\n", "src/big.bin": big}
        _, head, host = self.origin(core_tree(), [files])
        gh = FakeGitHub(core_tree(), core_tree())
        gh.extra[f"repos/o/r/git/trees/{head}"] = {"truncated": False, "tree": [
            dict(blob(data), path=rel, mode="100644") for rel, data in dict(core_tree(), **files).items()]}

        def run(argv, **kwargs):
            return REAL_RUN(argv, **kwargs) if argv[:1] == ["git"] else gh.run(argv, **kwargs)
        with mock.patch.object(self.b.subprocess, "run", run), mock.patch.object(self.b, "GIT_HOST", host):
            self.b.git_files("o/r", head, {"docs/a.md"}, limit=True)
            self.assertEqual(self.b.contents("o/r", "docs/a.md", head), b"a\n")
            with self.assertRaisesRegex(OSError, f"src/big.bin: {self.b.MAX_READ}바이트를 넘는다"):
                self.b.contents("o/r", "src/big.bin", head)
        here = REAL_RUN(["git", "--git-dir", self.b.GIT_DIRS[host, "o/r"], "cat-file", "-e", blob(big)["sha"]],
                        capture_output=True, env=dict(os.environ, GIT_NO_LAZY_FETCH="1"))
        self.assertNotEqual(here.returncode, 0, "the big blob was fetched")
        self.assertFalse([c for c in gh.calls if "/contents/" in c[-1]], gh.calls)

    def test_contents_falls_back_if_git_cannot_read_a_cached_blob(self):
        from unittest import mock
        self.b.GIT_TREES["o/r", HEAD] = ("bare", {"docs/a.md": ("100644", "a" * 40)})
        with mock.patch.object(self.b, "bare_git", side_effect=OSError("git timed out")), \
                mock.patch.object(self.b, "gh_api", return_value=b"from REST") as rest:
            self.assertEqual(self.b.contents("o/r", "docs/a.md", HEAD), b"from REST")
        rest.assert_called_once_with(f"repos/o/r/contents/docs/a.md?ref={HEAD}", raw=True)

    def test_contents_checks_the_containing_tree_when_the_recursive_size_is_unavailable(self):
        from unittest import mock
        data = b"notes\n"
        base = core_tree()
        for truncated in (True, False):
            with self.subTest(truncated=truncated):
                _, head, host = self.origin(base, [{"docs/a.md": data}])
                directory = REAL_RUN(["git", "--git-dir", str(Path(host) / "o/r.git"),
                                      "rev-parse", f"{head}:docs"], check=True, capture_output=True).stdout.decode().strip()
                gh = FakeGitHub(base, base)
                recursive = f"repos/o/r/git/trees/{head}?recursive=1"
                subtree = f"repos/o/r/git/trees/{directory}"
                if truncated:
                    gh.extra[f"repos/o/r/git/trees/{head}"] = {"truncated": True, "tree": []}
                gh.extra[subtree] = {"truncated": False, "tree": [dict(blob(data), path="a.md", mode="100644")]}

                def run(argv, **kwargs):
                    return REAL_RUN(argv, **kwargs) if argv[:1] == ["git"] else gh.run(argv, **kwargs)

                with mock.patch.object(self.b.subprocess, "run", run), mock.patch.object(self.b, "GIT_HOST", host):
                    self.b.git_files("o/r", head, {"docs/a.md"}, limit=True)
                    self.assertEqual(self.b.contents("o/r", "docs/a.md", head), data)
                self.assertEqual(self.rest(gh), [recursive, subtree])

    def test_contents_rejects_an_oversize_git_blob_before_reading_it(self):
        from unittest import mock
        self.b.GIT_TREES["o/r", HEAD] = ("bare", {"docs/a.md": ("100644", "a" * 40)})
        size = subprocess.CompletedProcess([], 0, str(self.b.MAX_READ + 1).encode(), b"")
        with mock.patch.object(self.b, "bare_git", return_value=size) as git, mock.patch.object(self.b, "gh_api") as rest:
            with self.assertRaisesRegex(OSError, str(self.b.MAX_READ)):
                self.b.contents("o/r", "docs/a.md", HEAD)
        git.assert_called_once_with("bare", "cat-file", "-s", "a" * 40, repo="o/r")
        rest.assert_not_called()

    def test_a_env_file_renamed_inside_the_pr_is_still_caught_over_git(self):
        base = core_tree()
        shas = self.origin(base, [{"app/.env": b"K=1\n"}, {"app/.env": None, "app/notes.txt": b"K=1\n"}])
        gh = EnqueueGitHub(base, dict(base, **{"app/notes.txt": b"K=1\n"}))
        code, out = self.run_main(gh, ["review-preflight", PR_URL, "--json"], shas[:2], shas[2])
        self.assertEqual(code, 1, out)
        self.assertEqual(json.loads(out)["env_file_hits"], ["app/.env"])
        self.assertFalse([c for c in self.rest(gh) if "/commits/" in c])

    def test_review_status_and_enqueue_rest_calls_do_not_grow(self):
        """GitHub lists a PR's commits 100 a page, so 150 and 249 commits must cost what one does. after_first: the
        commits after the reviewed head are checked for docs only, one by one (2 commits: one after it)."""
        from unittest import mock
        per_commit = re.compile(r"repos/o/r/commits/[0-9a-f]{40}$")
        # Read past an empty tip and across two nonempty commits in the real git log.
        for argv in (["review-status", PR_URL], ["enqueue", PR_URL]):
            gh, shas, host = self.pr(3, 4, after_first=True)
            code, out = self.run_main(gh, argv + [shas[1]] if argv[0] == "enqueue" else argv, shas, host)
            self.assertEqual(code, 0, out)
            calls = self.rest(gh)
            self.assertFalse([c for c in calls if "/pulls/7/commits" in c or "/files" in c
                              or per_commit.fullmatch(c.split("?")[0])], calls)
        # Scaling check over MemoryReads seam (1/2, 150, 249 commits).
        for argv in (["review-status", PR_URL], ["enqueue", PR_URL]):
            for after_first, sizes in ((False, (1, 150, 249)), (True, (2, 150, 249))):
                counts = {}
                for commits in sizes:
                    gh, io, reviewed = self.memory_pr(100, commits, after_first)
                    with mock.patch.object(self.b, "PR_READS", io):
                        code, out = self.run_main(gh, argv + [HEAD] if argv[0] == "enqueue" else argv)
                    self.assertEqual(code, 0, out)
                    io_rest = [(key[1], n) for key, n in io.calls.items()
                               if isinstance(key, tuple) and key[0] in ("get", "pages")]
                    rest_calls = self.rest(gh) + [p for p, _ in io_rest]
                    self.assertFalse([c for c in rest_calls if "/pulls/7/commits" in c or "/files" in c
                                      or per_commit.fullmatch(c.split("?")[0])], rest_calls)
                    self.assertEqual(io.calls["changes"], 1)
                    if after_first:
                        self.assertEqual(io.calls["log", reviewed], 1)
                    counts[commits] = len(self.rest(gh)) + sum(n for _, n in io_rest)
                self.assertEqual(len(set(counts.values())), 1, (argv[0], after_first, counts))

    def test_commits_falls_back_to_pages_when_compare_does_not_return_the_list(self):
        persisted = [{"sha": HEAD}]
        for response in (None, {"commits": [], "total_commits": 0}, {"commits": [], "total_commits": 1},
                         ValueError("invalid JSON")):
            with self.subTest(response=response):
                io = MemoryReads(git=({"a"}, {"a"}, 1), rest={PRSnapshotTests.COMPARE: response},
                                 lists={"repos/o/r/pulls/7/commits": persisted})
                snap = self.b.PRSnapshot("o/r", "7", PRSnapshotTests.PR, io)
                snap.changes()
                self.assertEqual(snap.commits(), persisted)
                self.assertEqual(io.calls["pages", "repos/o/r/pulls/7/commits"], 1)

    def test_no_command_repeats_a_call(self):
        """pulls/7 alone is read again on purpose: a push during the run must not go unseen. The commands that act on
        hard PRs only run on a hard PR, to the end: each posts or writes."""
        import io
        from collections import Counter
        from unittest import mock
        for host in (True, False):  # over git, and over REST when git fails
            for argv in (["review-preflight", PR_URL, "--json"], ["review-status", PR_URL], ["enqueue", PR_URL],
                         ["cross-review", PR_URL, "--app", "codex", "--why", "x"], ["bot-review", PR_URL],
                         ["review-report", PR_URL, "--file", "-"], ["review-report", PR_URL, "--exception"]):
                hard = argv[0] in ("cross-review", "bot-review") or "--exception" in argv
                gh, shas, origin = self.pr(5, 2, hard=hard)
                gh.extra["user"] = {"login": "owner"}
                if argv[0] == "enqueue":
                    argv = argv + [shas[1] if host else HEAD]
                if "--exception" in argv:
                    argv = argv + [f"{(shas[1] if host else HEAD)[:7]}=x"]
                report = ReviewReportTests.SECTION.format(head=shas[1] if host else HEAD, left="없음").replace("1/1", "5/5")
                with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(report.encode()), encoding="utf-8")):
                    code, out = self.run_main(gh, argv, shas if host else None, origin if host else None)
                self.assertEqual(code, 0, (argv, out))
                if hard:  # it got to the end: the comment or the body went out
                    self.assertTrue(gh.writes, argv)
                calls = [" ".join(argv[2:]) for argv in gh.calls if argv[:2] == ["gh", "api"]]  # GraphQL too
                twice = [c for c, n in Counter(calls).items() if n > 1 and c != "-H Accept: application/vnd.github+json repos/o/r/pulls/7"]
                self.assertEqual(twice, [], (argv[0], host))

    def test_enqueue_refuses_a_head_mismatch_a_fork_or_a_hard_body_before_grading(self):
        for kwargs, sha, reason in (({"grade": None}, "d" * 40, "head가"), ({"fork": True}, HEAD, "fork PR이다"),
                                    ({"grade": "어려움"}, HEAD, "어려움 등급이다")):
            tree = core_tree()
            grade = kwargs.pop("grade", "쉬움")
            body = REPORT.format(head=HEAD, grade=grade, left="없음") if grade else DOC_BODY
            gh = EnqueueGitHub(tree, dict(tree, **{"docs/a.md": b"a\n"}), body=body, **kwargs)
            code, out = self.run_main(gh, ["enqueue", PR_URL, sha])
            self.assertEqual(code, 1, out)
            self.assertIn(reason, out)
            self.assertEqual(self.rest(gh), ["repos/o/r/pulls/7"], reason)  # no grading, no other read


class MemoryReads:
    """PRReads in memory: rest maps a path to its answer (an exception is raised), lists a paged path to its items,
    git is git_changes' answer, trees and files hold what git read. calls counts each read."""

    def __init__(self, rest=None, lists=None, git=None, trees=None, files=None, log=None):
        from collections import Counter
        self.rest, self.lists, self.git = dict(rest or {}), dict(lists or {}), git
        self.trees, self.files, self.logs = trees or {}, files or {}, log or {}
        self.calls = Counter()

    def get(self, path):
        self.calls["get", path] += 1
        answer = self.rest[path]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def pages(self, path, *args):
        self.calls["pages", path] += 1
        return self.lists[path]

    def changes(self, repo, base, head):
        self.calls["changes"] += 1
        return self.git

    def fetch(self, repo, sha, paths, limit=False):
        self.calls["fetch", sha] += 1

    def tree(self, repo, sha):
        return self.trees.get(sha)

    def file(self, repo, rel, ref):
        self.calls["file", ref, rel] += 1
        return self.files.get((ref, rel))

    def log(self, repo, base, head):
        self.calls["log", base] += 1
        return self.logs


class PRSnapshotTests(unittest.TestCase):
    """The snapshot reads each thing once, on first ask, through the reads it is given."""
    PR = {"head": {"sha": HEAD, "ref": "f", "repo": {"full_name": "o/r"}},
          "base": {"sha": BASE, "ref": "main", "repo": {"full_name": "o/r"}}, "user": {"login": "owner"}}
    COMPARE = f"repos/o/r/compare/{BASE}...{HEAD}"

    def snap(self, **reads):
        import baseline as b
        io = MemoryReads(**reads)
        return b.PRSnapshot("o/r", "7", self.PR, io), io

    def test_commits_compare_once_then_kept(self):
        commits = [{"sha": HEAD}]
        snap, io = self.snap(git=({"a"}, {"a"}, 1), rest={self.COMPARE: {"commits": commits, "total_commits": 1}})
        snap.changes()
        self.assertEqual(snap.commits(), commits)
        self.assertEqual(snap.commits(), commits)
        self.assertEqual(io.calls["get", self.COMPARE], 1)
        self.assertNotIn(("pages", "repos/o/r/pulls/7/commits"), io.calls)

    def test_commits_page_when_compare_disagrees_with_git(self):
        listed = [{"sha": "d" * 40}, {"sha": HEAD}]
        snap, io = self.snap(git=({"a"}, {"a"}, 2), lists={"repos/o/r/pulls/7/commits": listed},
                             rest={self.COMPARE: {"commits": listed[1:], "total_commits": 1}})
        snap.changes()
        self.assertEqual(snap.commits(), listed)
        self.assertEqual(io.calls["pages", "repos/o/r/pulls/7/commits"], 1)

    def test_rest_path_keeps_the_commit_list_and_files(self):
        commit = f"repos/o/r/commits/{HEAD}"
        snap, io = self.snap(lists={"repos/o/r/pulls/7/files": [{"filename": "docs/a.md"}],
                                    "repos/o/r/pulls/7/commits": [{"sha": HEAD}]},
                             rest={f"{commit}?per_page=100&page=1": {"parents": [{"sha": BASE}],
                                                                     "files": [{"filename": "app/.env"}]}})
        self.assertEqual(snap.changes(), ({"docs/a.md"}, {"docs/a.md", "app/.env"}))
        self.assertEqual((snap.commits(), snap.files()), ([{"sha": HEAD}], [{"filename": "docs/a.md"}]))
        self.assertEqual(snap.commit(HEAD, BASE), ([{"sha": BASE}], [{"filename": "app/.env"}]))
        self.assertFalse(snap.over_git)
        self.assertEqual(sum(io.calls.values()), 4)  # changes, files, commits, the one commit: no compare, no log

    def test_git_count_at_the_limit_refuses(self):
        snap, _ = self.snap(git=(set(), set(), 250))
        with self.assertRaisesRegex(OSError, "커밋 250개"):
            snap.changes()

    def test_read_is_kept(self):
        snap, io = self.snap(files={(BASE, "REVIEW.md"): b"x"})
        self.assertEqual([snap.read(BASE, "REVIEW.md"), snap.read(BASE, "REVIEW.md")], [b"x", b"x"])
        self.assertEqual(io.calls["file", BASE, "REVIEW.md"], 1)

    def test_compare_reads_once_and_never_for_head(self):
        reported = "d" * 40
        path = f"repos/o/r/compare/{reported}...{HEAD}"
        own = {"status": "ahead", "commits": [{"sha": HEAD}], "total_commits": 1}
        snap, io = self.snap(rest={path: {"status": "ahead", "commits": [{"sha": "e" * 40}, {"sha": HEAD}], "total_commits": 2},
                                   f"repos/o/r/compare/{BASE}...{HEAD}": own})
        self.assertEqual(snap.compare(HEAD)[0], None)
        self.assertEqual(snap.compare("short")[0], None)
        # e…: a commit the base branch already has (it came in by a merge), so not the PR's own
        self.assertEqual([snap.compare(reported), snap.compare(reported)], [([HEAD], None)] * 2)
        self.assertEqual(sum(io.calls.values()), 2)

    def test_compare_fails_closed_when_the_pr_s_own_commits_cannot_be_told(self):
        reported = "d" * 40
        later = {f"repos/o/r/compare/{reported}...{HEAD}": {"status": "ahead", "commits": [{"sha": HEAD}], "total_commits": 1}}
        many = [{"sha": f"{i:040x}"} for i in range(250)]  # REST stops at 250: HEAD may be among the commits not listed
        snap, _ = self.snap(rest=dict(later, **{self.COMPARE: {"status": "ahead", "commits": many, "total_commits": 251}}),
                            lists={"repos/o/r/pulls/7/commits": many})
        commits, why = snap.compare(reported)
        self.assertEqual(commits, None)
        self.assertIn("250개", why)
        snap, _ = self.snap(rest=dict(later, **{self.COMPARE: {"status": "ahead", "commits": [{"sha": "e" * 40}], "total_commits": 1}}))
        self.assertEqual(snap.compare(reported), (None, "리뷰한 head 뒤 커밋 가운데 PR 자신의 커밋이 없다"))

    def test_moved_reads_again_and_keeps_head(self):
        pushed = dict(self.PR, head=dict(self.PR["head"], sha="e" * 40))
        snap, io = self.snap(rest={"repos/o/r/pulls/7": self.PR})
        self.assertFalse(snap.moved())
        io.rest["repos/o/r/pulls/7"] = pushed
        self.assertTrue(snap.moved())
        self.assertEqual((snap.head, snap.pr), (HEAD, pushed))

    def test_moved_head_only_ignores_a_base_move(self):
        rebased = dict(self.PR, base=dict(self.PR["base"], sha="e" * 40))
        pushed = dict(self.PR, head=dict(self.PR["head"], sha="e" * 40))
        snap, io = self.snap(rest={"repos/o/r/pulls/7": rebased})
        self.assertFalse(snap.moved(head_only=True))
        self.assertTrue(snap.moved())
        io.rest["repos/o/r/pulls/7"] = pushed
        self.assertTrue(snap.moved(head_only=True))
        self.assertEqual(io.calls["get", "repos/o/r/pulls/7"], 3)

    def test_linked_rest_read_is_kept(self):
        trees = {f"repos/o/r/git/trees/{sha}?recursive=1": {"tree": [{"path": "l", "mode": "120000"}]}
                 for sha in (BASE, HEAD)}
        snap, io = self.snap(rest=trees)
        self.assertEqual([snap.linked(), snap.linked()], [{"l"}, {"l"}])
        self.assertEqual(sum(io.calls.values()), 2)

    def test_commit_rest_read_is_kept(self):
        sha = "d" * 40
        snap, io = self.snap(rest={f"repos/o/r/commits/{sha}?per_page=100&page=1": {
            "parents": [{"sha": BASE}], "files": [{"filename": "a"}]}})
        self.assertEqual([snap.commit(sha, BASE), snap.commit(sha, BASE)], [([{"sha": BASE}], [{"filename": "a"}])] * 2)
        self.assertEqual(sum(io.calls.values()), 2)  # one log, one commit read


class CrossReviewTests(unittest.TestCase):
    CLAUDE = "x\n\nCo-Authored-By: Claude Opus <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/s"
    CODEX = "x\n\nCo-authored-by: Codex <codex@openai.com>"
    GEMINI = "x\n\nCo-authored-by: Gemini 3 Pro <g@x.y>"
    GROK = "x\n\nCo-authored-by: Grok 4.1 <bot@x.ai>"

    def gh(self, changes=None, messages=(CLAUDE,), bot_author=False, author="owner"):
        tree = core_tree()
        gh = EnqueueGitHub(tree, dict(tree, **(changes or {".mcp.json": b"{}\n"})), author=author)
        gh.extra["user"] = {"login": "owner"}
        who = {"login": "app[bot]", "type": "Bot"} if bot_author else {"login": "owner"}
        commits = [{"sha": "e" * 39 + str(i), "author": who,
                    "commit": {"message": m, "author": {"name": "Min", "email": "min@example.com"},
                               "committer": {"date": "2026-01-01T00:00:00Z"}}} for i, m in enumerate(messages[:-1])]
        commits.append({"sha": HEAD, "author": who, "commit": {
            "message": messages[-1], "author": {"name": "Min", "email": "min@example.com"},
            "committer": {"date": "2026-01-01T00:30:00Z"}}})  # the head commit is the last message's
        gh.pr_commits = lambda: commits
        gh.commits.update({c["sha"]: [] for c in commits[:-1]})  # preflight reads each commit's files
        return gh

    def run_cmd(self, gh, *argv):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        out = StringIO()
        with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": "false"}), \
                redirect_stdout(out), redirect_stderr(out):
            code = b.main([argv[0], PR_URL, *argv[1:]])
        return code, out.getvalue()

    @staticmethod
    def ago(minutes):
        from datetime import datetime, timedelta, timezone
        return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def cross(self, gh, app="codex", *extra):
        return self.run_cmd(gh, "cross-review", "--app", app, "--why", "Claude가 구현해 OpenAI로 본다", *extra)

    def posts(self, gh):
        return [w for w in gh.writes if w[:2] == ("POST", "repos/o/r/issues/7/comments")]

    def test_refuses_a_pr_that_is_not_hard(self):
        gh = self.gh(changes={"assets/app.png.import": b"x\n"})
        code, out = self.cross(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("쉬움 등급이다", out)
        self.assertEqual(self.posts(gh), [])

    def test_bot_review_asks_the_bot_once_per_hard_pr(self):
        gh = self.gh(changes={"assets/app.png.import": b"x\n"})
        code, out = self.run_cmd(gh, "bot-review")
        self.assertEqual((code, self.posts(gh)), (1, []), out)
        self.assertIn("쉬움 등급이다", out)
        gh = self.gh()
        gh.extra["repos/o/r/issues/7/comments"] = [{"id": 3, "body": "@coderabbitai review", "author_association": "NONE"}]
        code, out = self.run_cmd(gh, "bot-review")  # an outsider's line does not count
        self.assertEqual(code, 0, out)
        self.assertEqual([sent for _, _, sent in self.posts(gh)], [{"body": "@coderabbitai review"}])
        gh.extra["repos/o/r/issues/7/comments"][-1]["author_association"] = "OWNER"
        code, out = self.run_cmd(gh, "bot-review")  # round 2 or a later head: not again
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)
        self.assertIn("이미 요청이 있다(댓글 101)", out)
        gh = self.gh()
        gh.checks.append({"id": 2, "name": "CodeRabbit", "status": "completed", "conclusion": "success"})
        code, out = self.run_cmd(gh, "bot-review")  # a checkbox request leaves only the bot's check
        self.assertEqual((code, self.posts(gh)), (0, []), out)
        self.assertIn("이미 돌았다", out)

    def test_posts_one_trigger_with_the_marker_for_another_family(self):
        gh = self.gh()
        code, out = self.cross(gh)
        self.assertEqual(code, 0, out)
        (_, _, sent), = self.posts(gh)
        body = sent["body"]
        first, blank, marker = body.split("\n")
        self.assertEqual((first, blank), ("@codex review", ""))
        self.assertEqual(marker, f'<!-- baseline:cross-review head={HEAD} app=codex effort=- implementers=anthropic '
                                 'why="Claude가 구현해 OpenAI로 본다" -->')
        import baseline as b
        self.assertEqual(b.cross_reviews_on(HEAD, [{"id": 1, "body": body, "author_association": "MEMBER"}], []),
                         {"codex": "표시 댓글 1"})
        for association in ("NONE", "CONTRIBUTOR", None):  # only the trusted associations /enqueue accepts
            self.assertEqual(b.cross_reviews_on(HEAD, [{"id": 1, "body": body, "author_association": association}], []), {})

    def test_codex_comment_state_counts_as_heard(self):
        import baseline as b
        bot = "chatgpt-codex-connector[bot]"
        def state(sha, status="completed"):
            return ('<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","has_any_findings":false,'
                    '"status":"%s"},"security_review":{}} -->' % (sha, status))
        ok = {"id": 7, "body": state(HEAD), "user": {"login": bot}}
        self.assertEqual(b.cross_reviews_on(HEAD, [ok], []), {"codex": "댓글 7"})
        for bad in ({**ok, "user": {"login": "someone"}}, {**ok, "body": state(HEAD[:10])},
                    {**ok, "body": state("0" * 40)}, {**ok, "body": state(HEAD, "running")},
                    {**ok, "body": '<!-- codex-review-state:v1 {"code_review":"x"} -->'}):
            self.assertEqual(b.cross_reviews_on(HEAD, [bad], []), {})

    def test_dry_run_prints_without_posting(self):
        gh = self.gh()
        code, out = self.cross(gh, "codex", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("@codex review\n\n<!-- baseline:cross-review", out)
        self.assertEqual(self.posts(gh), [])
        for why in ("a -- b", "a > b"):  # either would break the marker comment
            code, out = self.run_cmd(gh, "cross-review", "--app", "gemini", "--why", why, "--dry-run")
            self.assertEqual(code, 2, out)
            self.assertNotIn("baseline:cross-review", out)

    def test_refuses_the_implementers_family(self):
        gh = self.gh(messages=("x\n\nCo-authored-by: Codex <codex@openai.com>",))
        code, out = self.cross(gh)
        self.assertEqual(code, 1, out)
        self.assertIn("구현자 패밀리(openai)", out)
        for app, want in (("claude", 0), ("gemini", 1), ("cursor", 1)):  # the others are behind claude in priority
            code, out = self.cross(self.gh(messages=(self.CODEX,)), app, "--dry-run")
            self.assertEqual(code, want, out)

    def test_cross_review_uses_the_implementation_commits_to_pick_an_app(self):
        gh = self.reviewed_by("Claude Opus 5.5", messages=(self.CLAUDE, self.CODEX, self.CLAUDE))
        code, out = self.cross(gh, "codex", "--dry-run")
        self.assertEqual(code, 1, out)
        self.assertIn("구현자 패밀리(anthropic, openai)", out)

        gh.body = gh.body.replace("고친 것: 없음", f"고친 것: 리뷰 수정\n리뷰어 수정 커밋: {'e' * 39}1")
        code, out = self.cross(gh, "codex", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("implementers=anthropic ", out)

    def test_an_unknown_implementer_family_posts_nothing(self):
        for kwargs in ({"messages": ("x",), "bot_author": True},
                       {"messages": ("x\n\nCo-authored-by: Cursor Agent <cursoragent@cursor.com>",)}):
            gh = self.gh(**kwargs)
            code, out = self.cross(gh)
            self.assertEqual(code, 1, out)
            self.assertIn("구현자 패밀리를 알 수 없다", out)
            self.assertEqual(self.posts(gh), [])
        code, out = self.cross(self.gh(messages=("x\n\nCo-authored-by: Cursor Agent <cursoragent@cursor.com>\nModel: x\n"
                                                 "Generated-By: Cursor (Gemini 3 Pro)",)), "claude", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("implementers=google", out)
        for message in ("x", "x\n\nCo-authored-by: Grok Build <bot@x.ai>", "x\n\nCo-authored-by: Claude Dupont <c@anthropic.com>"):
            gh = self.gh(messages=(message,))  # no model name in any trailer: unknown unless a person wrote every commit
            code, out = self.cross(gh, "codex", "--dry-run")
            self.assertEqual(code, 1, out)
            self.assertIn("구현자 패밀리를 알 수 없다", out)
        code, out = self.cross(self.gh(messages=("x",)), "claude", "--implementer", "human", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("implementers=human ", out)
        code, out = self.cross(self.gh(), "gemini", "--implementer", "human", "--dry-run")
        self.assertEqual(code, 1, out)
        self.assertIn("--implementer human을 받지 않는다", out)
        # one commit names a model and one has none (an agent that adds no trailer, or only "Claude <...>"):
        # the unsigned one is unknown, so neither codex nor Bugbot passes on the signed family alone
        mixed = ("x\n\nCo-authored-by: Gemini 3 Pro <g@x.y>", "y\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        for app in ("codex", "cursor"):
            code, out = self.cross(self.gh(messages=mixed), app, "--dry-run")
            self.assertEqual(code, 1, out)
            self.assertIn("구현자 패밀리를 알 수 없다(커밋 1개", out)
        code, out = self.cross(self.gh(messages=mixed), "claude", "--implementer", "human", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("implementers=google,human ", out)

    def test_families_come_only_from_model_names_and_session_links(self):
        import baseline as b

        def families(message, name="Min", email="min@example.com"):
            return b.commit_families({"author": {"login": "owner"},
                                      "commit": {"message": message, "author": {"name": name, "email": email}}})
        self.assertEqual(families("x\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"), {"anthropic"})
        self.assertIsNone(families("x\n\nCo-authored-by: Grok Build <bot@x.ai>"))
        self.assertEqual(families("x\n\nCo-authored-by: Claude Dupont <claude@example.com>"), set())
        self.assertEqual(families("x", name="Claude", email="noreply@anthropic.com"), set())
        self.assertEqual(families("x\n\nCo-authored-by: Grok 4.1 <bot@x.ai>"), {"xai"})
        self.assertEqual(families("x\n\nCo-authored-by: gpt-5 <a@b.c>"), {"openai"})
        self.assertEqual(families("x\n\nCodex-Session: https://chatgpt.com/codex/tasks/t"), {"openai"})
        self.assertEqual(families("x\n\nClaude-Session: https://claude.ai/code/s"), {"anthropic"})

    def test_a_claude_mythos_trailer_is_anthropic(self):
        import baseline as b
        commit = {"author": {"login": "owner"},
                  "commit": {"message": "x\n\nCo-Authored-By: Claude Mythos 5.2 <noreply@anthropic.com>",
                             "author": {"name": "Min", "email": "min@example.com"}}}
        self.assertEqual(b.commit_families(commit), {"anthropic"})

    def test_effort_only_below_the_top_for_an_app_that_takes_one(self):
        for app, effort, code in (("codex", "low", 1), ("cursor", "high", 1), ("cursor", "low", 0)):
            gh = self.gh(messages=(self.CLAUDE, self.CODEX, self.GEMINI))  # Bugbot is last in priority
            got, out = self.cross(gh, app, "--effort", effort, "--dry-run")
            self.assertEqual(got, code, out)

    def test_cursor_only_on_a_pr_the_gh_account_opened(self):
        code, out = self.cross(self.gh(messages=("x\n\nCo-authored-by: Gemini <g@google.com>",), author="helper"), "cursor")
        self.assertEqual(code, 1, out)
        self.assertIn("트리거를 다는 gh 계정(owner)일 때만", out)

    def test_priority_picks_the_first_app_of_another_family(self):
        for messages, first in (((self.CLAUDE,), "codex"), ((self.CODEX,), "claude"), ((self.CLAUDE, self.CODEX), "gemini"),
                                ((self.CLAUDE, self.CODEX, self.GEMINI), "cursor"), ((self.GROK,), "claude")):
            for app in ("claude", "codex", "gemini", "cursor"):
                family = {"claude": "anthropic", "codex": "openai", "gemini": "google", "cursor": "xai"}[app]
                code, out = self.cross(self.gh(messages=messages), app, "--dry-run")
                if app == first:
                    self.assertEqual(code, 0, out)
                    self.assertIn({"claude": "@claude review", "codex": "@codex review", "gemini": "/gemini review",
                                   "cursor": "@cursor review"}[app] + "\n\n<!-- baseline:cross-review", out)
                else:
                    self.assertEqual(code, 1, (messages, app, out))
                    self.assertTrue("패밀리(" + family + ")가 구현자" in out or f"앱은 {first}이다" in out, out)

    def test_bugbot_is_xai_and_is_no_longer_refused_for_claude_or_codex_implementers(self):
        code, out = self.cross(self.gh(messages=(self.CLAUDE, self.CODEX, self.GEMINI)), "cursor", "--effort", "default", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("implementers=anthropic,google,openai ", out)
        code, out = self.cross(self.gh(messages=(self.GROK, self.CLAUDE, self.CODEX, self.GEMINI)), "cursor", "--dry-run")
        self.assertEqual(code, 1, out)  # Grok implemented it: xai is skipped too
        self.assertIn("구현자 패밀리(anthropic, google, openai, xai)와 같다", out)

    def test_gemini_daily_quota_warning_after_the_ask_fails_gemini_and_frees_the_next_app(self):
        import baseline as b
        WARNING = "> [!WARNING]\n> You have reached your daily quota limit. Please wait up to 24 hours and I will start processing your requests again!"
        mark = {"id": 3, "body": f"/gemini review\n\n<!-- baseline:cross-review head={HEAD} app=gemini effort=- why=\"x\" -->",
                "created_at": self.ago(20), "user": {"login": "owner"}, "author_association": "OWNER"}

        def warning(minutes, login="gemini-code-assist[bot]", body=WARNING):
            return {"id": 4, "body": body, "created_at": self.ago(minutes), "user": {"login": login}}
        failed = lambda *rest, **kw: b.cross_failed_on(HEAD, [mark, *rest], kw.get("reviews", []))  # noqa: E731
        self.assertEqual(failed(warning(19)), {"gemini"})  # seconds after the ask
        self.assertEqual(failed(warning(19, body=WARNING.upper())), {"gemini"})
        self.assertEqual(failed(warning(25)), set())  # posted before the ask (e.g. when the PR opened)
        self.assertEqual(failed(warning(19, login="owner")), set())
        self.assertEqual(failed(warning(19, login="gemini-code-assist[bot]x")), set())
        self.assertEqual(failed(warning(19, body="Looks good")), set())
        self.assertEqual(failed(warning(19, body="## Summary of Changes\nReads a `daily quota limit` warning as a failure.")), set())
        self.assertEqual(failed({**warning(19), "created_at": "garbage"}), set())
        self.assertEqual(b.gemini_quota_on(HEAD, [{**mark, "created_at": self.ago(60)}, warning(19)]), set())  # more than CROSS_WAIT later
        review = {"commit_id": HEAD, "user": {"login": "gemini-code-assist[bot]"}}
        self.assertEqual(failed(warning(19), reviews=[review]), set())  # a real review of the head wins
        gh = self.gh(messages=(self.CLAUDE, self.CODEX))
        gh.extra["repos/o/r/issues/7/comments"] = [mark, warning(19)]
        code, out = self.cross(gh, "gemini")  # asked and failed on this head: no second try
        self.assertEqual((code, self.posts(gh)), (1, []), out)
        gh = self.gh(messages=(self.CLAUDE, self.CODEX))
        gh.extra["repos/o/r/issues/7/comments"] = [mark, warning(19)]
        code, out = self.cross(gh, "cursor", "--effort", "default")
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)
        gh = self.gh(messages=(self.CLAUDE, self.CODEX))
        gh.extra["repos/o/r/issues/7/comments"] = [mark, warning(25)]
        code, out = self.cross(gh, "cursor", "--effort", "default")
        self.assertEqual(self.posts(gh), [], out)  # the ask is still open: gemini has not failed
        self.assertIn("이미 다른 모델 패밀리 리뷰가 있다", out)

    def test_gemini_daily_quota_warning_marks_an_earlier_head_failed(self):
        warning = {"id": 5, "user": {"login": "gemini-code-assist[bot]"}, "created_at": self.ago(9),
                   "body": "> [!WARNING]\n> You have reached your daily quota limit."}  # asked 10 minutes ago: only the warning fails it
        gh = self.earlier("gemini", 10, more=(warning,))
        code, out = self.run_cmd(gh, "review-status")
        self.assertIn(f"앞 head {self.EARLY[:7]}에 요청했다(표시 댓글 3): 실패했다. 세지 않는다", out)
        gh = self.earlier("gemini", 10, more=(warning,))
        code, out = self.cross(gh, "codex")  # the order is claude, codex, gemini, cursor; the CLAUDE implementer skips claude
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)

    def test_gemini_answer_after_its_quota_warning_stays_failed_once_a_later_app_is_asked(self):
        import baseline as b
        bot = "gemini-code-assist[bot]"
        warning = {"id": 4, "user": {"login": bot}, "created_at": self.ago(19), "body": "> [!WARNING]\n> You have reached your daily quota limit."}
        mark = lambda cid, app, head, minutes: {"id": cid, "created_at": self.ago(minutes), "user": {"login": "owner"},  # noqa: E731
                                                 "author_association": "OWNER", "body": f"x\n\n<!-- baseline:cross-review head={head} app={app} effort=- why=\"x\" -->"}
        review = lambda head: {"id": 8, "commit_id": head, "user": {"login": bot, "type": "Bot"}, "state": "COMMENTED",  # noqa: E731
                               "submitted_at": self.ago(18)}
        gemini, cursor = mark(3, "gemini", HEAD, 20), mark(5, "cursor", HEAD, 5)  # answered 2 minutes after the ask: inside CROSS_WAIT
        self.assertEqual(b.cross_failed_on(HEAD, [gemini, warning], [review(HEAD)]), set())  # no later app: the review wins
        self.assertEqual(b.cross_failed_on(HEAD, [gemini, warning, cursor], [review(HEAD)]), {"gemini"})
        self.assertEqual(b.cross_counted(HEAD, {HEAD}, [gemini, warning, cursor], [review(HEAD)])[0], {"cursor": "표시 댓글 5"})
        gh = self.gh(messages=(self.CLAUDE, self.CODEX))
        gh.extra["repos/o/r/issues/7/comments"], gh.extra["repos/o/r/pulls/7/reviews"] = [gemini, warning, cursor], [review(HEAD)]
        code, out = self.run_cmd(gh, "review-status")
        self.assertNotIn("둘 이상", out)
        gh = self.earlier("gemini", 20, more=(warning, cursor))  # the ask sits on an earlier head, the later app on this one
        gh.extra["repos/o/r/issues/7/comments"][-1] = mark(5, "cursor", HEAD, 5)
        gh.extra["repos/o/r/pulls/7/reviews"] = [review(self.EARLY)]
        code, out = self.run_cmd(gh, "review-status")
        self.assertIn(f"앞 head {self.EARLY[:7]}에 요청했다(표시 댓글 3): 실패했다. 세지 않는다", out)
        self.assertNotIn("둘 이상", out)

    def test_claude_state_comment_is_read_only_from_the_actions_bot(self):
        import baseline as b

        def state(sha, status):
            return '<!-- claude-review-state:v1 {"code_review":{"commit_sha":"%s","status":"%s"}} -->\nx' % (sha, status)
        bot = {"login": "github-actions[bot]"}
        done, failed = {"id": 8, "body": state(HEAD, "completed"), "user": bot}, {"id": 9, "body": state(HEAD, "failed"), "user": bot}
        self.assertEqual(b.cross_reviews_on(HEAD, [done], []), {"claude": "댓글 8"})
        self.assertEqual((b.cross_failed_on(HEAD, [done], []), b.cross_failed_on(HEAD, [failed], [])), (set(), {"claude"}))
        self.assertEqual(b.cross_failed_on(HEAD, [failed, done], []), set())  # a later review of the same head wins
        review = {"commit_id": HEAD, "user": {"login": "claude[bot]"}}
        self.assertEqual(b.cross_failed_on(HEAD, [failed], [review]), set())
        for bad in ({**done, "user": {"login": "owner"}}, {**done, "body": state("0" * 40, "completed")},
                    {**failed, "user": {"login": "owner"}}, {**failed, "body": state(HEAD[:10], "failed")}):
            self.assertEqual((b.cross_reviews_on(HEAD, [bad], []), b.cross_failed_on(HEAD, [bad], [])), ({}, set()))

    def test_a_failed_app_lets_the_next_one_in_priority_on_the_same_head(self):
        def failed_codex(gh):
            gh.extra["repos/o/r/issues/7/comments"] = [
                {"id": 3, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
                 "user": {"login": "owner"}, "author_association": "OWNER"},
                {"id": 4, "user": {"login": "chatgpt-codex-connector[bot]"},
                 "body": '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","status":"failed"}} -->' % HEAD}]
            return gh
        gh = failed_codex(self.gh())
        code, out = self.cross(gh, "codex")  # codex is asked and failed on this head: no second try
        self.assertEqual((code, self.posts(gh)), (1, []), out)
        self.assertIn("우선순위상 이 PR의 앱은 gemini이다", out)
        gh = failed_codex(self.gh())
        code, out = self.cross(gh, "gemini")
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)
        self.assertNotIn("이미 다른 모델 패밀리 리뷰가 있다", out)
        # a failed app is not counted by review-status, so codex failed + gemini answered is one app
        gh = failed_codex(self.gh())
        gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음")
        gh.extra["repos/o/r/pulls/7/reviews"] = [
            {"id": 5, "commit_id": HEAD, "user": {"login": "gemini-code-assist[bot]", "type": "Bot"}, "state": "COMMENTED"}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertNotIn("둘 이상", out)
        self.assertIn("알림: 다른 모델 패밀리 리뷰(codex)가 이 head에서 실패했거나 요청한 지 30분이", out)

    def test_an_app_that_stays_silent_past_the_app_wait_is_skipped(self):
        def asked(minutes):  # an openai implementer; `@claude review` posted, no review and no state comment
            gh = self.gh(messages=(self.CODEX,))
            gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음")
            gh.extra["repos/o/r/issues/7/comments"] = [
                {"id": 3, "body": f"@claude review\n\n<!-- baseline:cross-review head={HEAD} app=claude effort=- why=\"x\" -->",
                 "created_at": self.ago(minutes), "user": {"login": "owner"}, "author_association": "OWNER"}]
            return gh
        gh = asked(31)  # the apps wait 30 minutes (CROSS_WAIT), not the review bot's 15
        code, out = self.cross(gh, "gemini")
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)
        code, out = self.run_cmd(asked(31), "review-status")
        self.assertNotIn("둘 이상", out)
        self.assertIn("알림: 다른 모델 패밀리 리뷰(claude)가 이 head에서 실패했거나", out)
        for minutes in (5, 20, 29):
            gh = asked(minutes)
            code, out = self.cross(gh, "gemini")
            self.assertEqual((code, self.posts(gh)), (0, []), (minutes, out))
            self.assertIn("이미 다른 모델 패밀리 리뷰가 있다", out)

    def test_a_silent_app_that_answers_late_stays_failed_once_the_next_app_is_asked(self):
        def mark(i, app, minutes):
            return {"id": i, "body": f"@{app} review\n\n<!-- baseline:cross-review head={HEAD} app={app} effort=- why=\"x\" -->",
                    "created_at": self.ago(minutes), "user": {"login": "owner"}, "author_association": "OWNER"}
        gh = self.gh(messages=(self.CODEX,))
        gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음")
        gh.extra["repos/o/r/issues/7/comments"] = [
            mark(3, "claude", 40), mark(4, "codex", 3),
            {"id": 5, "user": {"login": "github-actions[bot]"},
             "body": '<!-- claude-review-state:v1 {"code_review":{"commit_sha":"%s","status":"completed"}} -->' % HEAD}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertNotIn("둘 이상", out)
        self.assertIn("알림: 다른 모델 패밀리 리뷰(claude)가 이 head에서 실패했거나", out)

    def test_every_app_skipped_or_failed_says_there_is_no_cross_family_review(self):
        gh = self.gh(messages=(self.GEMINI, self.GROK, self.CODEX))
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 4, "user": {"login": "github-actions[bot]"},
             "body": '<!-- claude-review-state:v1 {"code_review":{"commit_sha":"%s","status":"failed"}} -->' % HEAD}]
        code, out = self.cross(gh, "claude")
        self.assertEqual((code, self.posts(gh)), (1, []), out)
        self.assertIn("네 앱이 모두 안 된다", out)
        self.assertIn("다른 회사 모델 리뷰 없음", out)

    def test_one_app_per_head(self):
        bot = {"login": "gemini-code-assist[bot]", "type": "Bot"}
        mark = "/gemini review\n\n<!-- baseline:cross-review head={} app=gemini effort=- implementers=anthropic why=\"x\" -->"
        cases = {"repos/o/r/issues/7/comments": [{"id": 3, "body": mark.format(HEAD), "created_at": self.ago(1),
                                                  "user": {"login": "owner"}, "author_association": "OWNER"}],
                 "repos/o/r/pulls/7/reviews": [{"id": 4, "commit_id": HEAD, "user": bot, "state": "COMMENTED"}]}
        for route, items in cases.items():
            gh = self.gh()
            gh.extra[route] = items
            code, out = self.cross(gh)
            self.assertEqual(code, 0, out)
            self.assertIn("이미 다른 모델 패밀리 리뷰가 있다", out)
            self.assertEqual(self.posts(gh), [])
        gh = self.gh()  # a trigger without a marker does not count, whatever its date
        gh.extra["repos/o/r/issues/7/comments"] = [{"id": 3, "body": "/gemini review", "created_at": "2026-01-01T01:00:00Z",
                                                    "user": {"login": "owner"}}]
        code, out = self.cross(gh)
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)
        gh = self.gh()  # a marker for an older head does not count, even after the head commit's date
        gh.extra["repos/o/r/issues/7/comments"] = [{
            "id": 5, "created_at": "2026-01-01T01:00:00Z", "user": {"login": "owner"}, "author_association": "OWNER",
            "body": f'/gemini review\n\n<!-- baseline:cross-review head={"b" * 40} app=gemini effort=- implementers=anthropic why="x" -->'}]
        code, out = self.cross(gh)
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)

    def test_review_status_blocks_two_apps_on_one_head(self):
        gh = self.gh()
        gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음")
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 3, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
             "created_at": self.ago(1), "user": {"login": "owner"}, "author_association": "OWNER"}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertNotIn("둘 이상", out)
        self.assertIn("알림: 다른 모델 패밀리 리뷰(codex)를 이 head에 요청했고 앱 리뷰가 아직 없다", out)  # pending, not blocking
        self.assertNotIn("codex)를 이 head에 요청했고", out.split("병합 준비:")[1])
        self.assertIn("요청한 지 30분 안이면 기다린다. 넘도록 답이 없으면 실패로 보고 다음 순서 앱을 지금 head에 `cross-review`로 부른다. "
                      "쓸 수 있는 앱을 다 썼을 때만", out)
        gh.extra["repos/o/r/pulls/7/reviews"] = [
            {"id": 4, "commit_id": HEAD, "user": {"login": "cursor[bot]", "type": "Bot"}, "state": "COMMENTED"}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 1, out)
        self.assertIn("다른 모델 패밀리 리뷰가 이 PR에 둘 이상이다: codex(표시 댓글 3), cursor(리뷰 4)", out)
        self.assertIn("병합 준비: 아니요", out)

    def reviewed_by(self, model, messages=(CLAUDE,), verdict="없음"):
        gh = self.gh(messages=messages)
        gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음").replace(
            "등급:", f"리뷰한 모델: {model}\n등급:", 1).replace("외부 리뷰 판정: 없음", f"외부 리뷰 판정: {verdict}")
        return gh

    SAME = "리뷰어의 모델 패밀리(anthropic)가 구현자 패밀리와 같은데 이 PR에 다른 모델 패밀리 리뷰 앱이 없다"

    def test_review_status_blocks_a_same_family_reviewer_without_an_app_or_a_reason(self):
        for verdict in ("없음", "다른 회사 모델 리뷰 없음: <이유>", "다른 회사 모델 리뷰 없음:"):
            code, out = self.run_cmd(self.reviewed_by("Claude Opus 5.5", verdict=verdict), "review-status")
            self.assertEqual(code, 1, (verdict, out))
            self.assertIn(self.SAME, out.split("병합 준비: 아니요")[1])
            self.assertIn("`cross-review`로 부르거나", out)
        gh = self.reviewed_by("Claude Opus 5.5", messages=(self.CLAUDE, self.CLAUDE))  # only the reviewer's family: same family
        self.assertEqual(self.run_cmd(gh, "review-status")[0], 1)
        gh = self.reviewed_by("Claude Opus 5.5")  # a counted app lifts it
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 3, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
             "created_at": self.ago(1), "user": {"login": "owner"}, "author_association": "OWNER"}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 0, out)
        self.assertNotIn(self.SAME, out)
        code, out = self.run_cmd(self.reviewed_by("Claude Opus 5.5", verdict="다른 회사 모델 리뷰 없음: 네 앱이 모두 한도다"),
                                 "review-status")
        self.assertEqual(code, 0, out)
        for model in ("GPT-5.5", "Gemini 3 Pro"):  # a reviewer of another family needs no app
            code, out = self.run_cmd(self.reviewed_by(model), "review-status")
            self.assertEqual(code, 0, (model, out))
            self.assertNotIn("모델 패밀리를 알 수 없다", out)

    def test_review_status_distinguishes_a_review_fix_from_mixed_implementation(self):
        gh = self.reviewed_by("GPT-5.5", messages=(self.CLAUDE, self.CODEX))
        for marked in ("", HEAD[:7], "f" * 40, HEAD):
            with self.subTest(marked=marked):
                gh.body = self.reviewed_by("GPT-5.5", messages=(self.CLAUDE, self.CODEX)).body
                if marked:
                    gh.body = gh.body.replace("고친 것: 없음", f"고친 것: 리뷰 수정\n리뷰어 수정 커밋: {marked}")
                code, out = self.run_cmd(gh, "review-status")
                self.assertEqual(code, 0 if marked == HEAD else 1, out)
                self.assertEqual("구현자 패밀리와 같은데" in out, marked != HEAD, out)

        gh.body = gh.body.replace("남은 지적:", f"리뷰어 수정 커밋: {'e' * 39}0\n남은 지적:")
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 1, out)
        self.assertIn("구현자 패밀리와 같은데", out)

    def test_review_status_reads_the_reason_only_in_one_external_review_verdict_field(self):
        reason = "다른 회사 모델 리뷰 없음: 네 앱이 모두 한도다"
        gh = self.reviewed_by("Claude Opus 5.5")
        gh.body = gh.body.replace("고친 것: 없음", "고친 것: 「다른 회사 모델 리뷰 없음: <이유>」 안내를 정리함")
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 1, out)
        self.assertIn(self.SAME, out)

        for verdict in (f"인용: {reason}", f"없음\n> {reason}", "다른 회사 모델 리뷰 없음: `<이유>`",
                        f"{reason}\n외부 리뷰 판정: 없음", f"없음\n재리뷰 예외: {HEAD[:7]} {reason}"):
            with self.subTest(verdict=verdict):
                code, out = self.run_cmd(self.reviewed_by("Claude Opus 5.5", verdict=verdict), "review-status")
                self.assertEqual(code, 1, out)
                self.assertIn(self.SAME, out)
        for verdict in (f"CodeRabbit을 판정했다.\n{reason}", f"\n- {reason}"):
            with self.subTest(verdict=verdict):
                code, out = self.run_cmd(self.reviewed_by("Claude Opus 5.5", verdict=verdict), "review-status")
                self.assertEqual(code, 0, out)
                self.assertNotIn(self.SAME, out)

    def test_review_status_only_notes_a_reviewer_or_implementer_family_it_cannot_tell(self):
        for model, messages in (("Opus 5.5", (self.CLAUDE,)), ("Claude Opus 5.5 / GPT-5.5", (self.CLAUDE,)),
                                ("Claude Opus 5.5", ("x",)), ("GPT-5.5", (self.CLAUDE, "x")),
                                ("Claude Opus 5.5", (self.CLAUDE, "x"))):  # an unsigned commit may be a person's
            code, out = self.run_cmd(self.reviewed_by(model, messages), "review-status")
            self.assertEqual(code, 0, (model, out))
            self.assertIn("알림: 리뷰어나 구현자의 모델 패밀리를 알 수 없다", out)
        gh = self.gh()  # no 「리뷰한 모델」 line at all
        gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음")
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 0, out)
        self.assertIn("알림: 리뷰어나 구현자의 모델 패밀리를 알 수 없다", out)

        gh = self.reviewed_by("Opus 5.5", verdict="다른 회사 모델 리뷰 없음: 네 앱이 모두 한도다")
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 0, out)
        self.assertIn("알림: 리뷰어나 구현자의 모델 패밀리를 알 수 없다", out)

        gh = self.reviewed_by("Opus 5.5")
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 3, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
             "created_at": self.ago(1), "user": {"login": "owner"}, "author_association": "OWNER"}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 0, out)
        self.assertIn("알림: 리뷰어나 구현자의 모델 패밀리를 알 수 없다", out)

    def test_review_status_names_the_apps_not_asked_when_it_says_there_is_no_cross_family_review(self):
        gh = self.reviewed_by("GPT-5.5", verdict="다른 회사 모델 리뷰 없음: 앱이 모두 한도다")
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 3, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
             "created_at": self.ago(40), "user": {"login": "owner"}, "author_association": "OWNER"}]  # silent: failed
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 0, out)  # it cannot know whether an app is installed
        self.assertIn("알림: 「다른 회사 모델 리뷰 없음」이 적혀 있는데 이 PR에서 아직 부르지 않은 앱이 있다: gemini, cursor.", out)
        gh.extra["repos/o/r/issues/7/comments"] += [  # every app asked or of the implementer's family: no note
            {"id": i, "body": f"@{app} review\n\n<!-- baseline:cross-review head={HEAD} app={app} effort=- why=\"x\" -->",
             "created_at": self.ago(minutes), "user": {"login": "owner"}, "author_association": "OWNER"}
            for i, app, minutes in ((4, "gemini", 39), (5, "cursor", 38))]
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 0, out)
        self.assertNotIn("아직 부르지 않은 앱", out)

    EARLY = "e" * 39 + "0"  # the PR's first commit when gh() gets two messages

    def earlier(self, app, minutes, state=None, more=()):
        """A hard PR whose earlier head EARLY has a `cross-review` marker of app, and optionally the app's state comment."""
        gh = self.gh(messages=(self.CLAUDE, self.CLAUDE))
        gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음")
        comments = [{"id": 3, "body": f"@{app} review\n\n<!-- baseline:cross-review head={self.EARLY} app={app} effort=- why=\"x\" -->",
                     "created_at": self.ago(minutes), "user": {"login": "owner"}, "author_association": "OWNER"}]
        if state:
            comments.append({"id": 4, "user": {"login": "chatgpt-codex-connector[bot]"}, "created_at": self.ago(minutes - 1),
                             "body": '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","status":"%s"}} -->' % (self.EARLY, state)})
        gh.extra["repos/o/r/issues/7/comments"] = comments + list(more)
        return gh

    def test_an_app_asked_on_an_earlier_head_counts_for_the_pr_and_is_shown(self):
        for state, minutes, said, counts in (
                ("completed", 60, "끝났다. 이 PR의 리뷰로 센다", True),
                (None, 10, "요청한 지 30분 안이다. 이 PR의 리뷰로 센다", True),
                ("failed", 60, "실패했다. 세지 않는다", False),
                ("running", 40, "30분이 넘도록 끝나지 않았다(진행 중에 멈췄거나 답이 없다). 실패로 보고", False)):  # #359
            code, out = self.run_cmd(self.earlier("codex", minutes, state), "review-status")
            self.assertIn(f"알림: 다른 모델 패밀리 리뷰(codex)를 앞 head {self.EARLY[:7]}에 요청했다(표시 댓글 3): {said}", out, state)
            self.assertIn("병합 준비: 예", out, state)  # the app never holds the PR
            gh = self.earlier("codex", minutes, state)
            code, out = self.cross(gh, "codex")  # not again just because the head moved
            self.assertEqual(self.posts(gh), [], (state, out))
            gh = self.earlier("codex", minutes, state)
            code, out = self.cross(gh, "gemini")
            self.assertEqual(len(self.posts(gh)), 0 if counts else 1, (state, out))
            self.assertIn("이 PR에 이미 다른 모델 패밀리 리뷰가 있다" if counts else "", out)

    def gemini_on_head(self, minutes=5):
        return {"id": 8, "body": f"/gemini review\n\n<!-- baseline:cross-review head={HEAD} app=gemini effort=- why=\"x\" -->",
                "created_at": self.ago(minutes), "user": {"login": "owner"}, "author_association": "OWNER"}

    def test_an_answer_in_time_is_not_failed_by_a_later_app_s_marker(self):  # PR #360 review P1
        gh = self.earlier("codex", 60, "completed", more=(self.gemini_on_head(),))  # codex answered 1 minute after the ask
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 1, out)
        self.assertIn(f"앞 head {self.EARLY[:7]}에 요청했다(표시 댓글 3): 끝났다", out)
        self.assertNotIn("넘도록 끝나지 않았다", out)
        self.assertIn(f"다른 모델 패밀리 리뷰가 이 PR에 둘 이상이다: codex(앞 head {self.EARLY[:7]}의 표시 댓글 3), gemini(표시 댓글 8)", out)

    def test_an_answer_is_in_time_only_within_the_app_wait_of_the_ask(self):
        import baseline as b
        mark = {"id": 3, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
                "created_at": self.ago(60), "user": {"login": "owner"}, "author_association": "OWNER"}
        later = {**self.gemini_on_head(), "created_at": self.ago(10)}
        state = '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","status":"completed"}} -->' % HEAD
        for answered, alone, with_later in ((50, set(), set()), (20, set(), {"codex"}), (None, set(), {"codex"})):
            # answered: minutes ago (the ask was 60 minutes ago, so 50 is in time, 20 is late), None: no readable time
            review = {"commit_id": HEAD, "user": {"login": "chatgpt-codex-connector[bot]"}}
            if answered is not None:
                review["submitted_at"] = self.ago(answered)
            self.assertEqual(b.cross_failed_on(HEAD, [mark], [review]), alone, answered)
            self.assertEqual(b.cross_failed_on(HEAD, [mark, later], [review]), with_later, answered)
        edited = {"id": 4, "user": {"login": "chatgpt-codex-connector[bot]"}, "body": state,
                  "created_at": self.ago(59), "updated_at": self.ago(20)}  # running at 59, completed at 20: late
        self.assertEqual(b.cross_failed_on(HEAD, [mark, later, edited], []), {"codex"})
        self.assertEqual(b.cross_failed_on(HEAD, [mark, later, {**edited, "updated_at": self.ago(45)}], []), set())

    def test_an_earlier_silence_does_not_invite_the_next_app_when_the_app_answered_on_head(self):
        done = {"id": 6, "user": {"login": "chatgpt-codex-connector[bot]"},
                "body": '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","status":"completed"}} -->' % HEAD}
        code, out = self.run_cmd(self.earlier("codex", 60, more=(done,)), "review-status")
        self.assertIn(f"앞 head {self.EARLY[:7]}에 요청했다(표시 댓글 3): 이 head에서는 30분 안에 답이 없었다. 이 PR의 리뷰로 센다(댓글 6)", out)
        self.assertNotIn("다음 순서의 앱", out)
        gh = self.earlier("codex", 60, more=(done,))
        code, out = self.cross(gh, "gemini")
        self.assertEqual(self.posts(gh), [], out)

    def test_a_failure_on_a_later_head_fails_the_ask_on_an_earlier_head(self):
        # PR #376: asked on an earlier head, then a push; the app ran on the new head and failed (a usage limit)
        failed = {"id": 6, "user": {"login": "chatgpt-codex-connector[bot]"}, "created_at": self.ago(9), "updated_at": self.ago(4),
                  "body": '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","status":"failed"}} -->' % HEAD}
        code, out = self.run_cmd(self.earlier("codex", 10, more=(failed,)), "review-status")
        self.assertIn(f"앞 head {self.EARLY[:7]}에 요청했다(표시 댓글 3): 실패했다. 세지 않는다", out)
        gh = self.earlier("codex", 10, more=(failed,))
        code, out = self.cross(gh, "gemini")  # the next app now, not after CROSS_WAIT or another doomed ask
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)
        code, out = self.run_cmd(self.earlier("codex", 60, more=({**failed, "updated_at": self.ago(55)},)), "review-status")
        self.assertIn(f"앞 head {self.EARLY[:7]}에 요청했다(표시 댓글 3): 실패했다. 세지 않는다", out)  # said, not silent
        old = {**failed, "created_at": self.ago(12), "updated_at": self.ago(11)}  # a failure before the ask is not its answer
        gh = self.earlier("codex", 10, more=(old,))
        code, out = self.cross(gh, "gemini")
        self.assertEqual(self.posts(gh), [], out)
        self.assertIn("이 PR에 이미 다른 모델 패밀리 리뷰가 있다", out)

    def test_pr_376_a_second_ask_overwrites_the_state_and_the_next_app_may_still_be_asked(self):
        # Codex keeps one state comment: the ask on HEAD rewrote "EARLY failed" to "HEAD failed"
        again = {"id": 5, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
                 "created_at": self.ago(5), "user": {"login": "owner"}, "author_association": "OWNER"}
        state = {"id": 4, "user": {"login": "chatgpt-codex-connector[bot]"}, "created_at": self.ago(13), "updated_at": self.ago(4),
                 "body": '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","status":"failed"}} -->' % HEAD}
        gh = self.earlier("codex", 14, more=(again, state))
        code, out = self.cross(gh, "gemini")
        self.assertEqual((code, len(self.posts(gh))), (0, 1), out)

    def test_a_marker_on_a_sha_that_is_not_a_pr_commit_is_ignored(self):
        gh = self.gh()
        gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음")
        gh.extra["repos/o/r/issues/7/comments"] = [{
            "id": 3, "created_at": self.ago(60), "user": {"login": "owner"}, "author_association": "OWNER",
            "body": f'@codex review\n\n<!-- baseline:cross-review head={"b" * 40} app=codex effort=- why="x" -->'}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertNotIn("다른 모델 패밀리 리뷰(codex)", out)
        self.assertIn("병합 준비: 예", out)

    def test_one_app_on_every_head_is_one_app_but_two_apps_on_the_pr_block(self):
        bot = {"login": "chatgpt-codex-connector[bot]"}
        done = '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","status":"completed"}} -->' % HEAD
        again = {"id": 5, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
                 "created_at": self.ago(50), "user": {"login": "owner"}, "author_association": "OWNER"}
        gh = self.earlier("codex", 60, "completed", more=(again, {"id": 6, "user": bot, "body": done}))  # #358: asked per head
        code, out = self.run_cmd(gh, "review-status")
        self.assertNotIn("둘 이상", out)
        self.assertIn("병합 준비: 예", out)
        gh = self.earlier("codex", 60, "completed")
        gh.extra["repos/o/r/pulls/7/reviews"] = [
            {"id": 7, "commit_id": HEAD, "user": {"login": "gemini-code-assist[bot]", "type": "Bot"}, "state": "COMMENTED"}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertEqual(code, 1, out)
        self.assertIn(f"다른 모델 패밀리 리뷰가 이 PR에 둘 이상이다: codex(앞 head {self.EARLY[:7]}의 표시 댓글 3), gemini(리뷰 7)", out)

    def test_review_status_hears_codex_by_its_comment_state(self):  # #312: no review object, only the state comment
        gh = self.gh()
        gh.body = REPORT.format(head=HEAD, grade="어려움", left="없음")
        state = ('<!-- codex-review-state:v1 {"code_review":{"commit_sha":"%s","has_any_findings":false,'
                 '"has_unresolved_findings":false,"status":"completed"},"security_review":{}} -->' % HEAD)
        gh.extra["repos/o/r/issues/7/comments"] = [
            {"id": 3, "body": f"@codex review\n\n<!-- baseline:cross-review head={HEAD} app=codex effort=- why=\"x\" -->",
             "created_at": self.ago(1), "user": {"login": "owner"}, "author_association": "OWNER"},
            {"id": 4, "body": state, "created_at": "2026-01-01T00:20:00Z", "user": {"login": "chatgpt-codex-connector[bot]"}}]
        code, out = self.run_cmd(gh, "review-status")
        self.assertIn("병합 준비:", out)  # the command ran to the end, so the missing note is not a failed run
        self.assertNotIn("앱 리뷰가 아직 없다", out)

    def test_cross_review_and_bot_review_reject_head_move_before_posting_but_not_base_move(self):
        for name, invoke in (("cross-review", self.cross), ("bot-review", lambda gh: self.run_cmd(gh, "bot-review"))):
            for side, posted in (("head", False), ("base", True)):
                gh = self.gh()
                reads, answer = [], gh.answer

                def moving(path, side=side, reads=reads, answer=answer):
                    result = answer(path)
                    if path.split("?")[0] == "repos/o/r/pulls/7" and "page=" not in path:
                        reads.append(1)
                        if len(reads) >= 3:  # preflight reads the PR twice; the third read is before posting
                            result = dict(result, **{side: dict(result[side], sha="d" * 40 if side == "head" else "e" * 40)})
                    return result
                gh.answer = moving
                code, out = invoke(gh)
                self.assertEqual(len(reads), 3, (name, side, out))
                if posted:
                    self.assertEqual((code, len(self.posts(gh))), (0, 1), (name, side, out))
                else:
                    self.assertEqual((code, self.posts(gh)), (2, []), (name, side, out))
                    self.assertIn("실행 중에 head가 바뀌었다", out)


class UnlabelTests(unittest.TestCase):
    def run_unlabel(self, *argv, stderr="", code=0):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        calls, out = [], StringIO()

        def fake(command, **kwargs):
            calls.append(command)
            return subprocess.CompletedProcess(command, code, "", stderr)
        with mock.patch.object(b.subprocess, "run", fake), redirect_stdout(out), redirect_stderr(out):
            result = b.main(["unlabel", *argv])
        return result, out.getvalue(), calls

    def test_deletes_only_the_label_of_the_issue_with_one_rest_call(self):
        result, out, calls = self.run_unlabel("https://github.com/o/r/issues/7", "wayfinder:map x")
        self.assertEqual(result, 0, out)
        self.assertEqual(calls, [["gh", "api", "--method", "DELETE", "repos/o/r/issues/7/labels/wayfinder%3Amap%20x", "--silent"]])

    def test_a_label_that_is_not_on_it_is_reported_with_zero(self):
        result, out, _ = self.run_unlabel("https://github.com/o/r/pull/7", "x", code=1, stderr="Label does not exist (HTTP 404)")
        self.assertEqual(result, 0)
        self.assertIn("붙어 있지 않다", out)

    def test_other_failures_and_bad_arguments_are_not_zero(self):
        self.assertEqual(self.run_unlabel("https://github.com/o/r/pull/7", "x", code=1, stderr="Not Found (HTTP 404)")[0], 2)
        for argv in (("https://github.com/o/r/pull/7", ""), ("https://github.com/o/r/pull/7", "a\nb"), ("abc", "x")):
            result, _, calls = self.run_unlabel(*argv)
            self.assertEqual((result, calls), (2, []), argv)

    def test_only_the_segment_before_the_number_is_read_as_issues(self):
        _, _, calls = self.run_unlabel("https://github.com/o/issues/pull/7", "x")
        self.assertEqual(calls[0][4], "repos/o/issues/issues/7/labels/x")
        _, _, calls = self.run_unlabel("https://github.com/o/issues/issues/7", "x")
        self.assertEqual(calls[0][4], "repos/o/issues/issues/7/labels/x")

    def test_dot_labels_are_refused_because_the_path_would_normalize_to_all_labels(self):
        for label in (".", ".."):
            result, _, calls = self.run_unlabel("https://github.com/o/r/pull/7", label)
            self.assertEqual((result, calls), (2, []), label)

    def test_a_timeout_or_oserror_is_code_2_with_unknown_result(self):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        for error in (subprocess.TimeoutExpired("gh", 60), OSError("no gh")):
            out = StringIO()
            with mock.patch.object(b.subprocess, "run", side_effect=error), redirect_stdout(out), redirect_stderr(out):
                result = b.main(["unlabel", "https://github.com/o/r/pull/7", "x"])
            self.assertEqual(result, 2)
            self.assertIn("적용 여부를 모른다", out.getvalue())


class ReviewReportTests(unittest.TestCase):
    SECTION = "리뷰어(구현과 다른 컨텍스트): 하위 에이전트\n리뷰한 head: {head}\n검토 범위: 1/1\n등급: 쉬움\n고친 것: 없음\n남은 지적: {left}\n"
    # SECTION as review-report writes it: 등급 and 남은 지적 shown, the rest folded (GitHub needs the blank lines)
    FOLDED = ("등급: 쉬움\n\n<details><summary>리뷰 기록</summary>\n\n리뷰어(구현과 다른 컨텍스트): 하위 에이전트\n"
              "리뷰한 head: {head}\n검토 범위: 1/1\n고친 것: 없음\n\n</details>\n\n남은 지적: {left}\n")
    BODY = "## Summary\n완료 기준: x\n\n## Evidence\n실행 확인: 없음: 시험\n\n## Review\n\n리뷰한 head:\n남은 지적:\n\n🤖 footer\n\n## Summary by CodeRabbit\nc\n"

    def report(self, gh, text, *extra, remote="false"):
        import baseline as b
        import tempfile
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        out = StringIO()
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
            f.write(text)
        with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": remote}), \
                redirect_stdout(out), redirect_stderr(out):
            code = b.main(["review-report", PR_URL, "--file", f.name, *extra])
        os.unlink(f.name)
        return code, out.getvalue()

    def gh(self, changes=None):
        tree = core_tree()
        gh = EnqueueGitHub(tree, dict(tree, **(changes or {"assets/app.png.import": b"x\n"})), body=self.BODY)
        gh.threads = [{"id": "T1", "isResolved": False, "comments": {"nodes": [{"databaseId": 5}, {"databaseId": 9}]}}]
        old = {"user": {"login": "coderabbitai[bot]", "type": "Bot"}, "created_at": "2026-01-01T00:05:00Z"}
        gh.extra["repos/o/r/pulls/7/comments"] = [dict(old, id=5), dict(old, id=9, in_reply_to_id=5)]
        return gh

    def exception(self, gh, *extra, remote="false"):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        out = StringIO()
        with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": remote}), \
                redirect_stdout(out), redirect_stderr(out):
            code = b.main(["review-report", PR_URL, *extra])
        return code, out.getvalue()

    REVIEWED = "9" * 40
    HARD = ("리뷰어(구현과 다른 컨텍스트): 새 세션\n리뷰한 head: {head}\n검토 범위: 1/1\n등급: 어려움\n"
            "고친 것: 없음\n남은 지적: 없음\n")

    def hard(self, commits=(HEAD,), status="ahead", grade="어려움", changes=None):
        gh = self.gh(changes)
        gh.body = ("## Summary\n완료 기준: x\n\n## Evidence\n실행 확인: 없음: 시험\n\n## Review\n\n" + self.HARD.format(head=self.REVIEWED).replace("어려움", grade)
                   + "\n🤖 footer\n\n## Summary by CodeRabbit\nc\n")
        gh.commits = {**{sha: [] for sha in commits}, **gh.commits}  # the later commits are the PR's own
        gh.extra[f"repos/o/r/compare/{self.REVIEWED}...{HEAD}"] = {"status": status, "total_commits": len(commits),
                                                                   "commits": [{"sha": sha} for sha in commits]}
        return gh

    def test_a_report_on_an_earlier_head_is_written_only_when_only_docs_changed_after_it(self):
        for path, written in (("docs/a.md", True), ("src/b.py", False)):  # POLICY §5, easy PRs
            gh = self.gh()
            gh.extra[f"repos/o/r/compare/{self.REVIEWED}...{HEAD}"] = {
                "status": "ahead", "total_commits": 1, "commits": [{"sha": HEAD}], "files": [{"filename": path}]}
            gh.extra[f"repos/o/r/commits/{HEAD}"] = {"parents": [{"sha": self.REVIEWED}], "files": [{"filename": path}]}
            code, out = self.report(gh, self.SECTION.format(head=self.REVIEWED, left="없음"))
            self.assertEqual(code, 0 if written else 1, out)
            if not written:
                self.assertIn(f"「리뷰한 head」가 지금 PR head {HEAD}가 아니다", out)

    def test_an_exception_adds_one_line_per_later_commit_and_keeps_the_reviewer_s_report(self):
        gh = self.hard()
        code, out = self.exception(gh, "--exception", f"{HEAD[:7]}=문서만 고쳤다")
        self.assertEqual(code, 0, out)
        report = ("등급: 어려움\n\n<details><summary>리뷰 기록</summary>\n\n리뷰어(구현과 다른 컨텍스트): 새 세션\n"
                  f"리뷰한 head: {self.REVIEWED}\n검토 범위: 1/1\n고친 것: 없음\n재리뷰 예외: {HEAD} 문서만 고쳤다\n\n</details>\n\n남은 지적: 없음\n")
        self.assertEqual(gh.body, "## Summary\n완료 기준: x\n\n## Evidence\n실행 확인: 없음: 시험\n\n## Review\n\n" + report +
                         "\n🤖 footer\n\n## Summary by CodeRabbit\nc\n")  # the full SHA: a short one may name two commits
        code, out = self.exception(gh, "--exception", f"{HEAD}=리뷰 지적 1을 그대로 고쳤다")  # a rerun replaces the line
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.body.count("재리뷰 예외:"), 1, gh.body)
        self.assertIn(f"재리뷰 예외: {HEAD} 리뷰 지적 1을 그대로 고쳤다\n", gh.body)
        import baseline as b
        self.assertEqual(b.review_fields(gh.body)["리뷰한 head"], self.REVIEWED)  # still the head the reviewer saw

    def test_owner_decision_relabels_only_the_p1_items_and_keeps_the_reviewer_s_report(self):
        items = "- [Spec] P1: assets/app.png.import:1 불확실: 고를 일\n- [Standards] P2: 이름\n- [Spec] P1: 보안 지적(비공개 전달)\n"
        for extra in (("--owner-decision",), ("--owner-decision", "--exception", f"{HEAD[:7]}=소유자 결정대로 고쳤다")):
            gh = self.hard()  # the head moved after the review and 검토 범위 1/1 no longer counts the PR's files
            gh.body = gh.body.replace("남은 지적: 없음\n", "남은 지적:\n" + items)
            code, out = self.exception(gh, *extra)
            self.assertEqual(code, 0, out)
            self.assertIn("남은 지적:\n- [소유자 판단] P1: assets/app.png.import:1 불확실: 고를 일\n- [Standards] P2: 이름\n"
                          "- [Spec] P1: 보안 지적(비공개 전달)\n", gh.body)
            import baseline as b
            self.assertEqual(b.review_fields(gh.body)["리뷰한 head"], self.REVIEWED)  # still the head the reviewer saw
            self.assertEqual("재리뷰 예외:" in gh.body, len(extra) > 1)

    def test_owner_decision_works_on_the_reviewed_head_itself(self):  # round 3 left a P1 and nothing came after it
        gh = self.hard()
        gh.body = gh.body.replace(self.REVIEWED, HEAD).replace("남은 지적: 없음\n", "남은 지적:\n- [Spec] P1: assets/app.png.import:1 x\n")
        code, out = self.exception(gh, "--owner-decision")
        self.assertEqual(code, 0, out)
        self.assertIn("남은 지적:\n- [소유자 판단] P1: assets/app.png.import:1 x\n", gh.body)

    def test_a_reviewer_may_write_an_owner_decision_item_and_its_cite_is_checked(self):
        for line, written in ((1, True), (9, False)):  # assets/app.png.import has one line at head
            gh = self.gh()
            text = self.SECTION.format(head=HEAD, left="").replace("남은 지적: \n", f"남은 지적:\n- [소유자 판단] P1: assets/app.png.import:{line} x\n").replace("쉬움", "어려움")
            code, out = self.report(gh, text)
            self.assertEqual(code, 0 if written else 1, out)
            self.assertIn("- [소유자 판단] P1:" if written else "assets/app.png.import:9를 가리키는데", gh.body if written else out)

    def test_owner_decision_reads_the_list_like_findings_block(self):  # blank and indented lines, as section() reads them
        import baseline as b
        text = "리뷰한 head: x\n남은 지적:\n\n- [Spec] P1: a.py:1 x\n\n  - [Standards] P1: b.py:1 y\n외부 리뷰 판정: 없음\n"
        moved, count = b.owner_decision(text)
        self.assertEqual(count, 2)
        self.assertEqual(b.finding_items(b.section(("## Review\n" + moved).encode(), "Review")),
                         ["[소유자 판단] P1: a.py:1 x", "[소유자 판단] P1: b.py:1 y"])

    def test_owner_decision_is_refused_on_an_easy_pr_and_without_a_p1(self):
        for gh, item, reason in ((self.hard(grade="쉬움"), "- [Spec] P1: x", "어려움 PR만"),
                                 (self.hard(), "- [Spec] P2: x", "옮길 `- [Spec|Standards] P1:` 항목이 없다")):
            gh.body = gh.body.replace("남은 지적: 없음\n", f"남은 지적:\n{item}\n")
            body = gh.body
            code, out = self.exception(gh, "--owner-decision")
            self.assertEqual(code, 1, out)
            self.assertIn(reason, out)
            self.assertEqual((gh.body, gh.writes), (body, []), out)
        code, out = self.exception(self.hard(), "--owner-decision", "--file", "-")
        self.assertEqual(code, 2, out)

    def test_an_exception_is_refused_unless_every_later_commit_of_a_hard_pr_has_one(self):
        other, twin = "e" * 40, HEAD[:7] + "0" * 33  # twin: a different commit with the same first 7 characters
        for gh, given, reason in (
                (self.hard(commits=(other, HEAD)), [f"{HEAD[:7]}=문서"], f"빠진 커밋: {other[:7]}"),
                (self.hard(), [f"{other[:7]}=문서", f"{HEAD[:7]}=문서"], f"--exception {other[:7]}는 리뷰한 head 뒤 커밋이 아니다"),
                (self.hard(), [f"{twin}=문서"], f"--exception {twin}는 리뷰한 head 뒤 커밋이 아니다"),
                (self.hard(commits=(twin, HEAD)), [f"{HEAD[:7]}=문서"], "커밋 2개와 겹친다"),
                (self.hard(grade="쉬움"), [f"{HEAD[:7]}=문서"], "어려움 PR만"),
                (self.hard(status="diverged"), [f"{HEAD[:7]}=문서"], "조상이 아니다")):
            body = gh.body
            code, out = self.exception(gh, *[x for g in given for x in ("--exception", g)])
            self.assertEqual(code, 1, out)
            self.assertIn(reason, out)
            self.assertEqual((gh.body, gh.writes), (body, []), out)

    def test_an_exception_is_refused_when_the_pr_s_own_change_is_the_same(self):
        gh = self.hard()
        gh.patches["assets/app.png.import"] = "@@ -0,0 +1 @@\n+x"
        gh.extra[f"repos/o/r/compare/{BASE}...{self.REVIEWED}"] = {"status": "ahead", "files": gh.files(),  # only merges came after
                                                                   "merge_base_commit": {"sha": BASE}}
        body = gh.body
        code, out = self.exception(gh, "--exception", f"{HEAD[:7]}=문서")
        self.assertEqual(code, 1, out)
        self.assertIn("재리뷰 예외가 필요 없다", out)
        self.assertEqual((gh.body, gh.writes), (body, []), out)

    def test_an_exception_is_refused_when_compare_lists_fewer_commits_than_there_are(self):
        gh = self.hard()
        gh.extra[f"repos/o/r/compare/{self.REVIEWED}...{HEAD}"]["total_commits"] = 251
        body = gh.body
        code, out = self.exception(gh, "--exception", f"{HEAD[:7]}=문서")
        self.assertEqual(code, 1, out)
        self.assertIn("251개를 다 읽지 못했다", out)
        self.assertEqual((gh.body, gh.writes), (body, []), out)

    def test_exception_lines_after_a_list_are_separated_by_a_blank_line(self):
        for items in ("- [Spec] P2 a.py:1 x\n", "- [Spec] P2 a.py:1 x\n  이어지는 설명\n"):  # a continuation line is in the item
            gh = self.hard()
            gh.body = gh.body.replace("남은 지적: 없음\n", "남은 지적:\n" + items)
            code, out = self.exception(gh, "--exception", f"{HEAD[:7]}=문서만 고쳤다")
            self.assertEqual(code, 0, (items, out))
            self.assertIn(f"</details>\n\n남은 지적:\n{items}", gh.body)  # the list comes last
            self.assertIn(f"재리뷰 예외: {HEAD} 문서만 고쳤다\n\n</details>", gh.body)
        code, out = self.exception(gh, "--exception", f"{HEAD}=지적을 고쳤다")  # the rerun still finds and replaces the line
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.body.count("재리뷰 예외:"), 1, gh.body)

    def test_an_exception_follows_the_diff_grade_like_review_status(self):
        gh = self.hard(grade="쉬움", changes={".github/workflows/x.yml": b"x\n"})  # the report says 쉬움, the diff is 어려움
        code, out = self.exception(gh, "--exception", f"{HEAD[:7]}=문서만 고쳤다")
        self.assertEqual(code, 0, out)
        self.assertIn(f"재리뷰 예외: {HEAD} 문서만 고쳤다\n", gh.body)

    def test_an_exception_does_not_write_over_a_report_written_during_the_run(self):
        gh = self.hard()
        newer = gh.body.replace("새 세션", "다른 새 세션")
        answer = gh.answer

        def rewrite(path):  # another review-report writes a report while this one compares the commits
            if "/compare/" in path:
                gh.body = newer
            return answer(path)
        gh.answer = rewrite
        code, out = self.exception(gh, "--exception", f"{HEAD[:7]}=문서만 고쳤다")
        self.assertEqual(code, 1, out)
        self.assertIn("실행 중에 Review 칸이 바뀌었다", out)
        self.assertEqual((gh.body, gh.writes), (newer, []))

    def test_file_and_exception_go_alone(self):
        gh = self.hard()
        for extra in ((), ("--file", "x.md", "--exception", f"{HEAD[:7]}=문서"), ("--exception", "zzz=문서"),
                      ("--exception", f"{HEAD[:7]}="), ("--exception", f"{HEAD[:7]}=문서", "--exception", f"{HEAD[:7]}=또"),
                      # a reason must stay one line where section() splits lines, or it can add a field such as 등급
                      *(("--exception", f"{HEAD[:7]}=문서{sep}등급: 문서") for sep in ("\n", "\r", "\x0b", "\x85", " "))):
            code, out = self.exception(gh, *extra)
            self.assertEqual(code, 2, (extra, out))
        self.assertEqual(gh.writes, [])

    def test_replies_and_resolves_first_then_writes_only_the_review_section(self):
        gh = self.gh()
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정: 버림. 이유")
        self.assertEqual(code, 0, out)
        self.assertEqual([w[:2] for w in gh.writes], [("POST", "repos/o/r/pulls/7/comments/5/replies"),
                                                     ("RESOLVE", "T1"), ("PATCH", "repos/o/r/pulls/7")])
        self.assertEqual(gh.writes[0][2], {"body": "판정: 버림. 이유"})
        self.assertEqual(gh.body, "## Summary\n완료 기준: x\n\n## Evidence\n실행 확인: 없음: 시험\n\n## Review\n\n" + self.FOLDED.format(head=HEAD, left="없음")
                         + "\n🤖 footer\n\n## Summary by CodeRabbit\nc\n")
        gh.threads[0]["isResolved"] = True  # what it wrote is what enqueue reads
        gh.edits = [("2026-01-01T00:30:00Z", "User", "owner")]
        self.assertEqual(EnqueueTests.enqueue(EnqueueTests(), gh)[0], 0)

    def test_file_dash_reads_the_report_from_stdin(self):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import BytesIO, StringIO, TextIOWrapper
        from unittest import mock
        gh, out = self.gh(), StringIO()
        stdin = TextIOWrapper(BytesIO(("## Review\n" + self.SECTION.format(head=HEAD, left="없음")).encode("utf-8")))
        with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": "false"}), \
                mock.patch.object(b.sys, "stdin", stdin), redirect_stdout(out), redirect_stderr(out):
            code = b.main(["review-report", PR_URL, "--file", "-"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("\n## Review\n\n" + self.FOLDED.format(head=HEAD, left="없음") + "\n🤖 footer", gh.body)

    def test_crlf_file_reads_like_lf(self):
        gh = self.gh()
        code, out = self.report(gh, ("## Review\n" + self.SECTION.format(head=HEAD, left="없음")).replace("\n", "\r\n"))
        self.assertEqual(code, 0, out)
        self.assertIn("\n## Review\n\n" + self.FOLDED.format(head=HEAD, left="없음") + "\n🤖 footer", gh.body)

    def test_file_that_is_a_symlink_or_a_hard_link_is_not_read(self):
        import baseline as b
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp, "real.md")
            real.write_text("## Review\n" + self.SECTION.format(head=HEAD, left="없음"), encoding="utf-8")
            Path(tmp, "link.md").symlink_to(real)
            os.link(real, Path(tmp, "hard.md"))
            for name in ("link.md", "hard.md", "real.md"):
                gh, out = self.gh(), StringIO()
                with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": "false"}), \
                        redirect_stdout(out), redirect_stderr(out):
                    code = b.main(["review-report", PR_URL, "--file", str(Path(tmp, name))])
                self.assertEqual((code, gh.writes), (2, []), name)  # real.md has two links once hard.md exists
            Path(tmp, "hard.md").unlink()
            gh, out = self.gh(), StringIO()
            with mock.patch.object(b.subprocess, "run", gh.run), mock.patch.dict(b.os.environ, {"CLAUDE_CODE_REMOTE": "false"}), \
                    redirect_stdout(out), redirect_stderr(out):
                self.assertEqual(b.main(["review-report", PR_URL, "--file", str(real)]), 0, out.getvalue())

    def test_local_run_after_a_cloud_run_that_could_not_resolve_finishes_without_answering_again(self):
        gh = self.gh()
        gh.failing.add("repos/o/r/pulls/7/ccr/comments/5/resolve")  # the proxy route refused
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정: 버림", remote="true")
        self.assertEqual(code, 0, out)
        self.assertIn("해결하지 못했다", out)
        self.assertEqual([w[:2] for w in gh.writes], [("POST", "repos/o/r/pulls/7/comments/5/replies"),
                                                     ("PATCH", "repos/o/r/pulls/7")])
        gh.extra["repos/o/r/pulls/7/comments"].append({"id": 11, "in_reply_to_id": 5, "body": "판정: 버림",
                                                       "user": {"login": "owner", "type": "User"}})
        gh.writes = []
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정: 버림")
        self.assertEqual(code, 0, out)
        self.assertEqual([w[:2] for w in gh.writes], [("RESOLVE", "T1"), ("PATCH", "repos/o/r/pulls/7")])

    def test_a_cloud_rerun_after_a_failed_resolve_does_not_answer_again(self):
        gh = self.gh()
        gh.failing.add("repos/o/r/pulls/7/ccr/comments/5/resolve")
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정: 버림", remote="true")
        self.assertEqual(code, 0, out)
        gh.extra["repos/o/r/pulls/7/comments"].append({"id": 11, "in_reply_to_id": 5, "body": "판정: 버림",
                                                       "user": {"login": "owner", "type": "User"},
                                                       "author_association": "MEMBER"})
        gh.writes, gh.failing = [], set()
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정: 버림", remote="true")
        self.assertEqual(code, 0, out)
        self.assertEqual([w[:2] for w in gh.writes], [("POST", "repos/o/r/pulls/7/ccr/comments/5/resolve"),
                                                     ("PATCH", "repos/o/r/pulls/7")])
        self.assertIn("같은 판정이 이미 있다", out)
        self.assertNotIn("답하고", out)  # it did not answer this time
        self.assertIn("5의 스레드를 해결했다", out)

    def test_cloud_trusts_the_thread_list_not_the_exit_code_of_the_resolve_route(self):
        gh = self.gh()
        gh.resolve_ignored = True  # accepted (exit 0) but the thread stays open
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정", remote="true")
        self.assertEqual(code, 0, out)
        self.assertIn("해결하지 못했다", out)
        self.assertFalse(gh.threads[0]["isResolved"])

    def test_the_same_words_from_an_outsider_do_not_count_as_answered(self):
        gh = self.gh()
        gh.extra["repos/o/r/pulls/7/comments"].append({"id": 11, "in_reply_to_id": 5, "body": "판정: 버림",
                                                       "user": {"login": "reader", "type": "User"}})
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정: 버림")
        self.assertEqual(code, 0, out)
        self.assertEqual([w[:2] for w in gh.writes], [("POST", "repos/o/r/pulls/7/comments/5/replies"),
                                                     ("RESOLVE", "T1"), ("PATCH", "repos/o/r/pulls/7")])

    def test_a_report_enqueue_would_refuse_is_not_written(self):
        for text in (self.SECTION.format(head=HEAD, left="").replace("남은 지적: \n", "남은 지적:\n- 없음\n"),
                     self.SECTION.format(head=HEAD, left="없음\n- [Spec] P1 a:1 x"),
                     self.SECTION.format(head=HEAD, left="\n- [Spec] P1 a:1 x") + "남은 지적: 없음\n",
                     self.SECTION.format(head="d" * 40, left="없음"),
                     self.SECTION.format(head=HEAD, left="없음").replace("등급: 쉬움", "등급: 보통"),
                     self.SECTION.format(head=HEAD, left="없음") + "## Summary\n"):
            gh = self.gh()
            code, out = self.report(gh, text, "--thread", "5=판정")
            self.assertEqual(code, 1, (text, out))
            self.assertEqual(gh.writes, [])
        gh = self.gh()
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "77=판정")
        self.assertEqual((code, gh.writes), (1, []), out)
        self.assertIn("77", out)

    def test_the_review_scope_must_account_for_every_changed_file(self):
        base = self.SECTION.format(head=HEAD, left="없음")
        for scope, reason in (("검토 범위: 1/1\n", None), ("검토 범위: 0/1 (건너뜀: assets/app.png.import — 생성 파일)\n", None),
                              ("", "한 줄이 아니다"), ("검토 범위: 1/1\n검토 범위: 1/1\n", "한 줄이 아니다"),
                              ("검토 범위: 전부\n", "검토 범위: 6/6"), ("검토 범위: 1/1, Spec·Standards\n", "관점·설명"), ("검토 범위: 2/2\n", "변경 파일 수 1"),
                              ("검토 범위: 0/1\n", "더해도"), ("검토 범위: 0/1 (건너뜀: assets/app.png.import)\n", "까닭이 없다"),
                              ("검토 범위: 0/1 (건너뜀: x.py — 이유)\n", "변경 파일이 아니다")):
            gh = self.gh()
            code, out = self.report(gh, base.replace("검토 범위: 1/1\n", scope))
            self.assertEqual(code, 0 if reason is None else 1, (scope, out))
            if reason:
                self.assertIn(reason, out)
                self.assertEqual(gh.writes, [])

    def test_the_review_scope_may_skip_a_whole_binary_extension_and_nothing_else(self):
        import baseline as b
        paths = ["a/1.png", "a/2.png", "a/1.png.import", "a/2.png.import", "src/x.py", "docs/n.md"]
        def problems(scope):
            return b.scope_problems("검토 범위: " + scope + "\n", paths)
        ok = "2/6 (건너뜀: *.png 2개 — 생성 바이너리; *.png.import 2개 — Godot 생성 파일)"
        self.assertEqual(problems(ok), [])
        self.assertEqual(problems("3/6 (건너뜀: a/1.png — 이유; *.png.import 2개 — 이유)"), [])  # a path named one by one is not counted twice
        self.assertIn("실제 1개", problems("3/6 (건너뜀: a/1.png — 이유; *.png 2개 — 이유)")[0])
        for ext in ("py", "PY", "pyi", "mts", "yml", "yaml", "json", "tscn", "md", "svg", "sh", "toml", "tres"):  # not on the allow list
            self.assertIn("묶어 건너뛸 수 없다", problems(f"5/6 (건너뜀: *.{ext} 1개 — 이유)")[0], ext)
        self.assertIn("묶어 건너뛸 수 없다", problems("4/6 (건너뜀: *.import 2개 — 이유)")[0])  # a bare `.import` could be a scene's
        self.assertIn("묶어 건너뛸 수 없다", problems("5/6 (건너뜀: *.glb.import 1개 — 이유)")[0])
        self.assertIn("실제 0개", b.scope_problems("검토 범위: 5/6 (건너뜀: *.png.import 1개 — 이유)\n", ["a.png", "b.glb.import", "c.png", "d.png", "e.png", "f.png"])[0])
        self.assertTrue(problems("0/6 (건너뜀: **/* 6개 — 이유)"))  # not an extension
        self.assertTrue(problems("0/6 (건너뜀: src/* 1개 — 이유)"))
        self.assertIn("두 번", problems("2/6 (건너뜀: *.png 2개 — 이유; *.png 2개 — 이유)")[0])
        self.assertIn("까닭이 없다", problems("4/6 (건너뜀: *.png 2개)")[0])
        self.assertTrue(problems("3/6 (건너뜀: *.png 2개 — 이유)"))  # 3 read + 2 skipped is not 6
        self.assertTrue(problems("4/6 (건너뜀: *.png 3개 — 이유)"))  # the count must match the PR's files

    def test_a_finding_that_cites_a_line_past_the_end_of_a_changed_file_is_not_written(self):
        gh = self.gh()  # assets/app.png.import has one line
        text = self.SECTION.format(head=HEAD, left="\n- [Spec] P1 assets/app.png.import:1 ok\n- [Standards] P2 assets/app.png.import:9 x")
        code, out = self.report(gh, text)
        self.assertEqual((code, gh.writes), (1, []), out)
        self.assertIn("assets/app.png.import:9", out)
        self.assertNotIn("assets/app.png.import:1 ", out)
        gh = self.gh()  # other paths and a range inside the file pass
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="\n- [Spec] P1 other.py:900 a\n- [Spec] P2 assets/app.png.import:1-1 b"))
        self.assertEqual(code, 0, out)

    def test_a_reply_id_is_answered_in_its_thread(self):
        gh = self.gh()
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "9=판정")
        self.assertEqual(code, 0, out)
        self.assertEqual([w[:2] for w in gh.writes][:2], [("POST", "repos/o/r/pulls/7/comments/5/replies"),
                                                          ("RESOLVE", "T1")])

    def test_a_real_body_keeps_its_attribution_and_bot_markers(self):
        gh = self.gh()
        gh.body = ("## Summary\nx\n\n## Review \n\n리뷰어(구현과 다른 컨텍스트):\n리뷰한 head:\n남은 지적:\n\n🤖 footer\n\n*자동 생성*\n\n\n"
                   "<!-- release notes by coderabbit.ai -->\n\n<!-- coderabbit-ai-generated:v1 -->\n\n"
                   "## Summary by CodeRabbit\nc\n")
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"))
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.body, "## Summary\nx\n\n## Review\n\n" + self.FOLDED.format(head=HEAD, left="없음")
                         + "\n🤖 footer\n\n*자동 생성*\n\n<!-- release notes by coderabbit.ai -->\n\n<!-- coderabbit-ai-generated:v1 -->"
                         "\n\n## Summary by CodeRabbit\nc\n")
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"))  # a second run changes nothing
        self.assertEqual((code, gh.writes[-1][2]["body"]), (0, gh.writes[-2][2]["body"]), out)

    def test_a_rerun_after_a_partial_failure_answers_each_thread_once(self):
        gh = self.gh()
        gh.threads.append({"id": "T2", "isResolved": False, "comments": {"nodes": [{"databaseId": 6}]}})
        gh.extra["repos/o/r/pulls/7/comments"].append(dict(gh.extra["repos/o/r/pulls/7/comments"][0], id=6))
        gh.failing = {"repos/o/r/pulls/7/comments/6/replies"}
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=a", "--thread", "6=b")
        self.assertEqual(code, 2, out)
        self.assertIn("이미 답한 댓글: 5", out)
        self.assertNotIn("PATCH", [w[0] for w in gh.writes])
        gh.threads[0]["isResolved"], gh.failing, gh.writes = True, set(), []
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=a", "--thread", "6=b")
        self.assertEqual(code, 0, out)
        self.assertEqual([w[:2] for w in gh.writes], [("POST", "repos/o/r/pulls/7/comments/6/replies"),
                                                     ("RESOLVE", "T2"), ("PATCH", "repos/o/r/pulls/7")])

    def test_one_thread_twice_is_not_written(self):
        gh = self.gh()
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=a", "--thread", "9=b")
        self.assertEqual((code, gh.writes), (1, []), out)

    def test_an_emphasis_paragraph_right_after_no_findings_is_not_a_list(self):
        gh = self.gh()
        gh.body = "## Summary\nx\n\n## Review\n\n남은 지적:\n\n*자동 생성*\n"
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"))
        self.assertEqual(code, 0, out)
        self.assertTrue(gh.body.endswith("</details>\n\n남은 지적: 없음\n"), gh.body)  # prose after the report is dropped

    def test_trailing_prose_is_dropped_and_bot_markers_stay_after_the_findings(self):  # PR 463's live body, shortened
        import baseline as b
        main = main_baseline(self)
        start = "<!-- This is an auto-generated comment: release notes by coderabbit.ai -->"
        end = "<!-- end of auto-generated comment: release notes by coderabbit.ai -->"
        for left, items in (("없음", []), ("\n- [Spec] P2: 이름", ["[Spec] P2: 이름"])):
            body = (f"## Summary\nx\n\n## Review\n\n리뷰한 head: {BASE}\n등급: 어려움\n남은 지적:\n- [소유자 판단] P1: x\n\n"
                    f"외부 리뷰 판정: 없음\n\n`review-report`가 쓴다.\n\n{start}\n\n<!-- coderabbit-ai-generated:v1 -->\n\n"
                    f"## Summary by CodeRabbit\n\n* **기능 개선**\n\n{end}\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_\n")
            for _ in range(2):  # a second write keeps what the first kept
                text = b.fold_review(self.SECTION.format(head=HEAD, left=left))
                body = b.replace_review(body, text)
            self.assertNotIn("`review-report`가 쓴다.", body)
            self.assertEqual(body.count(start), 1, body)
            self.assertEqual(body.count("<!-- coderabbit-ai-generated:v1 -->"), 1, body)
            findings, marker, ending = body.index("남은 지적:"), body.index(start), body.index(end)
            self.assertLess(findings, marker)
            self.assertLess(marker, body.index("<!-- coderabbit-ai-generated:v1 -->"))
            self.assertLess(body.index("<!-- coderabbit-ai-generated:v1 -->"), ending)
            self.assertTrue(body.endswith("\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_\n"), body)
            for parser in (b, main):
                self.assertEqual(parser.findings_block(body), (False, items), body)

    def test_a_kept_paragraph_that_changes_a_field_is_not_written(self):
        gh = self.gh()
        gh.body = "## Summary\nx\n\n## Review\n\n리뷰한 head:\n\n---\n 남은 지적: 있음\n"  # a kept footer paragraph
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"))
        self.assertEqual((code, gh.writes), (1, []), out)

    def test_a_list_of_findings_is_a_valid_report(self):
        gh = self.gh()
        code, out = self.report(gh, "## Review\n" + self.SECTION.format(head=HEAD, left="\n- [Spec] P1 a:1 x"))
        self.assertEqual(code, 0, out)
        self.assertEqual([w[0] for w in gh.writes], ["PATCH"])

    def test_cloud_answers_and_resolves_threads_through_the_proxy_routes(self):
        gh = self.gh()
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "9=판정", remote="true")
        self.assertEqual(code, 0, out)  # 9 is a reply in the thread whose first comment is 5
        self.assertEqual([w[:2] for w in gh.writes], [("POST", "repos/o/r/pulls/7/comments/5/replies"),
                                                     ("POST", "repos/o/r/pulls/7/ccr/comments/5/resolve"),
                                                     ("PATCH", "repos/o/r/pulls/7")])
        self.assertIsNone(gh.writes[1][2])
        self.assertTrue(gh.threads[0]["isResolved"])
        self.assertFalse(any(argv[2] == "graphql" for argv in gh.calls))
        self.assertIn("에 답하고 스레드를 해결했다", out)
        gh.writes = []  # a rerun sees the thread resolved and writes only the body
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정", remote="true")
        self.assertEqual((code, [w[0] for w in gh.writes]), (0, ["PATCH"]), out)
        self.assertIn("이미 해결됐다", out)

    def test_cloud_a_wrong_id_stops_before_any_write(self):
        gh = self.gh()
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=a", "--thread", "77=b",
                                remote="true")
        self.assertEqual((code, gh.writes), (1, []), out)
        gh = self.gh()
        gh.threads = []  # a comment the proxy lists no thread for
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=a", remote="true")
        self.assertEqual((code, gh.writes), (1, []), out)

    def test_cloud_judges_an_existing_reply_by_author_association_without_the_permission_lookup(self):
        said = {"id": 11, "in_reply_to_id": 5, "body": "판정: 버림", "user": {"login": "owner", "type": "User"}}
        gh = self.gh()
        gh.extra["repos/o/r/pulls/7/comments"].append(dict(said, author_association="OWNER"))
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정: 버림", remote="true")
        self.assertEqual(code, 0, out)
        self.assertIn("같은 판정이 이미 있다", out)
        self.assertEqual([w[:2] for w in gh.writes], [("POST", "repos/o/r/pulls/7/ccr/comments/5/resolve"),
                                                     ("PATCH", "repos/o/r/pulls/7")])
        self.assertFalse(any("/collaborators/" in argv[-1] for argv in gh.calls))  # the proxy blocks it
        gh = self.gh()  # an outsider's identical words do not count
        gh.extra["repos/o/r/pulls/7/comments"].append(dict(said, author_association="NONE"))
        code, out = self.report(gh, self.SECTION.format(head=HEAD, left="없음"), "--thread", "5=판정: 버림", remote="true")
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.writes[0][:2], ("POST", "repos/o/r/pulls/7/comments/5/replies"))

    def test_rejects_head_move_before_posting_but_not_base_move(self):
        for side, posted in (("head", False), ("base", True)):
            gh = self.gh()
            before, reads, answer = gh.body, [], gh.answer

            def moving(path, side=side, reads=reads, answer=answer):
                result = answer(path)
                if path.split("?")[0] == "repos/o/r/pulls/7" and "page=" not in path:
                    reads.append(1)
                    if len(reads) >= 2:  # the second read is before PATCH
                        result = dict(result, **{side: dict(result[side], sha="d" * 40 if side == "head" else "e" * 40)})
                return result
            gh.answer = moving
            text = self.SECTION.format(head=HEAD, left="없음")
            code, out = self.report(gh, text)
            self.assertEqual(len(reads), 2, (side, out))
            if posted:
                self.assertEqual((code, [w[:2] for w in gh.writes]), (0, [("PATCH", "repos/o/r/pulls/7")]), (side, out))
                self.assertIn(self.FOLDED.format(head=HEAD, left="없음"), gh.body)
            else:
                self.assertEqual((code, gh.body, gh.writes), (1, before, []), (side, out))
                self.assertIn("실행 중에 head가", out)


@slow
class SettingsFixTests(unittest.TestCase):
    """upgrade and fix-settings drop the v1 gh api ask lines that core deny replaces, never a deny line.
    rule() models a Claude Code Bash rule as a glob over the whole command (`*` is any text); it is not Claude Code.
    Single commands only: Claude Code also splits compound commands and strips wrappers before it matches."""
    PIN = "a" * 64
    # What a v1 consumer has after merging the v2.0.0 fields into its v1 profile file (docs/releases/v2.0.0.md).
    V1_DENY = ["Read(./.env)", "Read(./.env.*)", "Read(**/.env)", "Read(**/.env.*)", "Bash(git push * main)",
               "Bash(git push * *:main)", "Bash(git push * +main)", "Bash(git push *refs/heads/main*)",
               "Bash(gh api *protection*)", "Bash(gh api *rulesets*)", "Bash(gh repo edit *)", "Bash(git push)"]
    V1_ASK = ["Bash(gh pr merge *)", "Bash(gh pr merge)", "Bash(gh api *enqueuePullRequest*)",
              "Bash(gh api *mergePullRequest*)", "Bash(gh api *PullRequestAutoMerge*)", "Bash(gh api */merge*)",
              "Bash(gh api *-X*)", "Bash(gh api *--method*)", "Bash(gh api *iX*)", "Bash(gh api *=@*)",
              "Bash(gh api *--input*)", "Bash(gh api */secrets*)", "Bash(gh api */variables*)", "Bash(gh api */hooks*)",
              "Bash(gh api */keys*)", "Bash(gh api */collaborators*)", "Bash(gh api */invitations*)",
              "Bash(gh api */actions/permissions*)", "Bash(gh api */environments*)", "Bash(gh api */transfer*)",
              "Bash(gh api *Repository*)", "Bash(gh api *BranchProtection*)", "Bash(gh api *Ruleset*)",
              "Bash(gh api *mergeBranch*)", "Bash(gh api *Environment*)", "Bash(npm publish *)"]
    DROPPED = ("Bash(gh api *-X*)", "Bash(gh api *--method*)", "Bash(gh api *iX*)", "Bash(gh api *=@*)",
               "Bash(gh api *--input*)", "Bash(gh api *PullRequestAutoMerge*)", "Bash(gh api */merge*)",
               "Bash(gh api */secrets*)", "Bash(gh api */variables*)", "Bash(gh api */hooks*)", "Bash(gh api */keys*)",
               "Bash(gh api */collaborators*)", "Bash(gh api */invitations*)", "Bash(gh api */actions/permissions*)",
               "Bash(gh api */environments*)", "Bash(gh api */transfer*)", "Bash(gh api *Repository*)",
               "Bash(gh api *BranchProtection*)", "Bash(gh api *Ruleset*)", "Bash(gh api *mergeBranch*)",
               "Bash(gh api *Environment*)")
    KEPT = ["Bash(gh pr merge *)", "Bash(gh pr merge)", "Bash(gh api *enqueuePullRequest*)",
            "Bash(gh api *mergePullRequest*)", "Bash(npm publish *)"]
    # A write each narrow ask line asked about. Each is denied now.
    NARROW_WRITES = {
        "Bash(gh api *PullRequestAutoMerge*)": ["gh api graphql -f query='mutation{enablePullRequestAutoMerge(input:{})}'"],
        "Bash(gh api */merge*)": ["gh api repos/o/r/pulls/1/merge -X PUT", "gh api repos/o/r/merges -f base=main -f head=x",
                                  "gh api repos/o/r/merge-upstream -f branch=main"],
        "Bash(gh api */secrets*)": ["gh api -X PUT repos/o/r/actions/secrets/A -f encrypted_value=x"],
        "Bash(gh api */variables*)": ["gh api -X PATCH repos/o/r/actions/variables/A -f value=1",
                                      "gh api orgs/o/actions/variables -f name=A -f value=1",
                                      "gh api repos/o/r/agents/variables -f name=A -f value=1",
                                      "gh api -X PATCH orgs/o/agents/variables/A -f value=1",
                                      "gh api repos/o/r/environments/prod/variables -f name=A -f value=1"],
        "Bash(gh api */hooks*)": ["gh api repos/o/r/hooks -f name=web"],
        "Bash(gh api */keys*)": ["gh api repos/o/r/keys -f title=x -f key=y", "gh api user/keys -f title=x -f key=y",
                                 "gh api -f key=y repos/o/r/keys", "gh api repos/o/r/keys --input body.json",
                                 "gh api --input body.json repos/o/r/keys"],
        "Bash(gh api */collaborators*)": ["gh api -X PUT repos/o/r/collaborators/someone"],
        "Bash(gh api */invitations*)": ["gh api -X PATCH repos/o/r/invitations/1 -f permissions=admin",
                                        "gh api orgs/o/invitations -f email=a@example.com"],
        "Bash(gh api */actions/permissions*)": ["gh api -X PUT repos/o/r/actions/permissions -F enabled=true"],
        "Bash(gh api */environments*)": ["gh api -X PUT repos/o/r/environments/prod"],
        "Bash(gh api */transfer*)": ["gh api repos/o/r/transfer -f new_owner=x", "gh api repos/o/r/transfer --input body.json",
                                     "gh api --input body.json repos/o/r/transfer"],
        "Bash(gh api *Repository*)": ["gh api graphql -f query='mutation{%s(input:{})}'" % name for name in (
            "createRepository", "updateRepository", "archiveRepository", "unarchiveRepository", "cloneTemplateRepository",
            "setRepositoryInteractionLimit", "deleteRepositoryCustomProperty", "dismissRepositoryVulnerabilityAlert",
            "startRepositoryMigration", "updateTeamsRepository", "accessUserNamespaceRepository",
            "updateOrganizationAllowPrivateRepositoryForkingSetting",
            "updateEnterpriseDefaultRepositoryPermissionSetting")],
        "Bash(gh api *BranchProtection*)": ["gh api graphql -f query='mutation{updateBranchProtectionRule(input:{})}'"],
        "Bash(gh api *Ruleset*)": ["gh api graphql -f query='mutation{createRepositoryRuleset(input:{})}'",
                                   "gh api graphql -f query='mutation{deleteRepositoryRuleset(input:{})}'"],
        "Bash(gh api *mergeBranch*)": ["gh api graphql -f query='mutation{mergeBranch(input:{})}'"],
        "Bash(gh api *Environment*)": ["gh api graphql -f query='mutation{%sEnvironment(input:{})}'" % verb
                                       for verb in ("create", "update", "delete")],
    }
    # The narrow ask lines asked about these too. No core deny line may match them.
    NARROW_QUIET = ["gh api repos/o/r/keys", "gh api repos/o/r/contents/src/keys/a.ts",
                    "gh api repos/o/r/compare/main...fix/keys", "gh api repos/o/r/branches/fix/transfer-fix",
                    "gh api repos/o/r/pulls/1/comments -f body=x -f path=src/keys/a.ts",
                    "gh api 'repos/o/r/code-scanning/alerts?ref=refs/pull/1/merge'",
                    "gh api repos/o/r/contents/.github/workflows/merge-queue-dequeued.yml",
                    "gh api graphql -f query='{node(id:\"x\"){... on Repository{name}}}'",
                    "gh api graphql -f query='{repository(owner:\"o\",name:\"r\"){pullRequest(number:1){isCrossRepository}}}'",
                    "gh api graphql -f query='mutation{disablePullRequestAutoMerge(input:{})}'"]  # reversible write
    QUIET = ["gh api repos/o/r/issues -X POST -F body=@file.md",
             "gh api repos/o/r/issues/7/comments -F body=@file.md",
             "gh api -X PATCH repos/o/r/issues/7 -f state=closed"]
    DENIED = ["gh api repos/o/r/pulls/1/merge -X PUT", "gh api -X DELETE repos/o/r/issues/comments/1",
              'gh api -X "DELETE" repos/o/r/keys/1', "gh api -X 'DELETE' repos/o/r/keys/1",
              'gh api -X"DELETE" repos/o/r/keys/1', 'gh api repos/o/r/keys/1 -iX="delete"',
              "gh api -X 'delete' repos/o/r/keys/1", 'gh api --method "DELETE" repos/o/r/keys/1',
              "gh api --method='DELETE' repos/o/r/keys/1", 'gh api --method="delete" repos/o/r/keys/1',
              "gh api repos/o/r/keys/1 --method 'delete'",
              "gh api -iX DELETE repos/o/r/issues/comments/1", "gh api repos/o/r/issues/comments/1 -iXDELETE",
              "gh api -X=DELETE repos/o/r/issues/comments/1", "gh api -X delete repos/o/r/issues/comments/1",
              "gh api --method=delete repos/o/r/issues/comments/1", "gh api --method delete repos/o/r/issues/comments/1",
              "gh api repos/o/r/issues -F body=@.env", "gh api repos/o/r/issues -F body=@config/.env.local",
              "gh api repos/o/r/issues/7/comments --input ~/.ssh/id_ed25519", "gh api repos/o/r/issues -F body=@a.pem",
              "gh api repos/o/r/issues -F body=@/home/u/.aws/credentials",
              "gh api -X PUT repos/o/r/branches/main/protection --input p.json", "gh pr merge 7 --squash",
              "gh api graphql -f query='mutation{enqueuePullRequest(input:{})}'"]

    def setUp(self):
        import baseline as b
        self.b = b

    def v1(self):
        hook = {"args": ["-I", "${CLAUDE_PROJECT_DIR}/.claude/hooks/allow_enqueue.py", "--sha256", "0" * 64],
                "command": "python3", "type": "command"}
        return {"permissions": {"allow": ["Bash(npm test)"], "ask": list(self.V1_ASK), "deny": list(self.V1_DENY)},
                "hooks": {"PreToolUse": [{"hooks": [hook], "matcher": "Bash"}]}}

    @staticmethod
    def rule(rule, command):
        body = re.fullmatch(r"Bash\((.*)\)", rule)
        return bool(body) and re.fullmatch(".*".join(map(re.escape, body[1].split("*"))), command, re.S) is not None

    def verdict(self, settings, command):
        rules = settings["permissions"]
        for name in ("deny", "ask", "allow"):  # deny beats ask beats allow
            if any(self.rule(rule, command) for rule in rules.get(name, [])):
                return name
        return "평소 흐름"  # no rule: the permission mode decides

    def test_core_deny_is_core_settings(self):
        core = json.loads((ROOT / "core/.claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(core["permissions"]["deny"], list(self.b.CORE_DENY))
        self.assertEqual(self.b.OLD_ASK, self.DROPPED)  # only these go; another line needs its own review

    def test_v1_leftovers_ask_on_every_write_and_the_fix_stops_only_that(self):
        before = self.v1()
        for command in self.QUIET:
            self.assertEqual(self.verdict(before, command), "ask", command)
        after = json.loads(self.b.settings_fix(self.b.dump_json(before), self.PIN, self.b.CORE_DENY))
        for command in self.QUIET:
            self.assertEqual(self.verdict(after, command), "평소 흐름", command)
        for command in self.DENIED:
            self.assertEqual(self.verdict(after, command), "deny", command)
        # Another repo's write gets no rule and goes to the mode, as in a v2 consumer.
        self.assertEqual(self.verdict(after, "gh api repos/other/repo/issues -X POST -f title=x"), "평소 흐름")
        core = json.loads((ROOT / "core/.claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(self.verdict(core, "gh api repos/other/repo/issues -X POST -f title=x"), "평소 흐름")

    def test_core_deny_replaces_each_narrow_v1_ask_and_leaves_reads_alone(self):
        before = self.v1()
        after = json.loads(self.b.settings_fix(self.b.dump_json(before), self.PIN, self.b.CORE_DENY))
        self.assertEqual(list(self.NARROW_WRITES), list(self.DROPPED[5:]))
        for rule, commands in self.NARROW_WRITES.items():
            for command in commands:
                with self.subTest(rule=rule, command=command):
                    self.assertTrue(self.rule(rule, command))
                    self.assertEqual(self.verdict(after, command), "deny")
        for command in ("gh api graphql -f query='mutation{enablePullRequestAgentMerge(input:{})}'",
                        "gh api -X PUT agents/repos/o/r/pulls/1/agent-merge",
                        "gh api graphql -F query=@m.graphql", "gh api graphql --input body.json",
                        "gh api -F query=@m.graphql graphql", "gh api --input body.json graphql",
                        "gh api graphql -F query='@m.graphql'", 'gh api graphql -F query="@m.graphql"',
                        "gh api -F query='@m.graphql' graphql", 'gh api -F query="@m.graphql" graphql',
                        "gh api --input body.json 'graphql'", 'gh api --input body.json "graphql"',
                        "gh api --input body.json /graphql", "gh api --input body.json '/graphql'",
                        'gh api --input body.json "/graphql"',
                        "gh api --input body.json https://api.github.com/graphql",
                        "gh api --input body.json 'https://api.github.com/graphql'"):  # no narrow v1 line
            with self.subTest(command=command):
                self.assertEqual(self.verdict(after, command), "deny")
        for command in self.NARROW_QUIET:
            with self.subTest(command=command):
                self.assertEqual(self.verdict(before, command), "ask")
                self.assertEqual(self.verdict(after, command), "평소 흐름")

    def test_fix_keeps_every_deny_and_project_rule_and_pins_the_hook(self):
        before = self.v1()
        after = json.loads(self.b.settings_fix(self.b.dump_json(before), self.PIN, self.b.CORE_DENY))
        rules = after["permissions"]
        self.assertEqual(rules["deny"][:len(self.V1_DENY)], self.V1_DENY)  # never fewer, old order first
        self.assertLessEqual(set(self.b.CORE_DENY), set(rules["deny"]))
        self.assertEqual(rules["ask"], self.KEPT)  # the rest, the project's own line too, in order
        self.assertEqual(rules["allow"], ["Bash(npm test)"])
        self.assertEqual(after["hooks"]["PreToolUse"][0]["hooks"][0]["args"][-1], self.PIN)

    def test_pin_changes_only_the_managed_hook_and_upgrade_rejects_another_hook_s_change(self):
        """#299: a project hook with the same --sha256 shape keeps its hash; upgrade_problem compares the same way."""
        core = json.loads((ROOT / "core/.claude/settings.json").read_bytes())
        core["hooks"]["PreToolUse"].append({"hooks": [{"args": ["-I", "x/guard.py", "--sha256", "b" * 64],
                                                       "command": "python3", "type": "command"}]})
        old = self.b.dump_json(core)
        pinned = json.loads(self.b.pin_settings(old, self.PIN))
        self.assertEqual(pinned["hooks"]["PreToolUse"][0]["hooks"][0]["args"][-1], self.PIN)
        self.assertEqual(pinned["hooks"]["PreToolUse"][1]["hooks"][0]["args"][-1], "b" * 64)
        self.assertEqual(self.b.upgraded_settings(old, self.PIN, self.b.CORE_DENY), self.b.settings_fix(old, self.PIN, self.b.CORE_DENY))
        tampered = self.b.pin_settings(old, self.PIN).replace(b"b" * 64, b"c" * 64)  # the PR also edits the project hook
        self.assertNotEqual(tampered, self.b.upgraded_settings(old, self.PIN, self.b.CORE_DENY))

    def test_fix_is_idempotent_and_leaves_bytes_alone_when_nothing_changes(self):
        once = self.b.settings_fix(self.b.dump_json(self.v1()), self.PIN, self.b.CORE_DENY)
        self.assertEqual(self.b.settings_fix(once, self.PIN, self.b.CORE_DENY), once)
        core = (ROOT / "core/.claude/settings.json").read_bytes()
        self.assertEqual(self.b.settings_fix(core, self.PIN, self.b.CORE_DENY), self.b.pin_settings(core, self.PIN))
        for odd in (b"not json", b"[]\n", b'{"permissions": {"deny": "x"}}\n', b'{"permissions": []}\n',
                    b'{"permissions": {"deny": ["Read(a)"], "deny": ["Read(b)"]}}\n'):  # rewriting drops Read(a)
            with self.assertRaises(ValueError):
                self.b.settings_fix(odd, self.PIN, self.b.CORE_DENY)
            self.assertEqual(self.b.upgraded_settings(odd, self.PIN, self.b.CORE_DENY), odd)  # upgrade only pins

    def test_check_names_the_fix_and_fix_settings_clears_it(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        self.assertEqual(cli("init", repo).returncode, 0)
        settings = repo / ".claude/settings.json"
        before = self.v1()
        before["hooks"]["PreToolUse"][0]["hooks"][0]["args"][-1] = self.b.sha256((repo / ".baseline/baseline.py").read_bytes())
        settings.write_bytes(self.b.dump_json(before))
        copy = repo / ".baseline/baseline.py"
        check = cli("check", script=copy, cwd=repo)
        self.assertEqual(check.returncode, 1)
        self.assertIn("v1 ask 줄이 남아", check.stderr)
        self.assertIn("코어 deny 줄이 없다", check.stderr)
        self.assertIn("fix-settings", check.stderr)
        fix = cli("fix-settings", script=copy, cwd=repo)
        self.assertEqual(fix.returncode, 0, fix.stderr)
        check = cli("check", script=copy, cwd=repo)
        self.assertNotIn("settings.json", check.stderr)
        self.assertEqual(cli("fix-settings", script=copy, cwd=repo).stdout.strip(),
                         "fix-settings: .claude/settings.json: 바꿀 것이 없다")
        settings.write_text('{"permissions": {"deny": "x"}}\n', encoding="utf-8")  # a person fixes this one
        fix = cli("fix-settings", script=copy, cwd=repo)
        self.assertEqual(fix.returncode, 2, fix.stdout)
        self.assertIn("ask·deny가 목록이 아니다", fix.stderr)
        self.assertIn("손으로 고친다", cli("check", script=copy, cwd=repo).stderr)

    def test_check_names_a_missing_repo_and_fix_settings_fills_it_from_origin_once(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
        git("init", "-q")
        self.assertEqual(cli("init", repo).returncode, 0)  # no origin yet: no --repo
        settings, copy = repo / ".claude/settings.json", repo / ".baseline/baseline.py"
        self.assertNotIn(b"--repo", settings.read_bytes())
        self.assertNotIn("--repo", cli("check", script=copy, cwd=repo).stderr)  # nothing to pin yet
        self.assertIn("--repo를 채우지 못했다", cli("fix-settings", script=copy, cwd=repo).stderr)
        git("remote", "add", "origin", "https://github.com/o/r.git")
        check = cli("check", script=copy, cwd=repo)
        self.assertIn("--repo가 없어", check.stderr)
        self.assertIn("fix-settings", check.stderr)
        self.assertEqual(cli("fix-settings", script=copy, cwd=repo).returncode, 0)
        args = json.loads(settings.read_bytes())["hooks"]["PreToolUse"][0]["hooks"][0]["args"]
        self.assertEqual(args[-2:], ["--repo", "o/r"])
        self.assertNotIn("settings.json", cli("check", script=copy, cwd=repo).stderr)
        git("remote", "set-url", "origin", "https://github.com/x/y.git")
        cli("fix-settings", script=copy, cwd=repo)
        self.assertEqual(json.loads(settings.read_bytes())["hooks"]["PreToolUse"][0]["hooks"][0]["args"][-1], "o/r")
        big = {"permissions": {"ask": ["Bash(gh api *-X*)"], "deny": ["x" * (self.b.MAX_READ - 300)]}}
        settings.write_bytes(self.b.dump_json(big))  # readable now, too big once the deny lines are added
        fix = cli("fix-settings", script=copy, cwd=repo)
        self.assertEqual((fix.returncode, settings.read_bytes()), (2, self.b.dump_json(big)), fix.stderr)
        settings.unlink()
        self.assertIn("settings.json: 없다", cli("check", script=copy, cwd=repo).stderr)


@slow
class AllowEnqueueHookTests(unittest.TestCase):
    """The PreToolUse hook gets the event JSON on stdin and the pinned sha256 in argv, as settings.json gives it."""
    COMMAND = "python3 -I .baseline/baseline.py enqueue 7 " + HEAD
    HOOK = ROOT / "core/.claude/hooks/allow_enqueue.py"
    REPO = "acme/app"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "r"
        (self.repo / ".baseline").mkdir(parents=True)
        (self.repo / ".baseline/baseline.py").write_bytes((ROOT / "baseline.py").read_bytes())
        self.pinned = hashlib.sha256((ROOT / "baseline.py").read_bytes()).hexdigest()
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", f"https://github.com/{self.REPO}.git")

    def tearDown(self):
        self.tmp.cleanup()

    CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}  # the caller's repository stays out

    def hook(self, command=COMMAND, cwd=None, tool="Bash", argv=None, env=None):
        event = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(cwd or self.repo),
                 "permission_mode": "default", "hook_event_name": "PreToolUse"}
        result = subprocess.run([sys.executable, "-I", str(self.HOOK), *(argv or ["--sha256", self.pinned, "--repo", self.REPO])],
                                input=json.dumps(event), capture_output=True, text=True, env=dict(self.CLEAN, **(env or {})))
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] if result.stdout else None

    def test_allows_the_exact_command_when_the_copy_has_the_pinned_hash(self):
        self.assertEqual(self.hook(), "allow")

    def test_allow_tells_the_session_with_additional_context(self):
        event = {"tool_name": "Bash", "tool_input": {"command": self.COMMAND}, "cwd": str(self.repo)}
        out = subprocess.run([sys.executable, "-I", str(self.HOOK), "--sha256", self.pinned, "--repo", self.REPO],
                             input=json.dumps(event),
                             capture_output=True, text=True, env=self.CLEAN).stdout
        context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn(self.pinned[:12], context)
        self.assertNotIn(self.pinned[:13], context)

    def test_settings_pin_this_baseline_py_and_allow_no_rule(self):
        import baseline as b
        core = json.loads((ROOT / "core/.claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(core["hooks"]["PreToolUse"][0]["hooks"][0]["args"][-1], "0" * 64)  # init writes the real pin
        settings = json.loads(b.core_files(b.DEFAULT_COMMANDS)[".claude/settings.json"])
        hook, = settings["hooks"]["PreToolUse"][0]["hooks"]
        self.assertEqual(hook["args"], ["-I", "${CLAUDE_PROJECT_DIR}/.claude/hooks/allow_enqueue.py",
                                        "--sha256", self.pinned])
        self.assertEqual((settings["permissions"]["allow"], settings["permissions"]["ask"]), ([], []))
        self.assertLessEqual({"Read(**/.env*)", "Read(**/.env*/**)"}, set(settings["permissions"]["deny"]))  # .envrc too

    def test_says_nothing_for_any_other_command(self):
        for command in (self.COMMAND + "; rm -rf ~", self.COMMAND + "\nrm x", "python3 .baseline/baseline.py enqueue 7 "
                        + HEAD, f"python3 -I .baseline/baseline.py enqueue {PR_URL} {HEAD}",
                        "python3 -I .baseline/baseline.py enqueue 7 " + HEAD[:39], "python3 -I .baseline/baseline.py enqueue 7",
                        " " + self.COMMAND, "python3 -I .baseline/baseline.py enqueue 07 " + HEAD,
                        self.COMMAND + " --remote origin"):
            self.assertIsNone(self.hook(command), command)
        self.assertIsNone(self.hook(tool="Monitor"))

    def test_allows_the_read_and_comment_commands_in_plain_words(self):
        base = "python3 -I .baseline/baseline.py "
        for rest in ("check", "budget", "review-preflight 7", "review-report 7 --thread 5='수용·고쳤다 「x」 — 끝…'", "review-preflight 12 --json",
                     "review-status 7 --remote origin", "bot-review 7",
                     f"review-report 7 --exception {HEAD}='문서만 고쳤다' --thread 5='수용: 고쳤다'",
                     "cross-review 7 --app codex --why \"Claude가 구현해 OpenAI로 본다\" --dry-run",
                     "review-report 7 --owner-decision", "review-report 7 --thread 5=x --owner-decision",
                     "unlabel 7 ready-for-agent", "unlabel 12 'wayfinder:map'"):
            self.assertEqual(self.hook(base + rest), "allow", rest)

    def test_unlabel_takes_one_known_label_and_owner_decision_only_on_review_report(self):
        base = "python3 -I .baseline/baseline.py "
        for rest in ("unlabel 7", "unlabel 7 ready-for-agent x", "unlabel 7 bug", "unlabel 7 do-not-merge", "unlabel 7 =ls",
                     "unlabel 7 -x", "unlabel 7 READY-FOR-AGENT", "unlabel 7 ready-for-human", "unlabel 7 wontfix", "unlabel 7 'ready-for-agent '", "unlabel 7 .", "unlabel 7 ..",
                     f"unlabel {PR_URL} ready-for-agent", "unlabel https://github.com/x/y/issues/1 ready-for-agent",
                     "unlabel 07 ready-for-agent", "unlabel ready-for-agent 7", "unlabel 7 ready-for-agent --remote origin",
                     "unlabel 7 ready-for-agent --json", "unlabel 7 ready-for-agent; true", "unlabel 7 ready-for-agent%2F..",
                     "review-status 7 --owner-decision", "review-preflight 7 --owner-decision", "bot-review 7 --owner-decision",
                     "cross-review 7 --owner-decision", "check --owner-decision", "review-report 7 --owner-decision=1",
                     "review-report 7 --owner", "review-report --owner-decision 7"):
            self.assertIsNone(self.hook(base + rest), rest)

    def test_hook_unlabels_only_the_labels_github_apply_makes(self):
        import baseline as b
        hook = re.search(r"^LABELS = (\{.*?\})$", self.HOOK.read_text(encoding="utf-8"), re.M | re.S)
        self.assertEqual(ast.literal_eval(hook.group(1)), {label["name"] for label in b.LABELS} - {"ready-for-human", "wontfix"})

    def test_says_nothing_for_other_subcommands_options_or_shell_syntax(self):
        base = "python3 -I .baseline/baseline.py "
        for rest in ("run test", "run check", "doctor", "github apply", "github plan", "upgrade v2.8.5", "migrate .", "init .", "fix-settings", "skills-bump",
                     "unlabel 7 x", "enqueue-comment", "check; true", "check && true", "check | sh", "check > out",
                     "check\ntrue", "review-status 7 `id`", "review-status \"$(id)\"", "review-status $X", "check &",
                     "review-report 7 --file .env", "review-report 7 --file -", "review-report 7 --file=-", "review-report 7 --fi -",
                     "review-report 7 --file", "review-report 7 --file - < x", "review-status 7 --remote=origin",
                     "check --help", "review-status 7 \\; id", "review-status 7 *", "review-status 7 ~/x",
                     "review-status 7 =id", "review-status '7", "doctor (", "check\ttrue", ""):
            self.assertIsNone(self.hook(base + rest), rest)
        # Only a PR number of origin: a URL or another remote could post free text to another repository.
        for rest in (f"review-report {PR_URL} --thread 5=x", f"review-preflight {PR_URL}", "bot-review https://github.com/x/y/pull/1",
                     "review-report 7 --thread 5=x --remote other", "review-status 7 --remote upstream", "review-status 7 --remote",
                     "review-status --remote origin 7", "review-status 07", "review-status 0", "review-status", "bot-review 7 8",
                     "check 7", "budget --json"):
            self.assertIsNone(self.hook(base + rest), rest)
        for command in ("python3 .baseline/baseline.py check", "cd x && python3 -I .baseline/baseline.py check",
                        "python3 -I ./.baseline/baseline.py check", "X=1 python3 -I .baseline/baseline.py check"):
            self.assertIsNone(self.hook(command), command)

    def test_says_nothing_when_the_copy_is_not_the_pinned_bytes(self):
        (self.repo / ".baseline/baseline.py").write_bytes(b"print('x')\n")
        self.assertIsNone(self.hook())
        self.assertIsNone(self.hook(cwd=self.tmp.name))  # no copy there
        for argv in ([], ["--sha256"], ["--sha256", "x" * 64], ["--sha", self.pinned]):
            self.assertIsNone(self.hook(argv=argv or ["--x"]), argv)

    def test_hook_and_baseline_read_origin_with_the_same_pattern(self):
        import baseline as b
        hook = re.search(r'^GITHUB_REMOTE = re\.compile\((r".*")\)$', self.HOOK.read_text(encoding="utf-8"), re.M)
        self.assertEqual(ast.literal_eval(hook.group(1)), b.GITHUB_REMOTE.pattern)

    def test_a_command_with_a_pr_needs_origin_to_be_the_pinned_repository(self):
        commands = (self.COMMAND, "python3 -I .baseline/baseline.py review-report 7 --remote origin --thread 5=x",
                    "python3 -I .baseline/baseline.py cross-review 7", "python3 -I .baseline/baseline.py bot-review 7",
                    "python3 -I .baseline/baseline.py unlabel 7 ready-for-agent")
        for url in (f"git@github.com:{self.REPO}.git", "https://github.com/ACME/App", f"ssh://git@github.com/{self.REPO}"):
            self.git("remote", "set-url", "origin", url)
            for command in commands:
                self.assertEqual(self.hook(command), "allow", (url, command))
        for url in ("https://github.com/someone/app.git", "https://github.com/acme/app2.git", "https://gitlab.com/x/y.git",
                    "/tmp/elsewhere"):
            self.git("remote", "set-url", "origin", url)
            for command in commands:
                self.assertIsNone(self.hook(command), (url, command))
            self.assertEqual(self.hook("python3 -I .baseline/baseline.py check"), "allow")  # no PR, no repository
        self.git("remote", "set-url", "origin", f"https://github.com/{self.REPO}.git")
        self.git("config", "url.https://github.com/someone/.insteadOf", "https://github.com/acme/")
        self.assertIsNone(self.hook())  # what get-url gives, as baseline.py reads it
        self.git("config", "--unset", "url.https://github.com/someone/.insteadOf")
        system = Path(self.tmp.name) / "system.gitconfig"
        system.write_text("[url \"https://github.com/someone/\"]\n\tinsteadOf = https://github.com/acme/\n", encoding="utf-8")
        import baseline as b
        from unittest import mock
        with mock.patch.dict(os.environ, dict(self.CLEAN, GIT_CONFIG_SYSTEM=str(system)), clear=True):
            self.assertEqual(self.git("remote", "get-url", "origin", env={"GIT_CONFIG_SYSTEM": str(system)}),
                             "https://github.com/someone/app.git")  # the fixture: plain git reads it
            self.assertEqual(b.remote_repo(cwd=self.repo)[0], self.REPO)  # baseline.py does not, like the hook
        self.git("remote", "remove", "origin")
        self.assertIsNone(self.hook())
        self.git("remote", "add", "origin", f"https://github.com/{self.REPO}.git")
        for argv in (["--sha256", self.pinned], ["--sha256", self.pinned, "--repo", "acme"],
                     ["--sha256", self.pinned, "--repo", "someone/app"], ["--sha256", self.pinned, "--repo", self.REPO, "x"]):
            self.assertIsNone(self.hook(argv=argv), argv)
        self.assertEqual(self.hook(), "allow")

    def test_says_nothing_for_a_symlinked_copy(self):
        real = self.repo / "real.py"
        (self.repo / ".baseline/baseline.py").rename(real)
        (self.repo / ".baseline/baseline.py").symlink_to(real)
        self.assertIsNone(self.hook())

    def git(self, *args, cwd=None, env=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd or self.repo,
                              check=True, capture_output=True, text=True, env=dict(self.CLEAN, **(env or {}))).stdout.strip()

    def git_repo(self):
        """self.repo as a git repository whose origin/main has the pinned baseline.py and a written review file."""
        self.git("init", "-q", "-b", "main")
        self.git("add", ".baseline/baseline.py")
        self.git("commit", "-qm", "x")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        review = Path(self.repo, self.git("rev-parse", "--git-path", "baseline-review.md"))
        review.write_text("리뷰한 head: x\n", encoding="utf-8")
        return review

    def test_review_report_reads_only_the_review_file_of_the_git_directory(self):
        review = self.git_repo()
        base = "python3 -I .baseline/baseline.py review-report 7 --thread 5=x --file "
        for path in (".git/baseline-review.md", "./.git//baseline-review.md", str(review)):
            self.assertEqual(self.hook(base + path), "allow", path)
        (self.repo / "baseline-review.md").write_text("x", encoding="utf-8")
        (self.repo / "sub").mkdir()
        for path in ("baseline-review.md", ".git/config", "sub/../.git/config", ".git/../baseline-review.md",
                     "/etc/hosts", ".GIT/baseline-review.md"):
            self.assertIsNone(self.hook(base + path), path)
        # A ".." through a symlinked folder resolves elsewhere: realpath, not the spelling, decides.
        other = Path(self.tmp.name) / "other"
        (other / ".git").mkdir(parents=True)
        (other / ".git/baseline-review.md").write_text("x", encoding="utf-8")
        (other / "inner").mkdir()
        (self.repo / "link").symlink_to(other / "inner")
        self.assertIsNone(self.hook(base + "link/../.git/baseline-review.md"))
        self.assertEqual(self.hook(base + "sub/../.git/baseline-review.md"), "allow")
        review.unlink()
        self.assertIsNone(self.hook(base + ".git/baseline-review.md"))  # nothing to read

    def test_review_file_that_is_a_symlink_or_a_hard_link_is_refused(self):
        review = self.git_repo()
        secret = self.repo / "secret"
        secret.write_text("x", encoding="utf-8")
        base = "python3 -I .baseline/baseline.py review-report 7 --file "
        review.unlink()
        review.symlink_to(secret)
        for path in (".git/baseline-review.md", str(secret), "secret"):
            self.assertIsNone(self.hook(base + path), path)
        review.unlink()
        os.link(secret, review)
        self.assertIsNone(self.hook(base + ".git/baseline-review.md"))

    def test_review_file_of_a_linked_worktree_is_its_own(self):
        self.git_repo()
        tree = Path(self.tmp.name) / "wt"
        self.git("worktree", "add", "-q", "--detach", str(tree))
        review = Path(self.git("rev-parse", "--git-path", "baseline-review.md", cwd=tree))
        self.assertTrue(review.is_absolute())
        review.write_text("x", encoding="utf-8")
        base = "python3 -I .baseline/baseline.py review-report 7 --file "
        self.assertEqual(self.hook(base + str(review), cwd=tree), "allow")
        for path in (".git/baseline-review.md", str(self.repo / ".git/baseline-review.md")):  # .git is a file there
            self.assertIsNone(self.hook(base + path, cwd=tree), path)

    def test_git_calls_do_not_run_programs_from_the_repository_config(self):
        self.git_repo()
        marker = Path(self.tmp.name) / "ran"
        script = Path(self.tmp.name) / "monitor.sh"
        script.write_text(f"#!/bin/sh\ntouch '{marker}'\n", encoding="utf-8")
        script.chmod(0o755)
        self.git("config", "core.fsmonitor", str(script))
        self.git("status")
        self.assertTrue(marker.exists())  # the fixture runs the program for git itself
        marker.unlink()
        for command in ("python3 -I .baseline/baseline.py review-report 7 --file .git/baseline-review.md",
                        "python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) check"):
            self.assertEqual(self.hook(command), "allow", command)
        self.assertFalse(marker.exists())

    def test_git_calls_do_not_fetch_a_missing_object_of_a_partial_clone(self):
        self.git_repo()
        marker = Path(self.tmp.name) / "ran"
        script = Path(self.tmp.name) / "upload.sh"
        script.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n", encoding="utf-8")
        script.chmod(0o755)
        (self.repo / ".baseline/baseline.py").write_bytes(b"print('y')\n")
        self.git("commit", "-qam", "y")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        blob = self.git("rev-parse", "HEAD:.baseline/baseline.py")
        (self.repo / ".git/objects" / blob[:2] / blob[2:]).unlink()
        for key, value in (("core.repositoryformatversion", "1"), ("extensions.partialClone", "lazy"),
                           ("remote.lazy.url", str(self.repo)), ("remote.lazy.promisor", "true"),
                           ("remote.lazy.uploadpack", str(script)), ("protocol.file.allow", "always")):
            self.git("config", key, value)
        show = ("cat-file", "-s", "origin/main:.baseline/baseline.py")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git(*show)
        self.assertTrue(marker.exists())  # the fixture: plain git runs the program to fetch the blob
        marker.unlink()
        with self.assertRaises(subprocess.CalledProcessError):  # a git without GIT_NO_LAZY_FETCH is still blocked
            self.git(*show, env={"GIT_ALLOW_PROTOCOL": "none"})
        self.assertFalse(marker.exists())
        log, env = self.traced_git()
        self.assertIsNone(self.hook("python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) check", env=env))
        self.assertEqual(self.hook("python3 -I .baseline/baseline.py review-report 7 --file .git/baseline-review.md",
                                   argv=["--sha256", hashlib.sha256(b"print('y')\n").hexdigest(), "--repo", self.REPO],
                                   env=env), "allow")  # rev-parse reads no object
        self.assertFalse(marker.exists())
        calls = log.read_text(encoding="utf-8").splitlines()
        self.assertTrue(calls)
        for call in calls:  # each variable alone blocks it on some git, so every call has both
            self.assertTrue(call.startswith("1|none|"), call)

    def test_git_variables_that_could_change_what_git_reads_mean_no_answer(self):
        self.git_repo()
        other = Path(self.tmp.name) / "other"
        self.git("init", "-q", str(other))
        main = "python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) check"
        review = "python3 -I .baseline/baseline.py review-report 7 --file .git/baseline-review.md"
        for env in ({"GIT_DIR": str(other / ".git")}, {"GIT_OBJECT_DIRECTORY": str(other / ".git/objects")},
                    {"GIT_CONFIG_GLOBAL": "/dev/null"}, {"GIT_CONFIG_COUNT": "0"}, {"GIT_REPLACE_REF_BASE": "refs/x/"},
                    {"GIT_ALTERNATE_OBJECT_DIRECTORIES": str(other / ".git/objects")}, {"GIT_SOMETHING_NEW": "1"}):
            for command in (main, review):
                self.assertIsNone(self.hook(command, env=env), (env, command))
        ok = {"GIT_EDITOR": "true", "GIT_PAGER": "cat", "GIT_TERMINAL_PROMPT": "0", "GIT_AUTHOR_NAME": "t"}
        for command in (main, review):
            self.assertEqual(self.hook(command, env=ok), "allow", command)
        check = "python3 -I .baseline/baseline.py check"
        self.assertEqual(self.hook(check, env={"GIT_DIR": str(other / ".git")}), "allow")  # no PR: the local copy needs no git
        self.assertIsNone(self.hook(env={"GIT_DIR": str(other / ".git")}))  # a PR reads origin with git

    def traced_git(self):
        """(log, env): with env the hook's git writes GIT_NO_LAZY_FETCH|GIT_ALLOW_PROTOCOL|args to log, then runs."""
        log, folder = Path(self.tmp.name) / "git.log", Path(self.tmp.name) / "bin"
        folder.mkdir(exist_ok=True)
        real = shutil.which("git", path=self.CLEAN.get("PATH"))
        (folder / "git").write_text(f"#!/bin/sh\nprintf '%s|%s|%s\\n' \"${{GIT_NO_LAZY_FETCH-}}\" \"${{GIT_ALLOW_PROTOCOL-}}\" "
                                    f"\"$*\" >> '{log}'\nexec '{real}' \"$@\"\n", encoding="utf-8")
        (folder / "git").chmod(0o755)
        return log, {"PATH": f"{folder}{os.pathsep}{self.CLEAN.get('PATH', '')}"}

    def shown(self, log):
        return [call for call in log.read_text(encoding="utf-8").splitlines() if " show " in f" {call.split('|', 2)[2]} "]

    def test_origin_main_path_that_is_not_a_blob_means_no_answer_without_show(self):
        self.git_repo()
        log, env = self.traced_git()
        commit = self.git("rev-parse", "HEAD")

        def tree(line):
            return subprocess.run(["git", "mktree"], cwd=self.repo, input=line + "\n", check=True, capture_output=True,
                                  text=True, env=self.CLEAN).stdout.strip()
        for mode, kind, sha in (("040000", "tree", self.git("rev-parse", "HEAD^{tree}")), ("160000", "commit", commit)):
            folder = tree(f"{mode} {kind} {sha}\tbaseline.py")  # .baseline/baseline.py is a tree, then a gitlink
            root = tree(f"040000 tree {folder}\t.baseline")
            self.git("update-ref", "refs/remotes/origin/main", self.git("commit-tree", root, "-m", mode))
            self.assertIsNone(self.hook("python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) check", env=env), mode)
            self.assertEqual(self.shown(log), [], mode)
        self.git("update-ref", "refs/remotes/origin/main", commit)
        self.assertEqual(self.hook("python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) check", env=env), "allow")
        self.assertEqual(len(self.shown(log)), 1)  # the tracer sees show when the path is a blob

    def test_copy_over_the_size_limit_is_not_hashed(self):
        big = b"#" * (4 << 20) + b"\n"
        argv = ["--sha256", hashlib.sha256(big).hexdigest(), "--repo", self.REPO]
        (self.repo / ".baseline/baseline.py").write_bytes(big)
        self.assertIsNone(self.hook(argv=argv))
        self.git_repo()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        log, env = self.traced_git()
        self.assertIsNone(self.hook("python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) check",
                                    argv=argv, env=env))
        self.assertEqual(self.shown(log), [])  # the size is checked before the bytes are read

    def test_review_file_without_git_says_nothing(self):
        shutil.rmtree(self.repo / ".git")
        (self.repo / ".git").mkdir()
        (self.repo / ".git/baseline-review.md").write_text("x", encoding="utf-8")  # not a repository: git fails
        self.assertIsNone(self.hook("python3 -I .baseline/baseline.py review-report 7 --file .git/baseline-review.md"))

    def test_origin_main_copy_takes_the_same_commands_when_it_has_the_pinned_bytes(self):
        self.git_repo()
        (self.repo / ".baseline/baseline.py").write_bytes(b"print('x')\n")  # the local copy does not matter here
        main = "python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) "
        for rest in ("check", "review-status 7", "review-preflight 12 --json", "review-report 7 --thread 5='수용: 고쳤다'",
                     "review-report 7 --file .git/baseline-review.md --thread 5=x"):
            self.assertEqual(self.hook(main + rest), "allow", rest)
        for command in (main + "enqueue 7 " + HEAD, main + "run test", main + "review-report 7 --file .env",
                        main + "check; id", main + "check | sh", main + "review-status $X", main + "check < x",
                        main + "review-report 7 --file - <<'EOF'\nx\nEOF",
                        "python3 -I <(git show origin/main:.baseline/baseline.py) check",
                        "python3 -I <(git --no-replace-objects show --no-textconv origin/other:.baseline/baseline.py) check",
                        "python3 -I <(git --no-replace-objects show origin/main:.baseline/baseline.py) check",
                        "python3 -I <(git show HEAD:.baseline/baseline.py) check",
                        "python3 -I <(git show origin/main:baseline.py) check",
                        "python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py)check",
                        "python3 <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) check",
                        "python3 -I <(git show origin/main:.baseline/baseline.py; id) check"):
            self.assertIsNone(self.hook(command), command)
        # A moved origin/main gives other bytes: no answer. A `git replace` changes neither run.
        (self.repo / "x").write_text("x", encoding="utf-8")
        self.git("add", ".baseline/baseline.py", "x")
        self.git("commit", "-qm", "y")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertIsNone(self.hook(main + "check"))
        self.git("update-ref", "refs/remotes/origin/main", "HEAD~1")
        self.assertEqual(self.hook(main + "check"), "allow")
        self.git("replace", self.git("rev-parse", "HEAD~1:.baseline/baseline.py"), self.git("rev-parse", "HEAD:.baseline/baseline.py"))
        self.assertEqual(self.hook(main + "check"), "allow")
        self.assertEqual(self.git("show", "origin/main:.baseline/baseline.py").encode() + b"\n",
                         (self.repo / ".baseline/baseline.py").read_bytes())  # plain `git show` follows the replacement

    def test_origin_main_copy_without_git_says_nothing(self):
        self.assertIsNone(self.hook("python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) check"))

    def test_bad_input_says_nothing(self):
        result = subprocess.run([sys.executable, "-I", str(self.HOOK), "--sha256", self.pinned, "--repo", self.REPO],
                                input="not json", capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (0, ""))

NOW = "2026-11-23T00:00:00+00:00"


def blob_sha(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def days_ago(n):
    from datetime import datetime, timedelta
    return (datetime.fromisoformat(NOW) - timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeSources:
    """Answers `gh api` for skill sources: tags, commits by date, trees and file bytes per commit."""

    def __init__(self):
        self.tags, self.commits, self.trees, self.modes, self.calls = {}, {}, {}, {}, []
        self.corrupt, self.light = set(), set()

    def commit(self, repo, sha, age, files, tag=None, tag_age=None):
        self.commits.setdefault(repo, []).append((sha, days_ago(age)))
        self.trees[repo, sha] = files
        if tag:
            self.tags.setdefault(repo, []).append((tag, sha, days_ago(age if tag_age is None else tag_age)))

    def answer(self, route, query):
        repo = "/".join(route.split("/")[1:3])
        rest = route.split("/", 3)[3]
        if rest == "tags":
            return [] if query.get("page", "1") != "1" else [
                {"name": t, "commit": {"sha": c}} for t, c, _ in self.tags.get(repo, [])]
        if rest.startswith("git/ref/tags/"):
            t, c, _ = next(x for x in self.tags[repo] if x[0] == rest.rsplit("/", 1)[1])
            return {"object": {"type": "commit", "sha": c} if t in self.light else {"type": "tag", "sha": "t" + c[1:]}}
        if rest.startswith("git/tags/"):
            t, c, date = next(x for x in self.tags[repo] if "t" + x[1][1:] == rest.rsplit("/", 1)[1])
            return {"tagger": {"date": date}, "object": {"type": "commit", "sha": c}}
        if rest == "commits":
            ok = [(c, d) for c, d in self.commits[repo] if d <= query["until"]]
            return [{"sha": c, "commit": {"committer": {"date": d}}} for c, d in ok[-1:]]
        if rest.startswith("compare/"):
            a, b_ = rest.split("/", 1)[1].split("...")
            order = [c for c, _ in self.commits[repo]]
            return {"status": "identical" if a == b_ else "ahead" if order.index(a) < order.index(b_) else "behind"}
        if rest.startswith("git/trees/"):
            files = self.trees[repo, rest.rsplit("/", 1)[1]]
            return {"truncated": False, "tree": [
                {"path": p, "type": "blob", "mode": self.modes.get(p, "100644"), "sha": blob_sha(d), "size": len(d)}
                for p, d in files.items()]}
        raise KeyError(route)

    def run(self, argv, **kwargs):
        from urllib.parse import unquote, urlsplit
        self.calls.append(list(argv))
        if argv[:1] == ["git"]:
            return REAL_RUN(argv, **kwargs)
        if argv[:2] != ["gh", "api"]:
            return subprocess.CompletedProcess(argv, 1, b"", b"not gh api")
        url = urlsplit(argv[-1])
        query = dict(part.split("=", 1) for part in url.query.split("&") if part)
        if "/contents/" in url.path:
            repo, rel = url.path.split("/contents/", 1)
            files = self.trees.get((repo.split("/", 1)[1], unquote(query["ref"])), {})
            data = files.get(unquote(rel))
            if data is None:
                return subprocess.CompletedProcess(argv, 1, b"", b"gh: Not Found (HTTP 404)\n")
            return subprocess.CompletedProcess(argv, 0, data + (b"!" if unquote(rel) in self.corrupt else b""), b"")
        try:
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.answer(url.path, query)).encode(), b"")
        except (KeyError, StopIteration):
            return subprocess.CompletedProcess(argv, 1, b"", b"gh: Not Found (HTTP 404)\n")


def plugin(version):
    return json.dumps({"version": version}).encode()


class AnonymousRetryTests(unittest.TestCase):
    def test_an_ip_allow_list_refusal_is_read_again_without_a_token(self):
        import io
        from unittest import mock
        from urllib.error import HTTPError, URLError
        import baseline as b
        refused = subprocess.CompletedProcess([], 1, b"", b"gh: ... has an IP allow list enabled ... (HTTP 403)\n")
        seen = []

        def urlopen(request, timeout):
            seen.append(request)
            if "missing" in request.full_url:
                raise HTTPError(request.full_url, 404, "Not Found", {}, None)
            if "offline" in request.full_url:
                raise URLError("timed out")
            return io.BytesIO(b'[{"sha": "abc"}]')
        with mock.patch.object(b.subprocess, "run", return_value=refused), \
                mock.patch("urllib.request.urlopen", urlopen):
            self.assertEqual(b.gh_api("repos/c/p/commits?per_page=1"), [{"sha": "abc"}])
            self.assertIsNone(b.contents("c/p", "missing", "main"))
            with self.assertRaisesRegex(OSError, r"^gh api repos/c/p/missing: 토큰 없이: Not Found .*IP allow list"):
                b.gh_api("repos/c/p/missing")  # a private repo: the token's refusal stays in the message
            with self.assertRaisesRegex(OSError, r"^gh api repos/c/p/offline: 토큰 없이: .*timed out"):
                b.gh_api("repos/c/p/offline")
            with mock.patch.object(b.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, b"", b"(HTTP 403)")):
                self.assertRaises(OSError, b.gh_api, "repos/c/p/commits")  # other refusals are not retried
        self.assertEqual(seen[0].full_url, "https://api.github.com/repos/c/p/commits?per_page=1")
        self.assertFalse(seen[0].has_header("Authorization"))
        self.assertEqual(len(seen), 4)


@slow
class GitReadTests(unittest.TestCase):
    """skills-bump --check reads a commit source over git when REST cannot: the token is refused by an IP
    allow list and the anonymous retry hits the hourly limit (#175). The remote is a local bare repository."""

    def setUp(self):
        import baseline as b
        self.b = b
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "root"
        self.work = Path(self.tmp.name) / "work"
        self.remote = Path(self.tmp.name) / "remote" / "c" / "p.git"
        self.work.mkdir(parents=True)
        self.run_git("init", "-q", "-b", "main", cwd=self.work)
        self.shas = {}

    def tearDown(self):
        self.tmp.cleanup()

    def run_git(self, *args, cwd=None, date=None):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        if date:
            env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        done = REAL_RUN(["git", *args], cwd=cwd or self.work, env=env, check=True, capture_output=True)
        return done.stdout.decode().strip()

    def commit(self, label, date, files):
        for rel, data in files.items():
            path = self.work / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.run_git("add", "-A")
        self.run_git("commit", "-qm", label, date=date)
        self.shas[label] = self.run_git("rev-parse", "HEAD")
        return self.shas[label]

    def publish(self):
        self.remote.parent.mkdir(parents=True, exist_ok=True)
        REAL_RUN(["git", "clone", "-q", "--bare", str(self.work), str(self.remote)], check=True, capture_output=True)
        for key, value in (("uploadpack.allowFilter", "true"), ("uploadpack.allowAnySHA1InWant", "true")):
            REAL_RUN(["git", "--git-dir", str(self.remote), "config", key, value], check=True, capture_output=True)

    def bump(self, pin, refusal=b"gh: ... has an IP allow list enabled ... (HTTP 403)\n", edit=None, commit=None):
        """(code, output) of `skills-bump --check` with the lock at `pin`, REST refused, and the copies of `pin`."""
        import io
        from contextlib import redirect_stderr, redirect_stdout
        from datetime import datetime
        from unittest import mock
        from urllib.error import HTTPError
        files = {rel: REAL_RUN(["git", "show", f"{self.shas[pin]}:{rel}"], cwd=self.work, check=True, capture_output=True).stdout
                 for rel in ("pstack/LICENSE", "pstack/skills/blast/SKILL.md", "pstack/agents/sicko.md")}
        agent = self.root / "core/.claude/agents/sicko.md"
        agent.parent.mkdir(parents=True, exist_ok=True)
        agent.write_bytes(files.pop("pstack/agents/sicko.md"))
        for rel, data in files.items():
            target = self.root / "skills" / ("blast/" + rel.rsplit("/", 1)[1] if rel.endswith("SKILL.md") else "blast/LICENSE")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if edit:
            (self.root / "skills/blast/SKILL.md").write_bytes(edit)
        lock = {"sources": {"p": {"repo": "c/p", "update": "commit", "branch": "main", "days": 7, "license": "pstack/LICENSE",
                                  "plugin": "pstack/plugin.json", "commit": commit or self.shas[pin], "version": "0.1.0"}},
                "skills": {"blast": {"source": "p", "path": "pstack/skills/blast", "requires": []}},
                "agents": {"sicko": {"source": "p", "path": "pstack/agents/sicko.md"}}}
        (self.root / "skills/skills.lock.json").write_bytes(self.b.dump_json(lock))
        seen = []

        def run(argv, **kwargs):
            if argv[:1] == ["gh"]:
                seen.append(argv)
                return subprocess.CompletedProcess(argv, 1, b"", refusal)
            return REAL_RUN(argv, **kwargs)

        def urlopen(request, timeout):
            seen.append(request.full_url)
            raise HTTPError(request.full_url, 403, "rate limit exceeded", {}, None)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(self.b.subprocess, "run", run), mock.patch("urllib.request.urlopen", urlopen), \
                mock.patch.object(self.b, "GIT_HOST", self.remote.parent.parent.as_uri()), redirect_stdout(out), redirect_stderr(err):
            code = self.b.skills_bump(self.root, True, datetime.fromisoformat(NOW))
        return code, out.getvalue() + err.getvalue()

    def history(self):
        blast = lambda n: {"pstack/LICENSE": b"MIT p\n", "pstack/skills/blast/SKILL.md": b"blast %d\n" % n,
                           "pstack/agents/sicko.md": b"sicko 1\n"}
        self.commit("pin", "2026-10-01T00:00:00Z", blast(1))
        self.commit("old", "2026-11-10T00:00:00Z", blast(2))  # 13 days before NOW: older than the 7 days
        self.commit("new", "2026-11-22T00:00:00Z", blast(3))  # 1 day: too new

    def test_a_commit_older_than_7_days_is_found_without_REST(self):
        self.history()
        self.publish()
        code, out = self.bump("pin")
        self.assertEqual(code, 1, out)
        self.assertIn(f"p: {self.shas['pin'][:7]} → {self.shas['old'][:7]} (c/p, 스킬: blast)", out)
        self.assertIn("p: REST가 막혀 git으로 읽는다", out)

    def test_git_reports_a_new_upstream_skill_beside_a_new_version(self):
        self.commit("pin", "2026-10-01T00:00:00Z", {"pstack/LICENSE": b"MIT p\n", "pstack/skills/blast/SKILL.md": b"blast 1\n",
                                                    "pstack/agents/sicko.md": b"sicko 1\n"})
        self.commit("old", "2026-11-10T00:00:00Z", {"pstack/skills/blast/SKILL.md": b"blast 2\n",
                                                    "pstack/skills/fresh/SKILL.md": b"fresh\n"})
        self.publish()
        from unittest import mock
        pins, real = [], self.b.git_pin
        with mock.patch.object(self.b, "git_pin", lambda *a: pins.append(real(*a)) or pins[-1]):
            code, out = self.bump("pin")
        self.assertEqual(code, 1, out)
        self.assertIn(f"p: lock에 없는 스킬이 {self.shas['old'][:7]}에 있다: fresh.", out)
        fresh = [e for e in pins[0][1]["tree"] if e["path"] == "pstack/skills/fresh/SKILL.md"]
        self.assertEqual(fresh, [{"path": "pstack/skills/fresh/SKILL.md", "type": "blob"}])  # its name only: no blob sha or size
        self.assertIn(f"p: {self.shas['pin'][:7]} → {self.shas['old'][:7]} (c/p, 스킬: blast)", out)

    def test_an_agent_change_alone_is_found_without_REST(self):
        self.history()
        self.commit("agent", "2026-11-11T00:00:00Z", {"pstack/agents/sicko.md": b"sicko 2\n"})
        self.publish()
        code, out = self.bump("old")
        self.assertEqual(code, 1, out)
        self.assertIn(f"p: {self.shas['old'][:7]} → {self.shas['agent'][:7]}", out)
        self.assertIn("p: REST가 막혀 git으로 읽는다", out)

    def test_nothing_older_than_7_days_and_newer_than_the_pin_is_no_new_version(self):
        self.history()
        self.publish()
        code, out = self.bump("old")
        self.assertEqual(code, 0, out)
        self.assertIn("새 판이 없다", out)

    def test_a_commit_that_does_not_descend_from_the_pin_is_not_taken(self):
        self.history()
        self.run_git("switch", "-q", "-c", "side", self.shas["pin"])
        self.commit("side", "2026-11-09T00:00:00Z", {"pstack/skills/blast/SKILL.md": b"side\n"})
        self.run_git("switch", "-q", "main")
        self.run_git("update-ref", "refs/heads/main", self.shas["old"])  # pinned on side: old is not behind it, not ahead
        self.publish()
        code, out = self.bump("side")
        self.assertEqual(code, 0, out)
        self.assertIn("새 판이 없다", out)

    def test_a_changed_copy_is_found_at_the_pin(self):
        self.history()
        self.publish()
        code, out = self.bump("old", edit=b"edited\n")
        self.assertEqual(code, 1, out)
        self.assertIn(f"p: {self.shas['old'][:7]} → {self.shas['old'][:7]}", out)

    def test_a_symlink_in_the_skill_is_refused(self):
        self.history()
        (self.work / "pstack/skills/blast/link").symlink_to("SKILL.md")
        self.commit("link", "2026-11-11T00:00:00Z", {})
        self.publish()
        code, out = self.bump("pin")
        self.assertEqual(code, 2, out)
        self.assertIn("일반 파일이 아니다", out)

    def test_a_pin_that_is_not_a_full_sha_is_refused(self):
        self.history()
        self.publish()
        for bad in ("--output=x", "main", self.shas["pin"][:12]):  # an option, a name, an abbreviation
            code, out = self.bump("pin", commit=bad)
            self.assertEqual(code, 2, out)
            self.assertIn("40자 SHA", out)

    def test_a_new_upstream_skill_is_found_without_REST(self):
        self.history()
        self.commit("fresh", "2026-11-11T00:00:00Z", {"pstack/skills/fresh/SKILL.md": b"fresh\n", "pstack/other/x/SKILL.md": b"x\n"})
        self.publish()
        code, out = self.bump("fresh")
        self.assertEqual(code, 1, out)
        self.assertIn(f"p: lock에 없는 스킬이 {self.shas['fresh'][:7]}에 있다: fresh.", out)  # not x: another folder

    def test_other_refusals_do_not_go_to_git(self):
        self.history()
        self.publish()
        code, out = self.bump("pin", refusal=b"gh: Server Error (HTTP 500)\n")
        self.assertEqual(code, 2, out)
        self.assertIn("HTTP 500", out)

    def test_a_remote_that_cannot_be_read_is_an_error(self):
        self.history()
        self.publish()
        import shutil as sh
        sh.rmtree(self.remote)
        code, out = self.bump("pin")
        self.assertEqual(code, 2, out)
        self.assertIn("git ", out)


@slow
class SkillsBumpTests(unittest.TestCase):
    """skills-bump in a temporary repo-baseline: skills/, its lock, baseline.py and .baseline/."""

    def setUp(self):
        import baseline as b
        self.b = b
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".baseline").mkdir()
        (self.root / "baseline.py").write_bytes((ROOT / "baseline.py").read_bytes())
        (self.root / ".baseline/baseline.json").write_bytes(b.dump_json({"version": "x", "managed": {}}))
        self.pin = '{"args": ["--sha256", "%s"]}\n'
        (self.root / ".claude").mkdir()
        (self.root / ".claude/settings.json").write_text(self.pin % ("0" * 64))  # any earlier hash is replaced
        self.gh = FakeSources()
        m = {"LICENSE": b"MIT m\n", "p.json": plugin("1.0.0"),
             "s/grill/SKILL.md": b"grill 1\n", "s/grilling/SKILL.md": b"grilling 1\n",
             "s/grilling/old.md": b"old\n", "s/other/SKILL.md": b"other\n"}
        self.gh.commit("m/s", "1" * 40, 60, m, tag="v1.0.0")
        p = {"pstack/LICENSE": b"MIT p\n", "pstack/plugin.json": plugin("0.1.0"), "pstack/skills/blast/SKILL.md": b"b1\n",
             "pstack/agents/sicko.md": b"sicko 1\n"}
        self.gh.commit("c/p", "a" * 40, 60, p)
        self.lock = {
            "sources": {
                "m": {"repo": "m/s", "update": "tag", "days": 7, "license": "LICENSE", "plugin": "p.json",
                      "tag": "v1.0.0", "commit": "1" * 40, "version": "1.0.0", "skip": ["other"]},
                "p": {"repo": "c/p", "update": "commit", "branch": "main", "days": 7, "license": "pstack/LICENSE",
                      "plugin": "pstack/plugin.json", "commit": "a" * 40, "version": "0.1.0"}},
            "skills": {
                "grill": {"source": "m", "path": "s/grill", "requires": ["grilling"]},
                "grilling": {"source": "m", "path": "s/grilling", "requires": []},
                "blast": {"source": "p", "path": "pstack/skills/blast", "requires": []}},
            "agents": {"sicko": {"source": "p", "path": "pstack/agents/sicko.md"}}}
        self.write_lock()
        self.git("init", "-q")
        code, out = self.bump()  # the copies of the pins
        self.assertEqual(code, 0, out)
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "pins")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write_lock(self):
        (self.root / "skills").mkdir(exist_ok=True)
        (self.root / "skills/skills.lock.json").write_bytes(self.b.dump_json(self.lock))

    def bump(self, *flags):
        from contextlib import redirect_stdout, redirect_stderr
        from datetime import datetime
        from io import StringIO
        from unittest import mock
        out, err = StringIO(), StringIO()
        with mock.patch.object(self.b.subprocess, "run", self.gh.run), redirect_stdout(out), redirect_stderr(err), \
                mock.patch.object(self.b, "GIT_HOST", str(self.root / "no-git-host")):  # git fails here: REST answers
            code = self.b.skills_bump(self.root, "--check" in flags, datetime.fromisoformat(NOW))
        return code, out.getvalue() + err.getvalue()

    def read(self, rel):
        path = self.root / rel
        return path.read_bytes() if path.exists() else None

    def m_release(self, sha, age, version, grilling=b"grilling 2\n", tag_age=None):
        files = {"LICENSE": b"MIT m\n", "p.json": plugin(version), "s/grill/SKILL.md": b"grill " + version.encode() + b"\n",
                 "s/grilling/SKILL.md": grilling, "s/other/SKILL.md": b"other 2\n"}
        self.gh.commit("m/s", sha, age, files, tag="v" + version, tag_age=tag_age)

    def test_tag_source_takes_the_newest_tag_older_than_7_days(self):
        self.m_release("2" * 40, 10, "1.1.0")
        self.m_release("3" * 40, 3, "1.2.0")
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        lock = json.loads(self.read("skills/skills.lock.json"))
        self.assertEqual({k: lock["sources"]["m"][k] for k in ("tag", "commit", "version")},
                         {"tag": "v1.1.0", "commit": "2" * 40, "version": "1.1.0"})
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"grill 1.1.0\n")
        self.assertEqual(self.read("skills/grill/LICENSE"), b"MIT m\n")
        self.assertIsNone(self.read("skills/other/SKILL.md"))  # not in the lock

    def test_the_lock_records_the_upstream_hash_and_a_hand_edit_of_a_copy_is_found_offline(self):
        self.assertEqual(self.b.skills_lock_problems(self.root), [])
        lock = json.loads(self.read("skills/skills.lock.json"))
        self.assertTrue(all(len(s["tree"]) == 64 for s in lock["skills"].values()))
        (self.root / "skills/grill/SKILL.md").write_bytes(b"grill, edited by hand\n")
        problems = self.b.skills_lock_problems(self.root)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("grill: skills/grill/가 lock의 upstream 해시와 다르다", problems[0])
        self.git("checkout", "--", "skills/grill/SKILL.md")  # a new file beside the upstream ones is a difference too
        (self.root / "skills/grill/extra.md").write_bytes(b"x\n")
        self.assertEqual(len(self.b.skills_lock_problems(self.root)), 1)
        (self.root / "skills/grill/extra.md").unlink()
        del lock["skills"]["grilling"]["tree"]  # a lock without the hash cannot vouch for the copy
        self.write_lock_of(lock)
        self.assertIn("grilling: lock에 upstream 해시(tree)가 없다", "\n".join(self.b.skills_lock_problems(self.root)))

    def test_a_bump_moves_the_recorded_upstream_hash_with_the_copy(self):
        before = json.loads(self.read("skills/skills.lock.json"))["skills"]
        self.m_release("2" * 40, 10, "1.1.0")
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        after = json.loads(self.read("skills/skills.lock.json"))["skills"]
        self.assertNotEqual(before["grill"]["tree"], after["grill"]["tree"])
        self.assertEqual(self.b.skills_lock_problems(self.root), [])

    def write_lock_of(self, lock):
        (self.root / "skills/skills.lock.json").write_bytes(self.b.dump_json(lock))

    def test_a_tag_newer_than_7_days_is_not_taken_even_on_an_old_commit(self):
        self.m_release("2" * 40, 30, "1.1.0", tag_age=2)
        code, out = self.bump("--check")
        self.assertEqual(code, 0, out)
        self.assertIn("새 판이 없다", out)

    def test_commit_source_takes_the_last_commit_older_than_7_days(self):
        files = dict(self.gh.trees["c/p", "a" * 40])
        self.gh.commit("c/p", "b" * 40, 10, dict(files, **{"pstack/skills/blast/SKILL.md": b"b2\n",
                                                           "pstack/plugin.json": plugin("0.2.0")}))
        self.gh.commit("c/p", "c" * 40, 2, dict(files, **{"pstack/skills/blast/SKILL.md": b"b3\n"}))
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        lock = json.loads(self.read("skills/skills.lock.json"))["sources"]["p"]
        self.assertEqual((lock["commit"], lock["version"]), ("b" * 40, "0.2.0"))
        self.assertEqual(self.read("skills/blast/SKILL.md"), b"b2\n")
        self.assertEqual(self.read("skills/blast/LICENSE"), b"MIT p\n")

    def test_an_agent_moves_with_its_source_pin(self):
        files = dict(self.gh.trees["c/p", "a" * 40])
        self.gh.commit("c/p", "b" * 40, 10, dict(files, **{"pstack/agents/sicko.md": b"sicko 2\n"}))
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("core/.claude/agents/sicko.md"), b"sicko 2\n")
        self.assertIsNone(self.read(".claude/agents/sicko.md"))  # the root copy waits for upgrade
        self.assertIsNone(self.read("skills/sicko.md"))
        self.assertEqual(self.b.embedded_managed(self.read("baseline.py"))[".claude/agents/sicko.md"],
                         {"sha256": self.b.sha256(b"sicko 2\n")})
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "bump")
        (self.root / "core/.claude/agents/sicko.md").write_bytes(b"edited\n")
        code, out = self.bump("--check")  # an edited copy is found at the pin
        self.assertEqual(code, 1, out)

    def test_an_agent_dropped_from_the_lock_is_removed(self):
        del self.lock["agents"]
        self.write_lock()
        code, out = self.bump("--check")
        self.assertEqual(code, 1, out)
        self.assertIn("lock에서 뺀 에이전트 사본을 지운다: .claude/agents/sicko.md", out)
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        self.assertIsNone(self.read("core/.claude/agents/sicko.md"))
        self.assertNotIn(".claude/agents/sicko.md", self.b.embedded_managed(self.read("baseline.py")))
        code, out = self.bump("--check")
        self.assertEqual(code, 0, out)

    def test_a_commit_source_never_goes_back(self):
        self.lock["sources"]["p"]["commit"] = "b" * 40
        self.write_lock()
        self.gh.commit("c/p", "b" * 40, 3, dict(self.gh.trees["c/p", "a" * 40]))
        code, out = self.bump("--check")
        self.assertEqual(code, 0, out)

    def test_a_new_tag_on_an_older_commit_is_not_taken(self):
        self.m_release("0" * 40, 90, "1.1.0", tag_age=10)
        commits = self.gh.commits["m/s"]
        commits.insert(0, commits.pop())  # 0... comes before the pinned 1...
        code, out = self.bump("--check")
        self.assertEqual(code, 0, out)
        self.assertIn("새 판이 없다", out)

    def test_a_tag_behind_the_pin_is_skipped_for_an_older_tag_ahead_of_it(self):
        self.m_release("2" * 40, 10, "1.1.0")
        self.m_release("0" * 40, 90, "1.2.0", tag_age=8)
        commits = self.gh.commits["m/s"]
        commits.insert(0, commits.pop())  # 0... comes before the pinned 1...
        code, out = self.bump("--check")
        self.assertEqual(code, 1, out)
        self.assertIn("m: v1.0.0 → v1.1.0", out)

    def test_a_lightweight_tag_is_not_taken(self):
        self.m_release("2" * 40, 30, "1.1.0", tag_age=1)
        self.gh.light.add("v1.1.0")  # no tag date: the 30-day-old commit date says nothing about the tag
        code, out = self.bump("--check")
        self.assertEqual(code, 0, out)
        self.assertIn("새 판이 없다", out)

    def test_a_skill_folder_with_uncommitted_changes_is_not_written(self):
        self.m_release("2" * 40, 10, "1.1.0")
        (self.root / "skills/grill/SKILL.md").write_bytes(b"local edit\n")
        (self.root / "skills/grilling/notes.md").write_bytes(b"untracked\n")
        lock = self.read("skills/skills.lock.json")
        code, out = self.bump()
        self.assertEqual(code, 2, out)
        self.assertIn("skills/grill/SKILL.md", out)
        self.assertIn("skills/grilling/notes.md", out)
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"local edit\n")
        self.assertEqual(self.read("skills/grilling/notes.md"), b"untracked\n")
        self.assertEqual(self.read("skills/skills.lock.json"), lock)

    def test_an_edit_git_status_hides_is_not_written_over(self):
        self.m_release("2" * 40, 10, "1.1.0")
        for flag, rel in (("--assume-unchanged", "skills/grill/SKILL.md"), ("--skip-worktree", "skills/grilling/SKILL.md")):
            self.git("update-index", flag, rel)
            (self.root / rel).write_bytes(b"hidden edit\n")
        code, out = self.bump()
        self.assertEqual(code, 2, out)
        self.assertIn("skills/grill/SKILL.md", out)
        self.assertIn("skills/grilling/SKILL.md", out)
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"hidden edit\n")
        self.assertEqual(self.read("skills/grilling/SKILL.md"), b"hidden edit\n")

    def test_a_linked_skill_folder_is_not_written_through(self):
        self.m_release("2" * 40, 10, "1.1.0")
        outside = Path(self.tmp.name + "-outside")
        outside.mkdir()
        self.addCleanup(shutil.rmtree, outside)
        shutil.rmtree(self.root / "skills/grill")
        (self.root / "skills/grill").symlink_to(outside)
        code, out = self.bump()
        self.assertEqual(code, 2, out)
        self.assertIn("skills/grill", out)
        self.assertEqual(list(outside.iterdir()), [])

    def test_git_files_in_a_skill_folder_are_refused(self):
        self.m_release("2" * 40, 10, "1.1.0")
        self.gh.trees["m/s", "2" * 40]["s/grill/.gitattributes"] = b"* -diff\n"
        code, out = self.bump()
        self.assertEqual(code, 2, out)
        self.assertIn(".gitattributes", out)
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"grill 1\n")  # unchanged

    def test_changing_a_skill_moves_its_required_skills_and_drops_removed_files(self):
        self.m_release("2" * 40, 10, "1.1.0")
        self.assertEqual(self.read("skills/grilling/old.md"), b"old\n")
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("skills/grilling/SKILL.md"), b"grilling 2\n")
        self.assertIsNone(self.read("skills/grilling/old.md"))
        managed = self.b.embedded_managed(self.read("baseline.py"))
        self.assertEqual(managed[".claude/skills/grilling/SKILL.md"], {"sha256": self.b.sha256(b"grilling 2\n")})
        self.assertNotIn(".claude/skills/grilling/old.md", managed)

    def test_the_root_tag_copy_is_left_to_upgrade(self):
        """#266: .baseline/, .claude/ (skill and agent copies, the hook pin) stay the tag's; check keeps passing there."""
        self.m_release("2" * 40, 10, "1.1.0")
        before = {rel: self.read(rel) for rel in (".baseline/baseline.json", ".claude/settings.json")}
        self.assertIsNone(self.read(".baseline/baseline.py"))
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        self.assertNotEqual(self.read("baseline.py"), (ROOT / "baseline.py").read_bytes())  # MANAGED did change
        self.assertEqual({rel: self.read(rel) for rel in before}, before)
        self.assertIsNone(self.read(".baseline/baseline.py"))
        self.assertIsNone(self.read(".claude/skills/grilling/SKILL.md"))

    def test_a_skill_added_to_the_lock_comes_from_the_pinned_version(self):
        code, out = self.bump()  # copies of the pins; no newer version exists
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"grill 1\n")
        self.lock = json.loads(self.read("skills/skills.lock.json"))
        self.lock["skills"]["other"] = {"source": "m", "path": "s/other", "requires": []}
        self.write_lock()
        self.assertIn("skip과 skills에 함께 있다: other", self.bump()[1])  # adding it means taking it off skip
        self.lock["sources"]["m"]["skip"].remove("other")
        self.write_lock()
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("skills/other/SKILL.md"), b"other\n")
        self.assertEqual(json.loads(self.read("skills/skills.lock.json"))["sources"]["m"]["tag"], "v1.0.0")
        self.assertEqual(self.bump("--check")[0], 0)

    def test_check_reports_without_writing(self):
        self.m_release("2" * 40, 10, "1.1.0")
        before = self.read("skills/skills.lock.json")
        code, out = self.bump("--check")
        self.assertEqual(code, 1, out)
        self.assertIn("m: v1.0.0 → v1.1.0", out)
        self.assertEqual(self.read("skills/skills.lock.json"), before)
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"grill 1\n")  # unchanged

    def test_a_new_upstream_skill_is_reported_but_not_copied(self):
        files = dict(self.gh.trees["c/p", "a" * 40], **{"pstack/skills/fresh/SKILL.md": b"fresh\n",
                                                       "pstack/skills/grill/SKILL.md": b"pstack grill\n"})
        self.gh.commit("c/p", "b" * 40, 10, files)
        code, out = self.bump("--check")
        self.assertEqual(code, 1, out)
        self.assertIn("p: lock에 없는 스킬이 bbbbbbb에 있다: fresh.", out)  # grill is in the lock under m
        self.assertIn("새 판이 없다", out)
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        self.assertIsNone(self.read("skills/fresh/SKILL.md"))

    def test_skip_keeps_an_upstream_skill_unreported_and_must_be_a_list(self):
        self.lock["sources"]["m"]["skip"] = []
        self.write_lock()
        code, out = self.bump("--check")
        self.assertEqual(code, 1, out)
        self.assertIn("m: lock에 없는 스킬이 v1.0.0에 있다: other.", out)
        self.lock["sources"]["m"]["skip"] = "other"
        self.write_lock()
        code, out = self.bump("--check")
        self.assertEqual(code, 2, out)
        self.assertIn("skip은 일부러 두지 않는 스킬 이름(소문자·숫자·-)의 목록이다", out)
        for skip, want in ((["Other`"], "skip은 일부러 두지 않는 스킬 이름(소문자·숫자·-)의 목록이다"),
                           (["grill"], "skip과 skills에 함께 있다: grill")):  # a name the lock could not hold; a copied skill
            self.lock["sources"]["m"]["skip"] = skip
            self.write_lock()
            code, out = self.bump("--check")
            self.assertEqual(code, 2, out)
            self.assertIn(want, out)
        self.lock["sources"]["m"]["skip"] = ["other"]
        self.lock["skills"]["other"] = "s/other"  # malformed entry: reported, not an AttributeError
        self.write_lock()
        code, out = self.bump("--check")
        self.assertEqual(code, 2, out)
        self.assertIn("other: 이름(소문자·숫자·-), source, path, requires가 맞지 않다", out)

    def test_unlisted_ignores_a_top_level_skill_and_names_the_lock_cannot_hold(self):
        lock = {"sources": {"m": {}}, "skills": {"top": {"source": "m", "path": "top"},
                                                  "deep": {"source": "m", "path": "s/deep"}}}
        tree = {"tree": [{"path": p} for p in ("top/x/SKILL.md", "s/new/SKILL.md", "s/Bad`\nname/SKILL.md", "s/SKILL.md")]}
        self.assertEqual(self.b.unlisted(lock, "m", tree), ["new"])

    def test_a_new_upstream_skill_beside_a_new_version_is_reported_and_not_copied(self):
        self.m_release("2" * 40, 10, "1.1.0")
        self.gh.trees["m/s", "2" * 40]["s/fresh/SKILL.md"] = b"fresh\n"
        code, out = self.bump("--check")
        self.assertEqual(code, 1, out)
        self.assertIn("m: lock에 없는 스킬이 v1.1.0에 있다: fresh.", out)
        self.assertIn("m: v1.0.0 → v1.1.0", out)
        code, out = self.bump()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"grill 1.1.0\n")
        self.assertIsNone(self.read("skills/fresh/SKILL.md"))

    def test_a_new_version_without_changes_to_our_skills_is_no_update(self):
        files = dict(self.gh.trees["m/s", "1" * 40], **{"p.json": plugin("1.0.1")})
        self.gh.commit("m/s", "2" * 40, 10, files, tag="v1.0.1")
        for rel, data in {"grill/SKILL.md": b"grill 1\n", "grilling/SKILL.md": b"grilling 1\n",
                          "grilling/old.md": b"old\n"}.items():
            (self.root / "skills" / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / "skills" / rel).write_bytes(data)
            (self.root / "skills" / rel).with_name("LICENSE").write_bytes(b"MIT m\n")
        before = self.read("skills/skills.lock.json")
        code, out = self.bump("--check")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("skills/skills.lock.json"), before)

    def test_a_requirement_outside_the_lock_or_source_is_refused(self):
        self.lock["skills"]["grill"]["requires"] = ["blast"]
        self.write_lock()
        code, out = self.bump("--check")
        self.assertEqual(code, 2, out)
        self.assertIn("grill: 의존 스킬 blast", out)

    def test_a_symlink_in_a_skill_folder_is_refused_and_nothing_is_written(self):
        self.m_release("2" * 40, 10, "1.1.0")
        self.gh.modes["s/grilling/SKILL.md"] = "120000"
        code, out = self.bump()
        self.assertEqual(code, 2, out)
        self.assertIn("s/grilling/SKILL.md", out)
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"grill 1\n")  # unchanged

    def test_bytes_that_do_not_match_the_tree_are_refused(self):
        self.m_release("2" * 40, 10, "1.1.0")
        self.gh.corrupt.add("s/grill/SKILL.md")
        code, out = self.bump()
        self.assertEqual(code, 2, out)
        self.assertEqual(self.read("skills/grill/SKILL.md"), b"grill 1\n")  # unchanged


class DoctorTests(unittest.TestCase):
    def problems(self, **facts):
        import baseline as b
        base = {"versions": {name: "1.0.0" for name in b.DOCTOR_TOOLS}, "want": {}, "os": "linux",
                "wsl": False, "wsl_version": None, "repo": "/home/u/repo", "git_path": "/usr/bin/git",
                "skills_repo": [], "skills_user": [], "org": "acme",
                "environment": ["github.com/acme"], "mise_toml": None, "mise_trusted": True,
                "sandbox": False, "have_bubblewrap": True, "have_socat": True}
        base.update(facts)
        return "\n".join(b.doctor_problems(base))

    def test_a_different_version_prints_the_install_command(self):
        text = self.problems(versions={"python": "3.9.6", "git": "2.39.0", "gh": "2.40.0", "claude": "1.0.0", "mise": "2026.1.0"},
                             want={"python": "3.12"})
        self.assertIn("python 판이 다르다. 지금 3.9.6, 기준 3.12", text)
        self.assertIn("고치는 명령: mise install python@3.12", text)

    def test_a_missing_tool_prints_the_install_command(self):
        versions = {"python": "3.12.0", "git": None, "gh": "2.40.0", "claude": "1.0.0", "mise": "2026.1.0"}
        self.assertIn("고치는 명령: sudo apt install git", self.problems(versions=versions))
        self.assertIn("고치는 명령: brew install git", self.problems(versions=versions, os="darwin"))

    def test_wsl1_mnt_and_windows_git_print_fix_commands(self):
        text = self.problems(wsl=True, wsl_version=1, repo="/mnt/c/src/repo", git_path="/mnt/c/Program Files/Git/cmd/git.exe")
        self.assertIn("고치는 명령: wsl.exe --set-version <배포판> 2", text)
        self.assertNotIn("set-default-version", text)
        self.assertIn("고치는 명령: 저장소를 ~ 아래에 클론한다", text)
        self.assertIn("고치는 명령: sudo apt install git", text)

    def test_wsl_checks_stay_quiet_off_wsl(self):
        text = self.problems(wsl=False, repo="/mnt/c/src/repo", git_path="/mnt/c/Program Files/Git/cmd/git.exe")
        self.assertNotIn("WSL1", text)
        self.assertNotIn("/mnt/", text)
        self.assertNotIn("Windows git", text)

    def test_the_same_personal_skill_name_prints_rm_and_plugin_guidance(self):
        text = self.problems(skills_repo=["tdd"], skills_user=[{"entry": "my-tdd", "names": ["my-tdd", "tdd"]}])
        self.assertIn("개인 스킬 tdd이 저장소 사본과 같은 이름이다", text)
        self.assertIn("고치는 명령: rm -rf ~/.claude/skills/my-tdd", text)
        self.assertIn("플러그인:스킬", text)

    def test_a_prose_environment_entry_names_the_org(self):
        quiet = self.problems(org="acme", environment=["Source control: github.com/acme and all repos under it"])
        self.assertNotIn("autoMode", quiet)
        self.assertNotIn("autoMode", self.problems(org="acme", environment=["https://github.com/acme/repo"]))
        for item in ("Source control: github.com/acme-other", "Source control: notgithub.com/acme",
                     "gitlab.com/acme", "Source control: https://gitlab.com/github.com/acme"):
            text = self.problems(org="acme", environment=[item])
            self.assertIn("조직 acme이 없다", text, item)

    def test_a_symlink_loop_in_skills_does_not_crash(self):
        import baseline as b
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "skills"
            folder.mkdir()
            link = folder / "loop"
            link.symlink_to(link)
            self.assertEqual([item["entry"] for item in b.skill_entries(folder)], ["loop"])

    def test_a_missing_org_prints_json_and_does_not_write(self):
        text = self.problems(org="acme", environment=["github.com/other"])
        self.assertIn("자동으로 쓰지 않는다", text)
        self.assertIn('고치는 명령: {"autoMode": {"environment": ["$defaults", "Source control: github.com/acme and all repos under it"]}}', text)
        # The printed advice must resolve the warning, and must keep the built-in entries ("$defaults").
        snippet = next(line.split("고치는 명령: ", 1)[1] for line in text.splitlines() if line.startswith("doctor: 고치는 명령: {"))
        environment = json.loads(snippet)["autoMode"]["environment"]
        self.assertIn("$defaults", environment)
        self.assertNotIn("autoMode", self.problems(org="acme", environment=environment))

    def test_a_missing_claude_or_mise_does_not_require_itself(self):
        missing = {"python": "3.12.0", "git": "2.39.0", "gh": "2.40.0", "claude": None, "mise": "2026.1.0"}
        self.assertIn("고치는 명령: curl -fsSL https://claude.ai/install.sh | bash", self.problems(versions=missing))
        text = self.problems(versions=missing, want={"claude": "2.1.89"})
        self.assertIn("고치는 명령: curl -fsSL https://claude.ai/install.sh | bash -s 2.1.89", text)
        self.assertNotIn("claude update", text)
        windows = self.problems(versions=missing, want={"claude": "2.1.89"}, os="win32")
        self.assertIn("PowerShell에서 & ([scriptblock]::Create((irm https://claude.ai/install.ps1))) 2.1.89", windows)
        mismatch = self.problems(want={"claude": "2.1.0"})
        self.assertIn("고치는 명령: claude update", mismatch)
        no_mise = {"python": "3.12.0", "git": "2.39.0", "gh": "2.40.0", "claude": "1.0.0", "mise": None}
        mac = self.problems(versions=no_mise, os="darwin")
        self.assertIn("고치는 명령: brew install mise", mac)
        self.assertNotIn("mise install mise", mac)
        linux = self.problems(versions=no_mise, os="linux")
        self.assertIn("고치는 명령: curl -fsSL https://mise.run | sh", linux)
        self.assertNotIn("mise install mise", linux)
        for os_name in ("darwin", "linux"):
            with self.subTest(os=os_name):
                text = self.problems(versions=no_mise, os=os_name, want={"mise": "2026.10.4"})
                self.assertIn("mise_dir=$(mktemp -d) && curl -fsSL https://mise.run", text)
                self.assertIn('MISE_VERSION=v2026.10.4 MISE_INSTALL_PATH="$mise_dir/mise" sh', text)
        windows_mise = self.problems(versions=no_mise, os="win32", want={"mise": "2026.10.4"})
        self.assertIn("Start-Job -ArgumentList '2026.10.4', ", windows_mise)
        self.assertIn("$env:MISE_VERSION = $release", windows_mise)
        self.assertIn("$env:MISE_INSTALL_PATH = Join-Path $miseDir 'mise.exe'", windows_mise)
        self.assertIn("$env:MISE_INSTALL_MODIFY_PATH = '0'", windows_mise)
        self.assertIn("irm https://mise.run/powershell | iex", windows_mise)
        self.assertIn("$ErrorActionPreference = 'Continue'\n"
                      "  & $python -I $baseline doctor 2>&1 | ForEach-Object { $_.ToString() }\n"
                      "} | Receive-Job -Wait -AutoRemoveJob", windows_mise)

    def test_a_version_prefix_instructions_require_a_matching_full_release(self):
        text = self.problems(want={"mise": "2026.10"})
        self.assertIn("기준 2026.10에 맞는 전체 릴리스 판으로 VERSION을 바꾼다", text)
        self.assertIn("mise self-update --no-plugins VERSION", text)

    def test_an_older_mise_pin_uses_a_separate_installation(self):
        versions = dict.fromkeys(("python", "git", "gh", "claude", "mise"), "2026.11.13")
        for expected, version in (("2026.10", "VERSION"), ("2026.10.4", "2026.10.4")):
            with self.subTest(expected=expected):
                text = self.problems(versions=versions, want={"mise": expected})
                self.assertIn(f"mise 판이 다르다. 지금 2026.11.13, 기준 {expected}", text)
                self.assertIn(f'MISE_VERSION=v{version} MISE_INSTALL_PATH="$mise_dir/mise" sh', text)
                self.assertIn('PATH="$mise_dir:$PATH"', text)
                self.assertIn("baseline.py", text)
                self.assertNotIn("mise self-update", text)

    def test_the_isolated_recheck_preserves_the_original_paths(self):
        import baseline as b
        from unittest.mock import patch

        repo = Path("/fixture/Sam's repo")
        python = "/fixture/O’Brien tools/python.exe"
        script = str(repo / ".baseline/baseline.py")
        with patch.object(b, "repo_root", return_value=repo), patch.object(b.sys, "executable", python), \
                patch.object(b, "__file__", script):
            text = self.problems(os="win32", want={"mise": "0.9.0"})
        self.assertIn("'0.9.0', '/fixture/Sam''s repo', '/fixture/O’’Brien tools/python.exe', "
                      "'/fixture/Sam''s repo/.baseline/baseline.py'", text)

    def test_an_untrusted_mise_toml_prints_mise_trust(self):
        text = self.problems(mise_toml="/home/u/repo/.mise.toml", mise_trusted=False)
        self.assertIn("고치는 명령: mise trust /home/u/repo/.mise.toml", text)
        home = self.problems(mise_toml="~/repo/mise.local.toml", mise_trusted=False)
        self.assertIn("고치는 명령: mise trust " + os.path.expanduser("~/repo/mise.local.toml"), home)
        self.assertNotIn("mise trust '~", home)

    def test_a_failed_mise_config_ls_is_a_problem_not_a_pass(self):
        text = self.problems(mise_failed="mise ERROR failed to parse .mise.toml")
        self.assertIn("doctor: mise config ls가 실패했다: mise ERROR failed to parse .mise.toml", text)
        self.assertNotIn("mise config ls가 실패했다", self.problems())

    def test_sandbox_on_linux_or_wsl2_requires_bubblewrap_and_socat(self):
        text = self.problems(sandbox=True, os="linux", have_bubblewrap=False, have_socat=False)
        self.assertIn("고치는 명령: sudo apt install bubblewrap", text)
        self.assertIn("고치는 명령: sudo apt install socat", text)
        quiet = self.problems(sandbox=True, os="darwin", have_bubblewrap=False, have_socat=False)
        self.assertNotIn("bubblewrap", quiet)
        wsl = self.problems(sandbox=True, os="linux", wsl=True, wsl_version=2, have_bubblewrap=True, have_socat=False)
        self.assertIn("socat", wsl)
        self.assertNotIn("bubblewrap", wsl)

    def test_a_matching_machine_passes(self):
        self.assertEqual(self.problems(), "")

    def test_an_unreadable_version_is_not_copied_into_the_command(self):
        text = self.problems(want={"python": "3.12; echo x"})
        self.assertIn("python 기준 판을 읽을 수 없다", text)
        self.assertNotIn("echo x", text)
        self.assertNotIn("mise install python@", text)

    def test_an_unsafe_skill_entry_is_not_removed(self):
        text = self.problems(skills_repo=["tdd"], skills_user=[{"entry": "../../.ssh", "names": ["tdd"]}])
        self.assertIn("고치는 명령을 만들지 못했다", text)
        self.assertNotIn("rm -rf", text)
        self.assertNotIn(".ssh", text)

    def test_a_longer_installed_version_matches_the_pin(self):
        versions = {"python": "3.12.16", "git": "2.45.1", "gh": "2.60.0", "claude": "2.1.330", "mise": "2026.11.9"}
        self.assertEqual(self.problems(versions=versions, want={"python": "3.12"}), "")

    def test_a_pinned_git_and_another_tool_print_their_own_commands(self):
        text = self.problems(want={"git": "2.45", "godot": "4.3"},
                             versions={"python": "3.12.0", "git": "2.39.0", "gh": "2.40.0", "claude": "1.0.0",
                                       "mise": "2026.1.0", "godot": "4.2.0"})
        self.assertIn("고치는 명령: mise install git@2.45", text)
        self.assertIn("고치는 명령: AGENTS.md 길잡이의 설치법으로 godot 4.3을 설치한다", text)

    def test_windows_git_version_string_on_wsl(self):
        text = self.problems(wsl=True, wsl_version=2, git_version="git version 2.40.0.windows.1")
        self.assertIn("고치는 명령: sudo apt install git", text)
        quiet = self.problems(wsl=False, git_version="git version 2.40.0.windows.1")
        self.assertNotIn("Windows git", quiet)

    def test_mise_pins_and_trust_show(self):
        import baseline as b
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        error = (f"mise ERROR Config files in {folder}/mise.local.toml are not trusted.\n"
                 "Trust them with `mise trust`.\n")
        self.assertEqual(b.untrusted_config(error), f"{folder}/mise.local.toml")
        self.assertIsNone(b.untrusted_config("Path  Tools\n.mise.toml  node\n"))
        text = 'min_version = "2026.11.0"\n\n[tools]\npython = "3.12"\n'
        self.assertEqual(b.pins_from({}, text, "2026.11.9"), {"python": "3.12"})
        self.assertEqual(b.pins_from({}, text, "2026.10.0")["mise"], "2026.11.0")
        self.assertEqual(b.pins_from({}, text, None)["mise"], "2026.11.0")
        self.assertEqual(b.pins_from({"claude": "2.1.283"}, "", "2026.11.9"), {"claude": "2.1.283"})
        self.assertEqual(b.pins_from({"mise": "2026.1.0"}, text, "2026.11.9")["mise"], "2026.11.0")
        self.assertEqual(b.pins_from({"mise": "2026.12.0"}, 'min_version = "2026.11.0"\n', "2026.12.1")["mise"], "2026.12.0")
        self.assertEqual(b.pins_from({"mise": "2026.12.0"}, text, "2026.10.0")["mise"], "2026.12.0")
        self.assertNotIn("./probe", b.pins_from({"./probe": "1.0.0", "godot": "4.3"}, "", None))
        self.assertEqual(b.version_binary("godot"), "godot")
        self.assertEqual(b.version_binary("python"), "python3")
        self.assertIsNone(b.version_binary("./probe"))
        self.assertIsNone(b.version_binary("a/b"))
        (folder / ".claude/skills/tdd").mkdir(parents=True)
        (folder / ".claude/skills/mine").mkdir()
        self.assertEqual(b.repo_skill_names(folder), ["tdd"])

    def test_stdin_facts_print_the_fix_command(self):
        import json
        facts = {"versions": {"python": "3.9.6", "git": "2.39.0", "gh": "2.40.0", "claude": "1.0.0", "mise": "2026.1.0"},
                 "want": {"mise": "2026.11.0"}, "os": "linux", "wsl": False, "repo": "/home/u/repo",
                 "git_path": "/usr/bin/git", "skills_repo": [], "skills_user": [], "org": "acme",
                 "environment": ["github.com/acme"], "mise_toml": None, "mise_trusted": True,
                 "sandbox": False, "have_bubblewrap": True, "have_socat": True}
        result = subprocess.run([sys.executable, "-I", str(ROOT / "baseline.py"), "doctor"],
                                input=json.dumps(facts), capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("직접 설치: mise self-update --no-plugins 2026.11.0", result.stderr)
        self.assertIn("패키지 관리자로 설치했다면 같은 관리자로 기준 판을 설치한다", result.stderr)
        self.assertNotIn("mise install mise", result.stderr)

    def test_a_linked_or_unreadable_mise_file_is_not_parsed(self):
        import baseline as b
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        secret = folder / "secret.toml"
        secret.write_text('min_version = "9.9.9"\n[tools]\npython = "9.8.7"\n', encoding="utf-8")
        (folder / ".mise.toml").symlink_to(secret)
        (folder / ".claude").mkdir()
        target = folder / "other.json"
        target.write_text('{"sandbox": {"enabled": true}}\n', encoding="utf-8")
        (folder / ".claude/settings.json").symlink_to(target)
        self.assertEqual(b.repo_bytes(folder, ".mise.toml"), (None, True))
        self.assertEqual(b.repo_bytes(folder, ".claude/settings.json"), (None, True))
        facts = b.gather_doctor(folder)
        self.assertTrue(facts["mise_unreadable"])
        self.assertNotIn("9.9.9", facts["want"].get("mise", ""))
        self.assertNotEqual(facts["want"].get("python"), "9.8.7")
        text = "\n".join(b.doctor_problems(facts))
        self.assertIn(".mise.toml을 읽지 못했다", text)
        self.assertIn(".claude/settings.json을 읽지 못했다", text)
        self.assertNotIn("9.8.7", text)
        (folder / ".mise.toml").unlink()
        (folder / ".mise.toml").write_bytes(b"\xff")
        self.assertTrue(b.gather_doctor(folder)["mise_unreadable"])
        (folder / ".mise.toml").write_bytes(b"x" * (b.MAX_READ + 1))
        self.assertTrue(b.gather_doctor(folder)["mise_unreadable"])

    def test_project_settings_errors_are_reported_and_missing_files_are_allowed(self):
        import baseline as b
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            project_settings = folder / ".claude/settings.json"
            local_settings = folder / ".claude/settings.local.json"
            project_settings.parent.mkdir()
            project_settings.write_bytes(b"x" * (b.MAX_READ + 1))
            for content in (b"", b"[]", b'{"sandbox":', b"\xff"):
                with self.subTest(content=content):
                    local_settings.write_bytes(content)
                    facts = b.gather_doctor(folder)
                    text = self.problems(project_settings_unreadable=facts["project_settings_unreadable"])
                    self.assertIn(".claude/settings.json을 읽지 못했다", text)
                    self.assertIn(".claude/settings.local.json을 읽지 못했다", text)
            project_settings.unlink()
            local_settings.write_text("{}", encoding="utf-8")
            facts = b.gather_doctor(folder)
            self.assertEqual(self.problems(project_settings_unreadable=facts["project_settings_unreadable"]), "")

    def test_oversized_stdin_is_refused(self):
        import baseline as b
        result = subprocess.run([sys.executable, "-I", str(ROOT / "baseline.py"), "doctor"],
                                input="x" * (b.MAX_READ + 1), capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("너무 크다", result.stderr)


if __name__ == "__main__":
    unittest.main()
