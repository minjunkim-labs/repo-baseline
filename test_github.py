"""baseline.py github plan|apply against a fake GitHub, and the ops check.

Ported from tools/test_github_settings.py, tools/test_apply_github_settings.py and tools/test_check_ops.py
(v1); each v1 case keeps its name here.
"""
import copy
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import baseline as b

ROOT = Path(__file__).resolve().parent
BASELINE = {
    "schema_version": 1, "repository": "owner/repo", "repository_id": 12, "default_branch": "main",
    "expected": {
        "repository": {
            "default_branch": "main", "visibility": "private", "allow_merge_commit": False,
            "allow_rebase_merge": False, "allow_squash_merge": True, "allow_auto_merge": False,
            "delete_branch_on_merge": True, "allow_update_branch": True,
            "squash_merge_commit_title": "PR_TITLE", "squash_merge_commit_message": "PR_BODY",
            "security_and_analysis": {
                name: {"status": "enabled"} for name in
                ("dependabot_security_updates", "secret_scanning", "secret_scanning_push_protection")
            },
        },
        "protection": {
            "required_status_checks": {"strict": True, "checks": [{"context": "CI", "app_id": 15368}]},
            "required_pull_request_reviews": {
                "required_approving_review_count": 0, "dismiss_stale_reviews": True,
                "require_code_owner_reviews": False, "require_last_push_approval": False,
            },
            **{name: {"enabled": enabled} for name, enabled in {
                "enforce_admins": True, "required_linear_history": True,
                "required_conversation_resolution": True, "allow_force_pushes": False,
                "allow_deletions": False, "lock_branch": False,
            }.items()},
        },
        "rulesets": [], "actions": {"enabled": True, "allowed_actions": "selected", "sha_pinning_required": True},
        "allowed_actions": {"github_owned_allowed": True, "verified_allowed": False, "patterns_allowed": []},
        "workflow_token": {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False},
        "fork_policy": {"approval_policy": "all_external_contributors"},
        "immutable_releases": {"enabled": True}, "private_vulnerability_reporting": {"enabled": True},
        "dependabot_alerts": {"enabled": True},
        "codeql": {"state": "configured"},
    },
}
PREFIX = f"repos/{BASELINE['repository']}"
PROTECTION = "branches/main/protection"
QUEUE = {
    "name": "merge-queue", "target": "branch", "enforcement": "active", "bypass_actors": [],
    "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
    "rules": [{"type": "merge_queue", "parameters": {"merge_method": "SQUASH"}}],
}


def labels():
    """Status labels as GitHub lists them."""
    return [{"id": i, "url": "x", "default": False, **label} for i, label in enumerate(copy.deepcopy(b.LABELS))]


def label_page(rel, items):
    page = int(rel.split("&page=")[1])
    return copy.deepcopy(items[(page - 1) * 100:page * 100])


def advanced(profile):
    """The project's profile as an advanced CodeQL setup, whatever setup the project uses."""
    profile = copy.deepcopy(profile)
    profile["expected"]["codeql"] = {"state": "not-configured"}
    profile["expected"].setdefault("codeql_workflow", {"path": ".github/workflows/codeql.yml", "state": "active"})
    return profile


def http_error(path, status):
    return subprocess.CalledProcessError(1, ["gh", "api", path], stderr=f"gh: error (HTTP {status})")


def project(test, profile):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    root = Path(folder.name)
    (root / ".github").mkdir()
    (root / b.GITHUB_PROFILE).write_text(json.dumps(profile))
    return root


def run(test, profile, read, write=None, apply=False, template=None):
    """github plan or apply on a checkout holding profile; template=None uses the real common values."""
    stdout, stderr = io.StringIO(), io.StringIO()
    common = b.GITHUB_SETTINGS if template is None else template
    def no_write(method, path, body):
        test.fail(f"plan wrote {method} {path}")
    with patch.object(b, "GITHUB_SETTINGS", common), redirect_stdout(stdout), redirect_stderr(stderr):
        code = b.github(project(test, profile), apply, read=read, write=write or no_write, sleep=lambda seconds: None)
    return code, stdout.getvalue(), stderr.getvalue()


class FakeGitHub:
    """Stores settings in GET shape and applies writes the way GitHub reports them back."""

    def __init__(self, profile=BASELINE, fresh=False):
        expected = copy.deepcopy(profile["expected"])
        self.metadata = {"id": profile["repository_id"], "full_name": profile["repository"], **expected["repository"]}
        self.state = {b.endpoint(name, profile["default_branch"]): value
                      for name, value in expected.items() if name not in ("repository", "dependabot_alerts")}
        self.state[PROTECTION] = self.protection_view(self.state[PROTECTION])
        self.rulesets = dict(enumerate(self.state.pop("rulesets"), start=1))
        self.alerts = expected["dependabot_alerts"]["enabled"]
        self.labels = labels()
        self.codeql_pending = 0
        self.codeql_404s_after_write = 0
        self.writes, self.fail_on = [], None
        if fresh:
            self.metadata.update(allow_merge_commit=True, allow_rebase_merge=True, allow_auto_merge=False,
                                 delete_branch_on_merge=False, allow_update_branch=False,
                                 squash_merge_commit_title="COMMIT_OR_PR_TITLE",
                                 squash_merge_commit_message="COMMIT_MESSAGES")
            self.metadata["security_and_analysis"] = {
                key: {"status": "disabled"} for key in self.metadata["security_and_analysis"]}
            self.alerts = False
            self.labels = [{"name": "bug", "color": "d73a4a", "description": "Something isn't working"},
                           {"name": "wontfix", "color": "FFFFFF", "description": "This will not be worked on"}]
            self.state.update({
                PROTECTION: None,
                "actions/permissions": {"enabled": True, "allowed_actions": "all", "sha_pinning_required": False},
                "actions/permissions/workflow": {"default_workflow_permissions": "write",
                                                 "can_approve_pull_request_reviews": True},
                "actions/permissions/fork-pr-contributor-approval": {"approval_policy": "first_time_contributors"},
                "immutable-releases": {"enabled": False, "enforced_by_owner": False},
                "private-vulnerability-reporting": {"enabled": False},
                "code-scanning/default-setup": {"state": "not-configured"},
            })

    @staticmethod
    def protection_view(expected):
        view = copy.deepcopy(expected)
        view.update({key: {"enabled": False} for key in b.UNMANAGED_PROTECTION})
        view["restrictions"] = None
        return view

    def read(self, path):
        rel = path[len(PREFIX):].lstrip("/") if path.startswith(PREFIX) else path
        if rel == "":
            return copy.deepcopy(self.metadata)
        if rel.startswith("labels?"):
            return label_page(rel, self.labels)
        if rel == "vulnerability-alerts":
            if self.alerts:
                return None
            raise http_error(path, 404)
        if rel == "actions/permissions/selected-actions" and self.state["actions/permissions"]["allowed_actions"] != "selected":
            raise http_error(path, 409)
        if rel == "code-scanning/default-setup" and self.codeql_404s_after_write and self.writes:
            self.codeql_404s_after_write -= 1
            raise http_error(path, 404)
        if rel == "code-scanning/default-setup" and self.codeql_pending:
            self.codeql_pending -= 1
            return {"state": "not-configured"}
        if rel.startswith("rulesets?includes_parents=false&"):
            return label_page(rel, [{"id": key, "name": value["name"], "source_type": "Repository"}
                                    for key, value in self.rulesets.items()])
        if rel.startswith("rulesets/"):
            ruleset = self.rulesets[int(rel.split("/")[1])]
            return {"id": int(rel.split("/")[1]), "node_id": "RRS_x", "source_type": "Repository",
                    "current_user_can_bypass": "never", **copy.deepcopy(ruleset)}
        if self.state.get(rel) is None:
            raise http_error(path, 404)
        return copy.deepcopy(self.state[rel])

    def write(self, method, path, body):
        rel = path[len(PREFIX):].lstrip("/")
        if rel == self.fail_on:
            raise http_error(path, 403)
        self.writes.append((method, rel))
        on = method == "PUT"
        if rel == "":
            body = copy.deepcopy(body)
            security = body.pop("security_and_analysis", {})
            self.metadata.update(body)
            self.metadata["security_and_analysis"].update(security)
        elif rel == "labels":
            self.labels.append(copy.deepcopy(body))
        elif rel.startswith("labels/"):
            label, = [label for label in self.labels if b.quote(label["name"], safe="") == rel.split("/", 1)[1]]
            label.update(name=body["new_name"], color=body["color"], description=body["description"])
        elif rel == "automated-security-fixes":
            self.metadata["security_and_analysis"]["dependabot_security_updates"] = {
                "status": "enabled" if on else "disabled"}
        elif rel == "vulnerability-alerts":
            self.alerts = on
        elif rel == "immutable-releases":
            self.state[rel] = {"enabled": on, "enforced_by_owner": False}
        elif rel == "private-vulnerability-reporting":
            self.state[rel] = {"enabled": on}
        elif rel == "code-scanning/default-setup":
            self.state[rel] = {"state": body["state"], "languages": ["python"]}
        elif rel == "rulesets":
            self.rulesets[max(self.rulesets, default=0) + 1] = copy.deepcopy(body)
        elif rel.startswith("rulesets/"):
            self.rulesets[int(rel.split("/")[1])] = copy.deepcopy(body)
        elif rel == PROTECTION:
            self.state[rel] = self.protection_view({
                "required_status_checks": dict(body["required_status_checks"]),
                "enforce_admins": {"enabled": body["enforce_admins"]},
                "required_pull_request_reviews": dict(body["required_pull_request_reviews"]),
                **{flag: {"enabled": body[flag]} for flag in b.PROTECTION_FLAGS},
            })
        else:
            self.state[rel] = copy.deepcopy(body)


class SettingsAuditTests(unittest.TestCase):
    """v1 tools/test_github_settings.py: the read-only comparison (now github plan and the audit after apply)."""

    def test_missing_security_field_is_drift(self):
        self.assertEqual(b.differences({"secret_scanning": {"status": "enabled"}}, {}), ["secret_scanning"])

    def test_checks_ignore_order_but_reject_extra_or_duplicate_entries(self):
        expected = [{"context": "CI", "app_id": 15368}, {"context": "policy", "app_id": 15368}]
        self.assertEqual(b.differences(expected, list(reversed(expected)), "checks"), [])
        self.assertEqual(b.differences(expected, expected + [expected[0]], "checks"), ["checks"])

    def test_wrong_check_app_and_boolean_types_are_not_accepted(self):
        self.assertEqual(b.differences([{"context": "CI", "app_id": 15368}],
                                       [{"context": "CI", "app_id": 1}], "checks"), ["checks"])
        self.assertEqual(b.differences(True, 1, "enabled"), ["enabled"])

    def test_default_setup_profile_has_no_workflow_controls(self):
        profile = advanced(BASELINE)
        profile["expected"]["codeql"] = {"state": "configured"}
        with self.assertRaisesRegex(ValueError, "필수 항목"):
            b.validate_profile(profile)
        for name in b.ADVANCED_CODEQL:
            del profile["expected"][name]
        b.validate_profile(profile)

    def test_retired_workflow_pin_is_refused_by_name(self):
        profile = advanced(BASELINE)
        profile["expected"]["codeql_main_source"] = {"path": ".github/workflows/codeql.yml", "type": "file", "sha": "0" * 40}
        with self.assertRaisesRegex(ValueError, "codeql_main_source"):
            b.validate_profile(profile)

    def profile(self):
        return copy.deepcopy(BASELINE)

    def reader(self, path):
        profile = self.profile()
        if path == "repos/owner/repo":
            return {"id": 12, "full_name": "owner/repo", **profile["expected"]["repository"]}
        if path.endswith("vulnerability-alerts"):
            return None
        if path.startswith("repos/owner/repo/labels?"):
            return label_page(path, labels())
        endpoints = {
            "branches/main/protection": "protection", "rulesets?includes_parents=false&per_page=100&page=1": "rulesets",
            "actions/permissions": "actions", "actions/permissions/selected-actions": "allowed_actions",
            "actions/permissions/workflow": "workflow_token",
            "actions/permissions/fork-pr-contributor-approval": "fork_policy",
            "immutable-releases": "immutable_releases", "code-scanning/default-setup": "codeql",
            "private-vulnerability-reporting": "private_vulnerability_reporting",
            "actions/workflows/codeql.yml": "codeql_workflow",
        }
        return copy.deepcopy(profile["expected"][endpoints[path[len("repos/owner/repo/"):]]])

    def test_live_reader_receives_only_get_paths_and_detects_drift(self):
        calls = []
        def read(path):
            calls.append(path)
            value = self.reader(path)
            if len(calls) == 1:
                value["allow_merge_commit"] = True
            return value
        self.assertEqual(b.audit(self.profile(), read), ["repository.allow_merge_commit"])
        self.assertEqual(len(calls), len(self.profile()["expected"]) + 1)
        self.assertTrue(all(path.startswith("repos/owner/repo") for path in calls))

    def test_rulesets_compare_the_rule_not_ids_or_timestamps(self):
        profile = self.profile()
        profile["expected"]["rulesets"] = [QUEUE]
        live = {"id": 7, "node_id": "RRS_x", "created_at": "2026-11-16T00:00:00Z", **copy.deepcopy(QUEUE)}
        def read(path):
            if path.endswith("/rulesets?includes_parents=false&per_page=100&page=1"):
                return [{"id": 7, "name": "merge-queue"}]
            if path.endswith("/rulesets/7"):
                return copy.deepcopy(live)
            return self.reader(path)
        self.assertEqual(b.audit(profile, read), [])
        live["rules"][0]["parameters"]["new_github_field"] = 3
        self.assertEqual(b.audit(profile, read), [])
        live["rules"][0]["parameters"]["merge_method"] = "MERGE"
        self.assertEqual(b.audit(profile, read), ["rulesets"])
        del live["rules"][0]["parameters"]["merge_method"]
        self.assertEqual(b.audit(profile, read), ["rulesets"])
        live["rules"][0]["parameters"]["merge_method"] = "SQUASH"
        live["rules"].append({"type": "deletion"})
        self.assertEqual(b.audit(profile, read), ["rulesets"])
        self.assertEqual(b.known_parameters([{"name": "q", "rules": []}], [{"name": "q", "rules": None}]),
                         [{"name": "q", "rules": None}])

    def test_rulesets_need_every_field_and_unique_names(self):
        profile = self.profile()
        profile["expected"]["rulesets"] = [{"name": "merge-queue"}]
        with self.assertRaisesRegex(ValueError, "ruleset 목록"):
            b.validate_profile(profile)
        queue = dict({key: [] for key in b.RULESET_FIELDS}, name="q")
        profile["expected"]["rulesets"] = [queue, queue]
        with self.assertRaisesRegex(ValueError, "겹친다"):
            b.validate_profile(profile)

    def test_wrong_repository_and_request_paths_stop_before_extra_reads(self):
        for value in ["owner/repo?bad", "../repo", "https://github.com/owner/repo"]:
            profile = self.profile()
            profile["repository"] = value
            with self.assertRaises(ValueError):
                b.audit(profile, lambda _: self.fail("Invalid repository reached the API"))
        with self.assertRaises(ValueError):
            b.audit(self.profile(), lambda _: {"id": 13, "full_name": "owner/repo"})

    def test_permission_failure_is_unverified_not_disabled_or_pass(self):
        def read(path):
            if path.endswith("vulnerability-alerts"):
                raise PermissionError("no access")
            return self.reader(path)
        with self.assertRaises(PermissionError):
            b.audit(self.profile(), read)
        self.assertEqual(run(self, self.profile(), read)[0], 2)

    def test_unknown_endpoint_is_rejected(self):
        profile = self.profile()
        profile["expected"]["secrets"] = {}
        with self.assertRaises(ValueError):
            b.audit(profile, self.reader)

    def test_incomplete_baselines_are_unverified_before_network_access(self):
        for expected in [{}, [], None]:
            profile = self.profile()
            profile["expected"] = expected
            code, out, err = run(self, profile, lambda _: self.fail("Incomplete baseline reached network"))
            self.assertEqual((code, out), (2, ""))
            self.assertIn("실패", err)
        for control in self.profile()["expected"]:
            profile = self.profile()
            del profile["expected"][control]
            self.assertEqual(run(self, profile, lambda _: self.fail("Missing control reached network"), template={})[0], 2)
        profile = self.profile()
        del profile["expected"]["protection"]["enforce_admins"]["enabled"]
        self.assertEqual(run(self, profile, lambda _: self.fail("Missing protection reached network"), template={})[0], 2)

    def test_invalid_data_and_lookup_errors_are_unverified(self):
        profile = self.profile()
        profile["default_branch"] = None
        self.assertEqual(run(self, profile, self.reader)[0], 2)
        self.assertEqual(run(self, self.profile(), lambda _: None)[0], 2)
        def read(path):
            raise PermissionError("no access")
        code, out, err = run(self, self.profile(), read)
        self.assertEqual(code, 2)
        self.assertNotIn("차이", out)
        self.assertIn("실패", err)

    def test_extra_non_protection_field_reports_drift_without_schema_crash(self):
        profile = self.profile()
        profile["expected"]["repository"]["required_status_checks"] = False
        code, out, err = run(self, profile, self.reader)
        self.assertEqual((code, err), (1, ""))
        self.assertIn("repository.required_status_checks", out)

    def exception(self, status="unsupported"):
        return {"status": status, "reason": "Private repository plan lacks this feature",
                "evidence": "GitHub documentation and repository setup review"}

    def test_declared_unsupported_control_is_limited_and_other_drift_still_fails(self):
        profile = self.profile()
        del profile["expected"]["protection"]
        profile["exceptions"] = {"protection": self.exception()}
        def read(path):
            self.assertFalse(path.endswith("/protection"), "Unavailable control must not be queried")
            return self.reader(path)
        code, out, err = run(self, profile, read)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("예외(unsupported): protection", out)
        self.assertIn("선언한 예외는 확인하지 않았다", out)
        profile["expected"]["actions"]["enabled"] = False
        self.assertEqual(run(self, profile, read)[0], 1)

    def test_nested_unavailable_fields_and_codeql_language_exception(self):
        profile = advanced(self.profile())
        for name in ("codeql", *b.ADVANCED_CODEQL):
            del profile["expected"][name]
        del profile["expected"]["repository"]["security_and_analysis"]["secret_scanning"]
        del profile["expected"]["actions"]["sha_pinning_required"]
        profile["exceptions"] = {
            "codeql": self.exception("not_applicable"),
            "repository.security_and_analysis.secret_scanning.status": self.exception(),
            "actions.sha_pinning_required": self.exception(),
        }
        def read(path):
            self.assertNotIn("code-scanning", path)
            self.assertNotIn("codeql.yml", path)
            result = self.reader(path)
            if path == "repos/owner/repo":
                del result["security_and_analysis"]["secret_scanning"]
            elif path.endswith("actions/permissions"):
                del result["sha_pinning_required"]
            return result
        code, out, err = run(self, profile, read)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("예외(not_applicable): codeql", out)

    def test_invalid_exceptions_cannot_erase_required_controls(self):
        cases = [None, {"protection": {}}, {"secrets": self.exception()},
                 {"repository.allow_squash_merge": self.exception()},
                 {"protection": self.exception("unverified")},
                 {"protection": dict(self.exception(), evidence=" ")},
                 {"protection": self.exception(), "actions": self.exception(),
                  "actions.sha_pinning_required": self.exception()}]
        for exceptions in cases:
            profile = self.profile()
            del profile["expected"]["protection"]
            profile["exceptions"] = exceptions
            with self.subTest(exceptions=exceptions):
                self.assertEqual(run(self, profile, lambda _: self.fail("Invalid exception reached API"))[0], 2)
        profile = self.profile()
        profile["exceptions"] = {"protection": self.exception()}
        self.assertEqual(run(self, profile, lambda _: self.fail("Conflicting expectation reached API"))[0], 2)

    def test_403_and_404_do_not_automatically_become_availability_exceptions(self):
        for code in (403, 404):
            def read(path):
                if path.endswith("/protection"):
                    raise http_error(path, code)
                return self.reader(path)
            status, out, err = run(self, self.profile(), read)
            if code == 403:
                self.assertEqual((status, out.count("차이")), (2, 0))
                self.assertIn("실패", err)
            else:
                self.assertEqual(status, 1)
                self.assertIn('차이: protection.enforce_admins.enabled: "<not set>" -> true', out)
            self.assertNotIn("차이 없음", out)

    def own_values(self):
        """A project file with only the values that differ per repository."""
        return {
            "repository": "owner/repo", "repository_id": 12,
            "expected": {
                "protection": {"required_status_checks": {"checks": [{"context": "ci", "app_id": 15368}]}},
                "allowed_actions": {"patterns_allowed": []},
            },
        }

    def test_project_file_with_own_values_takes_common_values_from_the_template(self):
        profile = b.merged(self.own_values())
        b.validate_profile(profile)
        b.validate_target(profile)
        self.assertIs(profile["expected"]["protection"]["required_status_checks"]["strict"], False)
        self.assertEqual(profile["expected"]["rulesets"], b.GITHUB_SETTINGS["expected"]["rulesets"])
        self.assertEqual(profile["expected"]["protection"]["required_status_checks"]["checks"],
                         [{"context": "ci", "app_id": 15368}])
        server = copy.deepcopy(profile["expected"])
        def read(path):
            rel = path[len("repos/owner/repo"):].lstrip("/")
            if rel.startswith("labels?"):
                return label_page(rel, labels())
            views = {"": {"id": 12, "full_name": "owner/repo", **server["repository"]},
                     "rulesets?includes_parents=false&per_page=100&page=1": [{"id": 1}], "rulesets/1": server["rulesets"][0],
                     "branches/main/protection": server["protection"], "actions/permissions": server["actions"],
                     "actions/permissions/selected-actions": server["allowed_actions"],
                     "actions/permissions/workflow": server["workflow_token"],
                     "actions/permissions/fork-pr-contributor-approval": server["fork_policy"],
                     "immutable-releases": server["immutable_releases"],
                     "private-vulnerability-reporting": server["private_vulnerability_reporting"],
                     "code-scanning/default-setup": server["codeql"], "vulnerability-alerts": None}
            return copy.deepcopy(views[rel])
        code, out, err = run(self, self.own_values(), read)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"공통값은 baseline.py {b.VERSION}", out)
        server["protection"]["required_status_checks"]["strict"] = True
        code, out, _ = run(self, self.own_values(), read)
        self.assertEqual(code, 1)
        self.assertIn("protection.required_status_checks.strict", out)

    def test_project_values_win_and_full_copies_merge_to_themselves(self):
        self.assertEqual(b.merged(self.profile()), self.profile())
        values = self.own_values()
        values["expected"]["protection"]["required_status_checks"]["strict"] = True
        values["expected"]["rulesets"] = []
        profile = b.merged(values)
        self.assertIs(profile["expected"]["protection"]["required_status_checks"]["strict"], True)
        self.assertEqual(profile["expected"]["rulesets"], [])
        self.assertIs(profile["expected"]["protection"]["enforce_admins"]["enabled"], True)

    def test_exceptions_drop_template_values_and_unfilled_values_stop_before_reads(self):
        values = self.own_values()
        values["exceptions"] = {"codeql": self.exception("not_applicable"),
                                "repository.security_and_analysis.secret_scanning.status": self.exception()}
        profile = b.merged(values)
        b.validate_profile(profile)
        self.assertNotIn("codeql", profile["expected"])
        self.assertNotIn("secret_scanning", profile["expected"]["repository"]["security_and_analysis"])
        for key in ("repository", "expected"):
            values = self.own_values()
            if key == "repository":
                del values["repository"]
            else:
                del values["expected"]["allowed_actions"]
            with self.assertRaisesRegex(ValueError, "빈칸"):
                b.merged(values)
            code, out, err = run(self, values, lambda _: self.fail("Unfilled value reached network"))
            self.assertEqual((code, out), (2, ""))
            self.assertIn("실패", err)

    def test_main_pass_and_drift_have_distinct_exit_codes(self):
        code, out, err = run(self, self.profile(), self.reader)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("차이 없음: owner/repo", out)
        profile = self.profile()
        profile["expected"]["protection"]["enforce_admins"]["enabled"] = False
        code, out, err = run(self, profile, self.reader)
        self.assertEqual((code, err), (1, ""))
        self.assertIn("protection.enforce_admins.enabled", out)


class ApplyTests(unittest.TestCase):
    """v1 tools/test_apply_github_settings.py, plus the status labels."""

    def run_tool(self, server, profile=BASELINE, apply=False):
        return run(self, profile, server.read, server.write, apply)

    def test_matching_settings_need_no_writes(self):
        server = FakeGitHub()
        code, out, _ = self.run_tool(server, apply=True)
        self.assertEqual((code, server.writes), (0, []))
        self.assertIn("통과:", out)

    def test_plan_shows_current_and_baseline_values_and_only_reads(self):
        server = FakeGitHub(fresh=True)
        commands = []
        def gh(command, **kwargs):
            commands.append(command)
            data = server.read(command[4])
            return subprocess.CompletedProcess(command, 0, "" if data is None else json.dumps(data), "")
        stdout = io.StringIO()
        with patch.object(b.subprocess, "run", gh), redirect_stdout(stdout):
            code = b.github(project(self, BASELINE), False)
        out = stdout.getvalue()
        self.assertEqual(code, 1)
        self.assertEqual({command[3] for command in commands}, {"GET"})
        self.assertIn("차이: repository.allow_merge_commit: true -> false", out)
        self.assertIn('차이: protection.enforce_admins.enabled: "<not set>" -> true', out)
        self.assertIn("계획: PUT repos/owner/repo/branches/main/protection", out)
        self.assertIn("계획: POST repos/owner/repo/labels", out)
        self.assertIn("아무것도 쓰지 않았다", out)

    def test_protection_request_body(self):
        expected = copy.deepcopy(BASELINE["expected"]["protection"])
        expected["required_pull_request_reviews"]["dismissal_restrictions"] = {"users": [{"login": "lead"}]}
        [(method, path, body)] = b.writes_for("protection", expected, PREFIX, "main")
        self.assertEqual((method, path), ("PUT", f"{PREFIX}/{PROTECTION}"))
        self.assertEqual(body, {
            "required_status_checks": {"strict": True, "checks": [{"context": "CI", "app_id": 15368}]},
            "enforce_admins": True,
            "required_pull_request_reviews": {"required_approving_review_count": 0, "dismiss_stale_reviews": True,
                                              "require_code_owner_reviews": False, "require_last_push_approval": False},
            "restrictions": None, "required_linear_history": True, "allow_force_pushes": False,
            "allow_deletions": False, "required_conversation_resolution": True, "lock_branch": False,
        })

    def test_fresh_repository_reaches_baseline_and_audit_passes(self):
        server = FakeGitHub(fresh=True)
        server.codeql_pending = 3  # default setup turns on in the background
        server.codeql_404s_after_write = 1
        code, out, err = self.run_tool(server, apply=True)
        self.assertEqual(code, 0, out + err)
        self.assertIn("통과: owner/repo 설정과 라벨이 기준과 같다", out)
        self.assertEqual(b.audit(BASELINE, server.read), [])
        order = [rel for _, rel in server.writes]
        self.assertLess(order.index("vulnerability-alerts"), order.index("automated-security-fixes"))
        self.assertLess(order.index("actions/permissions"), order.index("actions/permissions/selected-actions"))
        self.assertEqual(b.settings_plan(BASELINE, server.read), ([], []))
        code, out, _ = self.run_tool(server)
        self.assertEqual(code, 0, out)
        self.assertIn("차이 없음: owner/repo", out)
        self.assertEqual({label["name"] for label in server.labels} - {"bug"},
                         {"needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix", "career-evidence", "wayfinder:map",
                          "wayfinder:research", "wayfinder:prototype", "wayfinder:grilling", "wayfinder:task"})
        self.assertIn({"name": "bug", "color": "d73a4a", "description": "Something isn't working"}, server.labels)

    def test_labels_are_created_or_fixed_and_never_deleted(self):
        server = FakeGitHub()
        server.labels = [dict(label) for label in labels() if label["name"] != "needs-info"]
        server.labels[0]["color"] = "000000"
        server.labels[1]["name"] = "NEEDS-TRIAGE" if server.labels[1]["name"] == "needs-triage" else server.labels[1]["name"]
        next(label for label in server.labels if label["name"] == "wontfix")["name"] = "Wontfix"
        server.labels.append({"name": "project-own", "color": "123456", "description": None})
        code, out, err = self.run_tool(server, apply=True)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(sorted(server.writes), sorted([
            ("PATCH", "labels/needs-triage"), ("POST", "labels"), ("PATCH", "labels/Wontfix")]))
        self.assertEqual(sorted(label["name"] for label in server.labels),
                         sorted([label["name"] for label in b.LABELS] + ["project-own"]))
        server.labels[0]["color"] = server.labels[0]["color"].upper()
        self.assertEqual(b.label_changes(server.read, PREFIX), [])

    def test_rulesets_are_read_across_pages(self):
        profile = copy.deepcopy(BASELINE)
        profile["expected"]["rulesets"] = [QUEUE]
        server = FakeGitHub()
        server.rulesets = {i: dict(copy.deepcopy(QUEUE), name=f"other-{i}") for i in range(1, 121)}
        server.rulesets[121] = copy.deepcopy(QUEUE)
        changes, manual = b.settings_plan(b.merged(profile), server.read)
        self.assertEqual(changes, [])
        self.assertEqual(len(manual), 120)

    def test_feature_turned_off_is_a_difference_after_apply_not_a_failure(self):
        profile = copy.deepcopy(BASELINE)
        profile["expected"]["dependabot_alerts"]["enabled"] = False
        profile["expected"]["repository"]["security_and_analysis"]["dependabot_security_updates"]["status"] = "disabled"
        server = FakeGitHub()
        self.assertEqual(self.run_tool(server, profile, apply=True)[0], 0)
        self.assertEqual(self.run_tool(server, profile, apply=True)[0], 0)
        drift = b.audit(advanced(BASELINE), server.read)
        self.assertLessEqual({"dependabot_alerts.enabled", "codeql_workflow"}, set(drift))

    def test_labels_are_read_across_pages(self):
        server = FakeGitHub()
        server.labels = [{"name": f"label-{i}", "color": "000000", "description": ""} for i in range(150)] + labels()
        self.assertEqual(b.label_changes(server.read, PREFIX), [])

    def test_switching_features_off_uses_delete(self):
        profile = copy.deepcopy(BASELINE)
        profile["expected"]["immutable_releases"]["enabled"] = False
        profile["expected"]["private_vulnerability_reporting"]["enabled"] = False
        profile["expected"]["repository"]["security_and_analysis"]["dependabot_security_updates"]["status"] = "disabled"
        server = FakeGitHub()
        self.assertEqual(self.run_tool(server, profile, apply=True)[0], 0)
        self.assertEqual(sorted(server.writes), sorted([
            ("PATCH", ""), ("DELETE", "automated-security-fixes"),
            ("DELETE", "immutable-releases"), ("DELETE", "private-vulnerability-reporting")]))

    def test_visibility_and_extra_rulesets_are_left_to_a_person(self):
        server = FakeGitHub()
        server.metadata["visibility"] = "public"
        server.rulesets[1] = dict(copy.deepcopy(QUEUE), name="team rule")
        code, out, _ = self.run_tool(server, apply=True)
        self.assertEqual((code, server.writes), (1, []))
        self.assertIn("사람이 할 일: repository.visibility", out)
        self.assertIn("사람이 할 일: rulesets.team rule은 기준에 없다", out)

    def test_missing_ruleset_is_created_and_a_changed_one_replaced(self):
        profile = copy.deepcopy(BASELINE)
        profile["expected"]["rulesets"] = [QUEUE]
        server = FakeGitHub()
        code, out, _ = self.run_tool(server, profile, apply=True)
        self.assertEqual((code, server.writes), (0, [("POST", "rulesets")]))
        self.assertIn("통과", out)
        server.rulesets[1]["rules"][0]["parameters"]["new_github_field"] = 3
        server.writes.clear()
        self.assertEqual(self.run_tool(server, profile, apply=True)[0], 0)
        self.assertEqual(server.writes, [])
        server.rulesets[1]["rules"][0]["parameters"]["merge_method"] = "MERGE"
        code, out, _ = self.run_tool(server, profile, apply=True)
        self.assertEqual((code, server.writes), (0, [("PUT", "rulesets/1")]))

    def test_rulesets_sharing_a_name_are_left_to_a_person(self):
        profile = copy.deepcopy(BASELINE)
        profile["expected"]["rulesets"] = [QUEUE]
        server = FakeGitHub(profile)
        server.rulesets[2] = copy.deepcopy(QUEUE)
        server.rulesets[2]["enforcement"] = "disabled"
        code, out, _ = self.run_tool(server, profile, apply=True)
        self.assertEqual((code, server.writes), (1, []))
        self.assertIn("이 이름의 ruleset이 여럿이다", out)

    def test_protection_with_unmanaged_settings_is_left_to_a_person(self):
        server = FakeGitHub()
        server.state[PROTECTION]["required_signatures"] = {"enabled": True}
        server.state[PROTECTION]["required_status_checks"]["checks"] = [{"context": "old", "app_id": 15368}]
        code, out, _ = self.run_tool(server, apply=True)
        self.assertEqual(code, 1)
        self.assertNotIn(("PUT", PROTECTION), server.writes)
        self.assertIn("사람이 할 일: protection.required_signatures가 켜져 있다", out)

    def test_review_bypass_and_dismissal_lists_are_left_to_a_person(self):
        for key, value in (("bypass_pull_request_allowances", {"users": [{"login": "bot"}], "teams": [], "apps": []}),
                           ("dismissal_restrictions", {"users": [{"login": "lead"}], "teams": []})):
            with self.subTest(key):
                server = FakeGitHub()
                server.state[PROTECTION]["required_pull_request_reviews"][key] = value
                server.state[PROTECTION]["required_linear_history"] = {"enabled": False}
                code, out, _ = self.run_tool(server, apply=True)
                self.assertNotIn(("PUT", PROTECTION), server.writes)
                self.assertIn(f"사람이 할 일: protection.required_pull_request_reviews.{key}가 켜져 있다", out)

    def test_unaudited_fields_are_reported_when_the_control_is_not_set_yet(self):
        profile = copy.deepcopy(BASELINE)
        profile["expected"]["protection"]["required_pull_request_reviews"]["dismissal_restrictions"] = {"users": []}
        server = FakeGitHub(fresh=True)
        code, out, _ = self.run_tool(server, profile)
        self.assertIn("사람이 할 일: protection.required_pull_request_reviews.dismissal_restrictions", out)
        self.assertIn('차이: protection.required_linear_history.enabled: "<not set>" -> true', out)
        self.assertIn("계획: PUT repos/owner/repo/branches/main/protection", out)

    def test_advanced_codeql_keeps_default_setup_until_the_workflow_is_active(self):
        profile = advanced(BASELINE)
        server = FakeGitHub()
        server.state["code-scanning/default-setup"] = {"state": "configured"}
        code, out, _ = self.run_tool(server, profile, apply=True)
        self.assertNotEqual(code, 0)
        self.assertNotIn(("PATCH", "code-scanning/default-setup"), server.writes)
        self.assertIn("사람이 할 일: codeql.state: 고급 설정 workflow가 돌 때까지", out)
        server.state["actions/workflows/codeql.yml"] = {"path": ".github/workflows/codeql.yml", "state": "active"}
        disabled = copy.deepcopy(profile)
        disabled["expected"]["codeql_workflow"]["state"] = "disabled_manually"
        server.state["actions/workflows/codeql.yml"]["state"] = "disabled_manually"
        self.run_tool(server, disabled, apply=True)
        self.assertNotIn(("PATCH", "code-scanning/default-setup"), server.writes)
        server.state["actions/workflows/codeql.yml"]["state"] = "active"
        self.run_tool(server, profile, apply=True)
        self.assertIn(("PATCH", "code-scanning/default-setup"), server.writes)

    def test_retired_workflow_pin_stops_before_any_request(self):
        profile = advanced(BASELINE)
        profile["expected"]["codeql_main_source"] = {"path": ".github/workflows/codeql.yml", "type": "file", "sha": "0" * 40}
        server = FakeGitHub()
        reads = []
        server_read = server.read
        server.read = lambda path: reads.append(path) or server_read(path)
        code, _, err = self.run_tool(server, profile, apply=True)
        self.assertEqual((code, reads, server.writes), (2, [], []))
        self.assertIn("codeql_main_source", err)

    def test_fields_the_auditor_does_not_require_are_not_written(self):
        profile = copy.deepcopy(BASELINE)
        profile["expected"]["repository"]["has_wiki"] = False
        profile["expected"]["workflow_token"]["extra"] = True
        server = FakeGitHub()
        server.metadata["has_wiki"] = True
        server.state["actions/permissions/workflow"]["default_workflow_permissions"] = "write"
        code, out, _ = self.run_tool(server, profile, apply=True)
        self.assertIn("사람이 할 일: repository.has_wiki가 다르다", out)
        self.assertNotIn(("PATCH", ""), server.writes)
        self.assertEqual(server.state["actions/permissions/workflow"],
                         {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False})

    def test_a_write_with_unknown_outcome_is_reported(self):
        server = FakeGitHub(fresh=True)
        def timeout(method, path, body):
            raise subprocess.TimeoutExpired(["gh"], 60, stderr=b"timed out")
        server.write = timeout
        code, _, err = self.run_tool(server, apply=True)
        self.assertEqual(code, 2)
        self.assertIn("실패: timed out", err)
        self.assertIn("결과를 모른다: PUT repos/owner/repo/vulnerability-alerts", err)

    def test_unavailable_vulnerability_reporting_stops_before_any_write(self):
        server = FakeGitHub(fresh=True)
        server.state["private-vulnerability-reporting"] = None
        code, _, err = self.run_tool(server, apply=True)
        self.assertEqual((code, server.writes), (2, []), err)
        self.assertIn("private-vulnerability-reporting가 404다", err)

    def test_bad_profiles_and_read_errors_write_nothing(self):
        cases = {
            "identity": lambda p: p.update(repository_id=99),
            "schema": lambda p: p.update(schema_version=99),
            "branch path": lambda p: p.update(default_branch="x/../../other/repo/branches/main"),
            "branch pair": lambda p: p.update(default_branch="dev"),
            "placeholder": lambda p: p["expected"]["protection"]["required_status_checks"]["checks"][0].update(
                context="REPLACE: a required CI job name"),
        }
        for name, change in cases.items():
            with self.subTest(name):
                profile = copy.deepcopy(BASELINE)
                change(profile)
                server = FakeGitHub(fresh=True)
                code, _, err = self.run_tool(server, profile, apply=True)
                self.assertEqual((code, server.writes), (2, []), err)
        server = FakeGitHub(fresh=True)
        server.metadata["default_branch"] = "trunk"
        self.assertEqual(self.run_tool(server, apply=True)[0], 2)
        server = FakeGitHub(fresh=True)
        allowed = server.read
        def forbidden(path):
            if path.endswith("actions/permissions"):
                raise http_error(path, 403)
            return allowed(path)
        server.read = forbidden
        self.assertEqual(self.run_tool(server, apply=True)[0], 2)
        self.assertEqual(server.writes, [])

    def test_failed_write_stops_and_lists_what_was_written(self):
        server = FakeGitHub(fresh=True)
        server.fail_on = PROTECTION
        code, _, err = self.run_tool(server, apply=True)
        self.assertEqual(code, 2)
        self.assertIn("이미 썼다: PUT repos/owner/repo/vulnerability-alerts", err)
        self.assertNotIn("actions/permissions", [rel for _, rel in server.writes])

    def test_declared_exceptions_are_never_written(self):
        profile = copy.deepcopy(BASELINE)
        del profile["expected"]["immutable_releases"]
        del profile["expected"]["repository"]["security_and_analysis"]["secret_scanning"]["status"]
        del profile["expected"]["repository"]["security_and_analysis"]["dependabot_security_updates"]["status"]
        evidence = {"status": "unsupported", "reason": "test", "evidence": "test"}
        profile["exceptions"] = {path: evidence for path in (
            "immutable_releases", "repository.security_and_analysis.secret_scanning.status",
            "repository.security_and_analysis.dependabot_security_updates.status")}
        server = FakeGitHub(fresh=True)
        code, out, err = self.run_tool(server, profile, apply=True)
        self.assertEqual(code, 0, out + err)
        self.assertIn("선언한 예외는 확인하지 않았다", out)
        self.assertIn("예외(unsupported): immutable_releases", out)
        written = [rel for _, rel in server.writes]
        self.assertNotIn("immutable-releases", written)
        self.assertNotIn("automated-security-fixes", written)
        self.assertEqual(server.metadata["security_and_analysis"]["secret_scanning"], {"status": "disabled"})

    def test_reads_the_same_paths_as_the_checker(self):
        server, paths = FakeGitHub(), {"audit": set(), "plan": set()}
        def recorder(key):
            def read(path):
                paths[key].add(path)
                return server.read(path)
            return read
        b.audit(BASELINE, recorder("audit"))
        b.settings_plan(BASELINE, recorder("plan"))
        self.assertEqual(paths["plan"], paths["audit"])

    def test_profile_must_be_a_regular_file_in_the_project(self):
        root = project(self, BASELINE)
        outside = root.parent / f"{root.name}-outside.json"
        outside.write_text(json.dumps(BASELINE))
        self.addCleanup(outside.unlink)
        (root / b.GITHUB_PROFILE).unlink()
        (root / b.GITHUB_PROFILE).symlink_to(outside)
        with self.assertRaises(OSError):
            b.github_load(root)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(b.github(root, True, read=lambda _: self.fail("read"), write=None), 2)

    def test_common_values_alone_still_have_placeholders(self):
        template = copy.deepcopy(b.GITHUB_SETTINGS)
        with self.assertRaisesRegex(ValueError, "빈칸"):
            b.github_load(project(self, template))
        placeholder = copy.deepcopy(BASELINE)
        placeholder["expected"]["protection"]["required_status_checks"]["checks"].append(
            {"context": "ci", "app_id": "REPLACE:<APP_ID>"})
        with self.assertRaisesRegex(ValueError, "빈칸"):
            b.github_load(project(self, placeholder))
        own = json.loads((ROOT / b.GITHUB_PROFILE).read_text(encoding="utf-8"))
        self.assertEqual(sorted(own), ["expected", "repository", "repository_id"])
        self.assertEqual(own["expected"]["protection"],
                         {"required_status_checks": {"checks": [{"context": "ci", "app_id": 15368}]}})
        self.assertEqual(sorted(own["expected"]), ["allowed_actions", "protection"])
        self.assertEqual(sorted(own["expected"]["allowed_actions"]), ["patterns_allowed"])
        profile = b.github_load(ROOT)
        self.assertIs(profile["expected"]["protection"]["required_status_checks"]["strict"], False)
        for merged in (profile, template):
            del merged["expected"]["protection"]["required_status_checks"]["checks"]
            del merged["expected"]["allowed_actions"]["patterns_allowed"]
        self.assertEqual(profile["expected"], template["expected"])

    def test_project_file_with_own_values_only_is_planned_against_the_template(self):
        values = {"repository": BASELINE["repository"], "repository_id": BASELINE["repository_id"],
                  "expected": {"protection": {"required_status_checks": {"checks": [{"context": "ci", "app_id": 15368}]}},
                               "allowed_actions": {"patterns_allowed": []}}}
        profile = b.github_load(project(self, values))
        self.assertIs(profile["expected"]["protection"]["required_status_checks"]["strict"], False)
        server = FakeGitHub(profile)
        server.state[PROTECTION]["required_status_checks"]["strict"] = True
        code, out, _ = self.run_tool(server, values)
        self.assertEqual(code, 1)
        self.assertIn("차이: protection.required_status_checks.strict: true -> false", out)
        self.assertEqual(server.writes, [])
        code, out, _ = self.run_tool(server, values, apply=True)
        self.assertEqual(code, 0, out)
        self.assertIn("통과", out)
        self.assertEqual(server.writes, [("PUT", PROTECTION)])

    def test_server_ruleset_ids_and_text_cannot_steer_paths_or_the_terminal(self):
        server = FakeGitHub()
        server.rulesets["1/../../collaborators"] = dict(copy.deepcopy(QUEUE), name="x")
        code, _, err = self.run_tool(server, apply=True)
        self.assertEqual((code, server.writes), (2, []))
        self.assertIn("id가 정수인 목록이 아니다", err)
        server = FakeGitHub()
        server.rulesets[1] = dict(copy.deepcopy(QUEUE), name="team\x1b]0;x\x07")
        code, out, _ = self.run_tool(server)
        self.assertEqual(code, 1)
        self.assertNotIn("\x1b", out)
        self.assertIn("rulesets.team?]0;x?은 기준에 없다", out)

    def test_codeql_workflow_is_read_at_the_path_the_profile_names(self):
        profile = advanced(BASELINE)
        profile["expected"]["codeql_workflow"]["path"] = ".github/workflows/codeql-analysis.yml"
        server = FakeGitHub()
        server.state["code-scanning/default-setup"] = {"state": "configured"}
        server.state["actions/workflows/codeql-analysis.yml"] = {"path": ".github/workflows/codeql-analysis.yml",
                                                                "state": "active"}
        reads = []
        server_read = server.read
        server.read = lambda path: reads.append(path) or server_read(path)
        code, out, err = self.run_tool(server, profile, apply=True)
        self.assertEqual(code, 0, out + err)
        self.assertIn(("PATCH", "code-scanning/default-setup"), server.writes)
        self.assertIn(f"{PREFIX}/actions/workflows/codeql-analysis.yml", reads)
        self.assertNotIn(f"{PREFIX}/actions/workflows/codeql.yml", reads)
        for path in ("../codeql.yml", ".github/workflows/x/../../y.yml", ".github/workflows/codeql.yml?ref=x"):
            profile["expected"]["codeql_workflow"]["path"] = path
            with self.subTest(path), self.assertRaisesRegex(ValueError, "codeql_workflow.path"):
                b.validate_profile(profile)

    def test_allowed_actions_list_is_ignored_under_another_policy(self):
        profile = copy.deepcopy(BASELINE)
        profile["expected"]["actions"]["allowed_actions"] = "all"
        server = FakeGitHub(profile)
        server.state["actions/permissions"]["allowed_actions"] = "selected"
        reads = []
        server_read = server.read
        server.read = lambda path: reads.append(path) or server_read(path)
        code, out, err = self.run_tool(server, profile, apply=True)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(server.writes, [("PUT", "actions/permissions")])
        self.assertNotIn(f"{PREFIX}/actions/permissions/selected-actions", reads)
        self.assertIn("건너뜀: actions.allowed_actions가 selected가 아니라", out)
        self.assertNotIn("건너뜀", self.run_tool(FakeGitHub())[1])

    def test_apply_deny_matches_spacing_and_quoting(self):
        import fnmatch
        rule = "*baseline.py*github*ap" + "ply*"
        for command in ("python3 -I .baseline/baseline.py github ap" + "ply",
                        "python3 -I .baseline/baseline.py  github   ap" + "ply",
                        "python3 -I .baseline/baseline.py 'github' \"ap" + "ply\"",
                        "cd x && python3 baseline.py github ap" + "ply"):
            self.assertTrue(fnmatch.fnmatchcase(command, rule), command)
        self.assertFalse(fnmatch.fnmatchcase("python3 -I .baseline/baseline.py github plan", rule))

    def test_agents_cannot_run_apply(self):
        for rel in ("core/.claude/settings.json", ".claude/settings.json"):
            deny = json.loads((ROOT / rel).read_text(encoding="utf-8"))["permissions"]["deny"]
            self.assertIn("Bash(*baseline.py*github*apply*)", deny, rel)

    def test_cli_runs_plan_from_the_repo_root(self):
        server = FakeGitHub()
        root = project(self, BASELINE)
        with patch.object(b, "repo_root", lambda: root), patch.object(b, "github_read", server.read), \
                patch.object(b, "github_write", server.write), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(b.main(["github", "plan"]), 0)
        self.assertIn("차이 없음", out.getvalue())


ENV = "SENTRY_DSN=\nSENTRY_AUTH_TOKEN=\nPOSTHOG_KEY=\nPOSTHOG_HOST=\n"


class OpsTests(unittest.TestCase):
    """v1 tools/test_check_ops.py: docs/agents/ops.md when baseline.json lists ops."""

    def repo(self, ops=b.OPS_MD, env=None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        if ops is not None:
            (root / "docs/agents").mkdir(parents=True)
            (root / b.OPS_PATH).write_text(ops, encoding="utf-8")
        if env is not None:
            (root / ".env.example").write_text(env, encoding="utf-8")
        return root

    def problems(self, **kwargs):
        return b.ops_problems(self.repo(**kwargs))

    def test_an_older_copy_can_read_the_ops_constants_of_this_baseline_py(self):
        """upgrade reads the tag's OPS_MD, OPS_TOOLS and OPS_NAMES with ast: they must stay literals."""
        self.assertEqual(b.tag_ops((ROOT / "baseline.py").read_bytes()), (b.OPS_MD, b.OPS_TOOLS, b.OPS_NAMES))
        self.assertIsNone(b.tag_ops((ROOT / "baseline.py").read_bytes().replace(b'OPS_MD = """', b'OPS_MD = "" + """')))

    def test_source_file_and_readme_table_match_baseline_py(self):
        self.assertEqual((ROOT / "ops/ops.md").read_text(encoding="utf-8"), b.OPS_MD)
        readme = (ROOT / "ops/README.md").read_text(encoding="utf-8")
        rows = [line for line in readme.split("## 도구", 1)[1].split("\n## ", 1)[0].splitlines() if line.startswith("|")]
        self.assertEqual(tuple(row.split("|")[2].strip() for row in rows[2:]), b.OPS_TOOLS)

    def test_every_rule_line_names_at_most_one_tool(self):
        for line in b.OPS_MD.splitlines():
            self.assertLessEqual(len([tool for tool in b.OPS_TOOLS if b.ops_mentions(tool, line)]), 1, line)

    def test_block_as_copied_passes(self):
        self.assertEqual(self.problems(), [])

    def test_missing_file_fails(self):
        self.assertEqual(len(self.problems(ops=None)), 1)

    def test_any_edit_inside_the_block_fails(self):
        dropped = b.OPS_MD.replace("- 배포한 URL은 UptimeRobot에 소유자가 등록한다.\n", "")
        self.assertNotEqual(dropped, b.OPS_MD)
        self.assertEqual(self.problems(ops=dropped), [f"{b.OPS_PATH}에 없다: - 배포한 URL은 UptimeRobot에 소유자가 등록한다."])
        body = b.OPS_MD.splitlines()[2:]
        self.assertTrue(self.problems(ops="\n".join(b.OPS_MD.splitlines()[:2] + body[::-1]) + "\n"))

    def test_exclusion_drops_that_tools_lines_only(self):
        text = b.ops_text({"Cloudflare": "웹 도메인이 없는 데스크톱 게임"})
        self.assertNotIn("Cloudflare에", text)
        self.assertIn("UptimeRobot", text)
        self.assertTrue(text.endswith("- 뺀 도구: Cloudflare — 웹 도메인이 없는 데스크톱 게임\n"))
        self.assertEqual(self.problems(ops=text), [])
        kept = b.OPS_MD + "- 뺀 도구: Cloudflare — 이유\n"
        self.assertTrue(any("있으면 안 된다" in p for p in self.problems(ops=kept)))

    def test_secret_names_go_with_their_tool(self):
        text = b.ops_text({"Sentry": "서버가 없는 정적 페이지"})
        self.assertNotIn("SENTRY_", text)
        self.assertIn("POSTHOG_KEY", text)

    def test_exclusion_line_format_and_name(self):
        self.assertIn("표에 없는 도구", self.problems(ops=b.OPS_MD + "- 뺀 도구: Datadog — 비싸다\n")[0])
        self.assertIn("형식", self.problems(ops=b.OPS_MD + "- 뺀 도구: Cloudflare\n")[0])

    def test_sdk_stage_checks_env_example(self):
        self.assertEqual(self.problems(env="DATABASE_URL=\n"), [])
        self.assertEqual(self.problems(env="SENTRY_AUTH_TOKEN=\n")[0], ".env.example에 SENTRY_DSN 칸이 없다")
        self.assertEqual(self.problems(env=ENV), [])
        self.assertEqual(self.problems(env=ENV.replace("POSTHOG_KEY=", "NEXT_PUBLIC_POSTHOG_KEY=")), [])
        self.assertEqual(self.problems(env=ENV.replace("SENTRY_AUTH_TOKEN=", "SENTRY_AUTH_TOKEN=abc")),
                         [".env.example의 SENTRY_AUTH_TOKEN에 값이 있다. 빈 칸으로 둔다"])
        text = b.ops_text({"Sentry": "정적 페이지"})
        self.assertEqual(self.problems(ops=text, env="POSTHOG_KEY=\nPOSTHOG_HOST=\n"), [])

    def test_an_env_example_that_cannot_be_stat_is_reported_not_skipped(self):
        # A sandbox that denies .env.* makes Path.exists() False on Python 3.15; check must not pass silently.
        def deny(real):
            def denied(path, *args, **kwargs):
                if str(path).endswith(".env.example"):
                    raise PermissionError(1, "Operation not permitted", str(path))
                return real(path, *args, **kwargs)
            return denied

        root = self.repo(env=ENV)
        # Python 3.9 pathlib keeps its own references to os.stat/os.lstat, so deny the Path methods as well.
        with patch("os.lstat", deny(os.lstat)), patch("os.stat", deny(os.stat)), \
                patch.object(Path, "lstat", deny(Path.lstat)), patch.object(Path, "stat", deny(Path.stat)):
            problems = b.ops_problems(root)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith(".env.example: "), problems)

    def test_check_runs_ops_only_when_profiles_is_a_list_naming_it(self):
        root = self.repo(ops=None)
        (root / ".baseline").mkdir()
        recorded = {"version": b.VERSION, "profiles": [], "managed": b.MANAGED}
        def problems():
            (root / ".baseline/baseline.json").write_bytes(b.dump_json(recorded))
            with patch.object(b, "repo_root", lambda: root), redirect_stderr(io.StringIO()) as err:
                b.cmd_check(None)
            return err.getvalue()
        self.assertNotIn(b.OPS_PATH, problems())
        recorded["profiles"] = ["ops"]
        self.assertIn(b.OPS_PATH, problems())
        recorded["profiles"] = "ops"
        self.assertNotIn(b.OPS_PATH, problems())


def workflow_step(text, name):
    """The top-level keys of the step called `name`: single-line values as written, `run: |` as its script."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- name: {name}")
    key_indent = len(lines[start]) - len(lines[start].lstrip()) + 2
    fields, i = {}, start + 1
    while i < len(lines):
        line = lines[i]
        indent = len(line) - len(line.lstrip())
        if line.strip() and indent < key_indent:
            break
        if indent == key_indent and not line.strip().startswith("#"):
            key, _, value = line.strip().partition(":")
            value = value.strip()
            if value == "|":
                body = []
                while i + 1 < len(lines) and (not lines[i + 1].strip()
                                              or len(lines[i + 1]) - len(lines[i + 1].lstrip()) > key_indent):
                    i += 1
                    body.append(lines[i][key_indent + 2:])
                value = "\n".join(body) + "\n"
            fields[key] = value
        i += 1
    return fields


class WorkflowPermissionAndGateTests(unittest.TestCase):
    def test_enqueue_token_writes_only_the_answer_comment(self):
        for rel in ("github/enqueue.yml", ".github/workflows/enqueue.yml"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            block = text.split("\n    permissions:", 1)[1].split("\n    steps:", 1)[0]
            self.assertNotIn("write-all", block, rel)
            grants = [line.partition("#")[0].strip() for line in block.splitlines()]
            self.assertEqual([line for line in grants if line.endswith(": write")], ["pull-requests: write"], rel)

    def test_ci_gates_fail_closed(self):
        cases = (("github/ci.yml", "require every OS to pass", ("RESULT",)),
                 (".github/workflows/check.yml", "require test-core and self to pass", ("CORE", "SELF")))
        for rel, step, results in cases:
            gate = (ROOT / rel).read_text(encoding="utf-8").split("\n  ci:\n", 1)[1]
            self.assertIn("    if: always()\n", gate.split("\n    steps:", 1)[0], rel)
            command = workflow_step(gate, step)["run"]
            success = dict.fromkeys(results, "success")
            run = subprocess.run(["bash", "-e", "-c", command], env=success)
            self.assertEqual(run.returncode, 0, rel)
            for result in results:
                for status in ("failure", "cancelled", "skipped", ""):
                    with self.subTest(workflow=rel, result=result, status=status):
                        run = subprocess.run(["bash", "-e", "-c", command], env={**success, result: status})
                        self.assertEqual(run.returncode, 1)


class GithubReadTests(unittest.TestCase):
    def test_an_oversized_response_stops_the_run(self):
        huge = subprocess.CompletedProcess([], 0, stdout="[" + " " * (b.MAX_READ * 32) + "]", stderr="")
        with patch.object(b.subprocess, "run", return_value=huge):
            with self.assertRaisesRegex(OSError, "너무 크다"):
                b.github_read("repos/owner/repo/labels")

    def test_a_normal_response_is_parsed(self):
        small = subprocess.CompletedProcess([], 0, stdout='[{"name": "bug"}]', stderr="")
        with patch.object(b.subprocess, "run", return_value=small):
            self.assertEqual(b.github_read("repos/owner/repo/labels"), [{"name": "bug"}])


class MergeQueueDequeuedWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "github/merge-queue-dequeued.yml").read_text(encoding="utf-8")
        self.code = "\n".join(line for line in self.text.splitlines() if not line.strip().startswith("#"))
        self.step = workflow_step(self.text, "Comment why the PR left the queue")

    def test_triggers_only_on_dequeued_and_skips_merged(self):
        on_block = self.code.split("\non:\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual(on_block, "  pull_request:\n    types: [dequeued]")
        self.assertNotIn("pull_request_target", self.code)
        self.assertIn("\n  explain:\n    if: ${{ github.event.pull_request.merged != true }}\n", self.code)

    def test_permissions_are_minimal_and_nothing_is_checked_out(self):
        self.assertIn("\npermissions: {}\n", self.code)
        self.assertIn("    permissions:\n      actions: read\n", self.code)
        self.assertIn("\n      checks: read\n", self.code)
        self.assertIn("\n      pull-requests: write ", self.code)
        for word in ("contents:", "issues:", "id-token:", "statuses:", "checks: write"):
            self.assertNotIn(word, self.code)
        self.assertNotIn("uses:", self.code)

    def test_event_values_reach_the_shell_only_through_env(self):
        self.assertNotIn("${{", self.step["run"])
        for name in ("GH_TOKEN", "REPO", "PR", "BASE", "REASON"):
            self.assertIn(f"          {name}: ${{{{", self.code)

    def run_script(self, reason, runs, job_pages, fail_api=False, merged_after=None, annotation_pages=None):
        """Run the step's script against a fake `gh`; the comment body it posted, or None.

        merged_after: the PR reads as merged from that PR read on (GitHub dequeues a PR just before it merges it)."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "runs.json").write_text(json.dumps({"workflow_runs": runs}), encoding="utf-8")
            (tmp / "jobs.json").write_text(json.dumps({"jobs": job_pages[0]}), encoding="utf-8")
            (tmp / "all-jobs.json").write_text("".join(json.dumps({"jobs": page}) for page in job_pages), encoding="utf-8")
            pages = annotation_pages or [[]]
            (tmp / "annotations.json").write_text(json.dumps(pages[0]), encoding="utf-8")
            (tmp / "all-annotations.json").write_text("".join(json.dumps(page) for page in pages), encoding="utf-8")
            list_runs = "exit 1" if fail_api else f'cat "{tmp}/runs.json"'
            read_notes = "exit 1" if annotation_pages is None else (
                f'echo "$2" >> "{tmp}/notes-read"; case " $* " in *" --paginate "*) cat "{tmp}/all-annotations.json" ;;'
                f' *) cat "{tmp}/annotations.json" ;; esac')
            read_pr = "exit 1" if fail_api else (
                f'echo x >> "{tmp}/reads"; [ "$(wc -l < "{tmp}/reads")" -ge {merged_after or 99} ] && echo true || echo false')
            gh = tmp / "gh"
            gh.write_text(
                "#!/bin/sh\n"
                'case "$2" in\n'
                f'  repos/o/r/issues/7/comments) cp "${{4#body=@}}" "{tmp}/posted" ;;\n'
                f'  repos/o/r/actions/runs/*/jobs*) case " $* " in *" --paginate "*) cat "{tmp}/all-jobs.json" ;;'
                f' *) cat "{tmp}/jobs.json" ;; esac ;;\n'
                f"  repos/o/r/actions/runs?*) {list_runs} ;;\n"
                f"  repos/o/r/check-runs/*/annotations*) {read_notes} ;;\n"
                f"  repos/o/r/pulls/7) {read_pr} ;;\n"
                "  *) exit 1 ;;\n"
                "esac\n", encoding="utf-8")
            gh.chmod(0o755)
            (tmp / "sleep").write_text("#!/bin/sh\n", encoding="utf-8")
            (tmp / "sleep").chmod(0o755)
            env = {**os.environ, "PATH": f"{tmp}{os.pathsep}{os.environ['PATH']}", "GH_TOKEN": "t", "REPO": "o/r",
                   "PR": "7", "BASE": "main", "REASON": reason}
            subprocess.run(["bash", "-e", "-o", "pipefail", "-c", self.step["run"]], env=env, cwd=tmp, check=True)
            posted = tmp / "posted"
            self.notes_read = (tmp / "notes-read").read_text(encoding="utf-8") if (tmp / "notes-read").exists() else ""
            return posted.read_text(encoding="utf-8") if posted.exists() else None

    def test_no_comment_when_the_pr_merges_right_after_leaving_the_queue(self):
        runs = [{"id": 1, "head_branch": "gh-readonly-queue/main/pr-7-a", "head_sha": "a",
                 "created_at": "2026-01-01T00:00:00Z", "html_url": "https://github.com/o/r/actions/runs/1"}]
        self.assertIsNone(self.run_script("MERGE", runs, [[]], merged_after=2))

    def test_comment_names_reason_failed_jobs_and_run(self):
        def run(id, pr, sha, day):
            return {"id": id, "head_branch": f"gh-readonly-queue/main/pr-{pr}-{sha}", "head_sha": sha,
                    "created_at": f"2026-01-0{day}T00:00:00Z", "html_url": f"https://github.com/o/r/actions/runs/{id}"}
        runs = [run(1, 7, "a", 1), run(2, 7, "b", 2), run(3, 70, "c", 3)]
        jobs = [{"name": "test", "conclusion": "failure", "html_url": "https://github.com/o/r/actions/runs/2/job/9"},
                {"name": "lint", "conclusion": "success", "html_url": "u"}]
        body = self.run_script("CI_FAILURE", runs, [jobs])
        self.assertTrue(body.startswith("<!-- merge-queue-dequeued:v1 -->\n"))
        self.assertIn("`CI_FAILURE`", body)
        self.assertIn("- [test](https://github.com/o/r/actions/runs/2/job/9): failure", body)
        self.assertNotIn("lint", body)
        self.assertIn("실행: https://github.com/o/r/actions/runs/2\n", body)

    def test_newest_runs_of_the_group_and_failed_jobs_on_later_pages(self):
        runs = [{"id": i, "head_branch": "gh-readonly-queue/main/pr-7-a", "head_sha": "a",
                 "created_at": f"2026-01-01T00:{i:02d}:00Z", "html_url": f"https://github.com/o/r/actions/runs/{i}"}
                for i in range(1, 13)]
        pages = [[{"name": f"ok{i}", "conclusion": "success", "html_url": "u"} for i in range(100)],
                 [{"name": "late", "conclusion": "timed_out", "html_url": "https://github.com/o/r/job/1"}]]
        body = self.run_script("CI_TIMEOUT", runs, pages)
        self.assertIn("실행: https://github.com/o/r/actions/runs/12\n", body)
        self.assertIn("- [late](https://github.com/o/r/job/1): timed_out", body)
        self.assertEqual(body.count("- [late]"), 10)

    def test_long_job_names_are_cut_to_100_characters(self):
        runs = [{"id": 1, "head_branch": "gh-readonly-queue/main/pr-7-a", "head_sha": "a",
                 "created_at": "2026-01-01T00:00:00Z", "html_url": "https://github.com/o/r/actions/runs/1"}]
        jobs = [{"name": "a" * 100, "conclusion": "failure", "html_url": "u1"},
                {"name": "[b]" + "b" * 200, "conclusion": "failure", "html_url": "u2"},
                {"name": "검" * 150, "conclusion": "failure", "html_url": "u3"}]
        body = self.run_script("CI_FAILURE", runs, [jobs])
        self.assertIn(f"- [{'a' * 100}](u1): failure", body)
        self.assertIn(f"- [{'b' * 100}…](u2): failure", body)
        self.assertNotIn("b" * 101, body)
        self.assertIn(f"- [{'검' * 100}…](u3): failure", body)

    def test_failed_jobs_show_their_first_error_lines_neutralized(self):
        runs = [{"id": 1, "head_branch": "gh-readonly-queue/main/pr-7-a", "head_sha": "a",
                 "created_at": "2026-01-01T00:00:00Z", "html_url": "https://github.com/o/r/actions/runs/1"}]
        jobs = [{"name": "policy", "conclusion": "failure", "html_url": "u1",
                 "check_run_url": "https://api.github.com/repos/o/r/check-runs/41"},
                {"name": "odd", "conclusion": "failure", "html_url": "u2", "check_run_url": "https://x/check-runs/4;id"},
                {"name": "lint", "conclusion": "success", "html_url": "u3",
                 "check_run_url": "https://api.github.com/repos/o/r/check-runs/43"}]
        def note(message, level="failure"):
            return {"annotation_level": level, "message": message}
        annotations = [note("Process completed with exit code 1."), note("a warning", "warning"),
                       note("PR #7 본문 Review 칸에 「리뷰한 head:」 SHA가 없습니다."),
                       note("hi @owner `x` <img src=y>\n\tline2  "), note("   "), note("c" * 250), note("fourth")]
        body = self.run_script("CI_FAILURE", runs, [jobs], annotation_pages=[annotations])
        self.assertEqual(self.notes_read, "repos/o/r/check-runs/41/annotations?per_page=100\n")
        self.assertIn("- [policy](u1): failure\n"
                      "  - `PR #7 본문 Review 칸에 「리뷰한 head:」 SHA가 없습니다.`\n"
                      "  - `hi @owner x <img src=y> line2`\n"
                      f"  - `{'c' * 200}…`\n"
                      "- [odd](u2): failure\n", body)
        for word in ("Process completed", "a warning", "fourth", "lint"):
            self.assertNotIn(word, body)

    def test_failure_annotations_after_the_first_page_still_count_and_the_limit_is_per_job(self):
        runs = [{"id": 1, "head_branch": "gh-readonly-queue/main/pr-7-a", "head_sha": "a",
                 "created_at": "2026-01-01T00:00:00Z", "html_url": "https://github.com/o/r/actions/runs/1"}]
        jobs = [{"name": "policy", "conclusion": "failure", "html_url": "u1", "check_run_url": "https://x/check-runs/5"}]
        def note(message, level="failure"):
            return {"annotation_level": level, "message": message}
        page1 = [note(f"w{i}", "warning") for i in range(100)]
        page2 = [note("f1"), note("f2")]
        page3 = [note("f3"), note("f4")]
        body = self.run_script("CI_FAILURE", runs, [jobs], annotation_pages=[page1, page2, page3])
        self.assertIn("- [policy](u1): failure\n  - `f1`\n  - `f2`\n  - `f3`\n", body)
        self.assertNotIn("f4", body)

    def test_many_long_failure_annotations_still_give_three_lines(self):
        # More than a pipe buffer (64 KiB) of lines: a reader that stops early would SIGPIPE jq and, under pipefail, drop all.
        runs = [{"id": 1, "head_branch": "gh-readonly-queue/main/pr-7-a", "head_sha": "a",
                 "created_at": "2026-01-01T00:00:00Z", "html_url": "https://github.com/o/r/actions/runs/1"}]
        jobs = [{"name": "policy", "conclusion": "failure", "html_url": "u1", "check_run_url": "https://x/check-runs/5"}]
        page = [{"annotation_level": "failure", "message": f"{i:03d}" + "x" * 190} for i in range(100)]
        body = self.run_script("CI_FAILURE", runs, [jobs], annotation_pages=[page] * 5)
        self.assertIn("  - `000", body)
        self.assertIn("  - `002", body)
        self.assertNotIn("  - `003", body)

    def test_annotation_error_still_lists_the_job(self):
        runs = [{"id": 1, "head_branch": "gh-readonly-queue/main/pr-7-a", "head_sha": "a",
                 "created_at": "2026-01-01T00:00:00Z", "html_url": "https://github.com/o/r/actions/runs/1"}]
        jobs = [{"name": "test", "conclusion": "failure", "html_url": "u1", "check_run_url": "https://x/check-runs/5"}]
        body = self.run_script("CI_FAILURE", runs, [jobs])
        self.assertIn("실패한 job:\n- [test](u1): failure\n\n", body)

    def test_api_error_still_posts_the_sanitized_reason(self):
        body = self.run_script("MANUAL`$(id)\n<b>", [], [[]], fail_api=True)
        self.assertIn("`MANUALid", body)
        self.assertIn("머지 큐에서 빠졌다", body)
        self.assertNotIn("실패한 job", body)
        self.assertNotIn("<b>", body)


class MainCiAlertWorkflowTests(unittest.TestCase):
    """The step's script against a fake gh that keeps Issues and pages lists the way gh does."""
    LOST = "The job was not acquired by Runner of type hosted even after multiple attempts"
    TITLE = "기본 브랜치의 CI가 통과하지 못했다: ci"
    GH = r'''
import json, sys
from pathlib import Path
tmp = Path(__file__).resolve().parent
args, method, fields, jq, rest = sys.argv[2:], None, [], None, []
assert sys.argv[1] == "api", sys.argv
while args:
    arg = args.pop(0)
    if arg == "--method":
        method = args.pop(0)
    elif arg == "-f":
        fields.append(tuple(args.pop(0).split("=", 1)))
    elif arg == "--jq":
        jq = args.pop(0)
    elif arg not in ("--paginate", "--silent"):
        rest.append(arg)
(path,), fields = rest, dict(fields)
assert method, "a call with fields and no --method is a POST"
state = json.loads((tmp / "state.json").read_text(encoding="utf-8"))
slept = len((tmp / "sleeps").read_text(encoding="utf-8").splitlines()) if (tmp / "sleeps").exists() else 0
if slept >= 2:
    state.update(state["later"])  # what changed during the wait
if path in state["broken"]:
    sys.exit("gh: Server Error (HTTP 502)")
prefix = "repos/o/r/"
assert path.startswith(prefix), path
path = path[len(prefix):]
if method != "GET":
    with open(tmp / "writes", "a", encoding="utf-8") as log:
        log.write(json.dumps([method, path, fields]) + "\n")
    if (method, path) == ("POST", "issues"):
        assert jq == ".number"
        print(9)
    sys.exit(0)
if path == "commits/main":
    assert jq == ".sha"
    print(state["head"])
elif path == "issues":
    assert fields["state"] == "open" and fields["creator"] == "github-actions[bot]", fields
    for page in state["issues"]:
        print(json.dumps(page))
elif path == "actions/runs/5/attempts/%d/jobs" % state["attempt"]:
    for page in state["jobs"]:
        print(json.dumps({"total_count": 0, "jobs": page}))
elif path.startswith("check-runs/"):
    print(json.dumps([{"message": m} for m in state["annotations"].get(path.split("/")[1], [])]))
elif path == "actions/workflows/rerun-unacquired.yml" and state["rerun"]:
    assert jq == ".state"
    print(state["rerun"])
elif path == "actions/runs/5":
    assert jq == ".run_attempt"
    print(state["run_attempt"])
elif path == "commits/%s/pulls" % state["sha"]:
    assert "User" in jq
    print(state["author"])
else:
    sys.exit("gh: Not Found (HTTP 404)")
'''

    def setUp(self):
        self.text = (ROOT / "github/main-ci-alert.yml").read_text(encoding="utf-8")
        self.code = "\n".join(line for line in self.text.splitlines() if not line.strip().startswith("#"))
        self.script = workflow_step(self.text, "Open, update or close the Issue")["run"]

    @staticmethod
    def job(id, name, conclusion="success", ran=True):
        return {"name": name, "conclusion": conclusion, "steps": [{"name": "Set up job"}] if ran else [],
                "runner_name": "GitHub Actions 1" if ran else "", "check_run_url": f"https://x/check-runs/{id}"}

    def run_step(self, conclusion="failure", attempt=1, jobs=None, returncode=0, **changes):
        sha = "a" * 40
        jobs = jobs or [self.job(1, "test (linux)"), self.job(2, "test (mac)", "failure"), self.job(3, "ci", "failure")]
        state = {"sha": sha, "head": sha, "attempt": attempt, "issues": [[]], "jobs": [jobs], "annotations": {"2": [self.LOST]},
                 "rerun": "active", "run_attempt": attempt, "author": "me", "broken": [], "later": {}, **changes}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "state.json").write_text(json.dumps(state), encoding="utf-8")
            (tmp / "fake.py").write_text(self.GH, encoding="utf-8")
            (tmp / "gh").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I -S "{tmp}/fake.py" "$@"\n', encoding="utf-8")
            (tmp / "gh").chmod(0o755)
            (tmp / "sleep").write_text(f'#!/bin/sh\necho "$1" >> "{tmp}/sleeps"\n', encoding="utf-8")
            (tmp / "sleep").chmod(0o755)
            (tmp / "step.sh").write_text(self.script, encoding="utf-8")
            result = subprocess.run(
                ["bash", "-e", str(tmp / "step.sh")], cwd=tmp, capture_output=True, text=True, encoding="utf-8",
                env={**os.environ, "PATH": f"{tmp}{os.pathsep}{os.environ['PATH']}", "GITHUB_STEP_SUMMARY": str(tmp / "summary"),
                     "WAIT_TRIES": "4", "WAIT_SECONDS": "30",
                     "GH_TOKEN": "t", "REPO": "o/r", "DEFAULT_BRANCH": "main", "WORKFLOW": "ci", "RUN_ID": "5", "RUN_URL": "RUN",
                     "ATTEMPT": str(attempt), "HEAD_SHA": sha, "CONCLUSION": conclusion, "ALERT_ATTEMPT": "3",
                     "AGGREGATE_JOBS": '["ci"]'})
            writes = tmp / "writes"
            self.assertEqual(result.returncode, returncode, result.stdout + result.stderr)
            self.sleeps = (tmp / "sleeps").read_text(encoding="utf-8").split() if (tmp / "sleeps").exists() else []
            return [json.loads(line) for line in writes.read_text(encoding="utf-8").splitlines()] if writes.exists() else []

    def open_issues(self):
        return [[{"number": 1, "title": self.TITLE, "pull_request": {}}, {"number": 2, "title": self.TITLE + "2"}],
                [{"number": 7, "title": self.TITLE}]]

    def lost_jobs(self):
        return [self.job(1, "test (linux)"), self.job(2, "test (mac)", "cancelled", ran=False), self.job(3, "ci", "failure")]

    def test_failure_opens_one_issue_and_assigns_the_author(self):
        (create, assign) = self.run_step()
        self.assertEqual(create[:2], ["POST", "issues"])
        self.assertEqual(create[2]["title"], self.TITLE)
        self.assertIn("- `test (mac)`: failure\n", create[2]["body"])
        self.assertNotIn("test (linux)", create[2]["body"])
        self.assertNotIn("`ci`:", create[2]["body"])
        self.assertEqual(assign, ["POST", "issues/9/assignees", {"assignees[]": "me"}])

    def test_bot_author_is_not_assigned(self):
        self.assertEqual([w[1] for w in self.run_step(author="")], ["issues"])

    def test_failure_with_an_open_issue_comments_on_it(self):
        writes = self.run_step(issues=self.open_issues())
        self.assertEqual([w[:2] for w in writes], [["POST", "issues/7/comments"]])

    def test_success_closes_the_open_issue(self):
        writes = self.run_step("success", issues=self.open_issues())
        self.assertEqual([w[:2] for w in writes], [["POST", "issues/7/comments"], ["PATCH", "issues/7"]])
        self.assertEqual(writes[1][2]["state"], "closed")
        twice = self.run_step("success", issues=[[{"number": 7, "title": self.TITLE}, {"number": 8, "title": self.TITLE}]])
        self.assertEqual([w[1] for w in twice if w[0] == "PATCH"], ["issues/7", "issues/8"])

    def test_success_without_an_issue_writes_nothing(self):
        self.assertEqual(self.run_step("success"), [])

    def test_old_commit_writes_nothing(self):
        for conclusion in ("success", "failure"):
            with self.subTest(conclusion=conclusion):
                self.assertEqual(self.run_step(conclusion, head="b" * 40, issues=self.open_issues()), [])

    def test_missing_runner_waits_for_the_rerun_then_alerts(self):
        for attempt in (1, 2):
            self.assertEqual(self.run_step(attempt=attempt, jobs=self.lost_jobs(), later={"run_attempt": attempt + 1}), [])
            self.assertEqual(self.sleeps, ["30", "30"])
        create = self.run_step(attempt=3, jobs=self.lost_jobs())[0]
        self.assertEqual(self.sleeps, [])
        self.assertIn("- `test (mac)`: cancelled (서버를 받지 못했다)\n", create[2]["body"])

    def test_missing_runner_alerts_when_no_next_attempt_starts(self):
        for name, broken in {"no rerun": [], "unreadable run": ["repos/o/r/actions/runs/5"]}.items():
            with self.subTest(name):
                self.assertEqual(self.run_step(jobs=self.lost_jobs(), broken=broken)[0][:2], ["POST", "issues"])
                self.assertEqual(self.sleeps, ["30"] * 4)

    def test_branch_and_issue_are_read_again_after_the_wait(self):
        self.assertEqual(self.run_step(jobs=self.lost_jobs(), later={"head": "b" * 40}), [])
        self.assertEqual(self.sleeps, ["30", "30"])
        opened = self.run_step(jobs=self.lost_jobs(), later={"issues": self.open_issues()})
        self.assertEqual([w[:2] for w in opened], [["POST", "issues/7/comments"]])
        closed = self.run_step(jobs=self.lost_jobs(), issues=self.open_issues(), later={"issues": [[]]})
        self.assertEqual(closed[0][:2], ["POST", "issues"])
        self.assertEqual(self.run_step(jobs=self.lost_jobs(), later={"broken": ["repos/o/r/commits/main"]}, returncode=1), [])

    def test_wait_is_longer_than_the_rerun_wait_and_shorter_than_the_job(self):
        def number(text, name):
            return int(re.search(rf"^ +{name}: (\d+)", text, re.M).group(1))
        rerun = (ROOT / "github/rerun-unacquired.yml").read_text(encoding="utf-8")
        wait = number(self.text, "WAIT_TRIES") * number(self.text, "WAIT_SECONDS")
        self.assertGreaterEqual(wait, number(rerun, "timeout-minutes") * 60)
        self.assertGreater(number(rerun, "timeout-minutes") * 60, number(rerun, "WAIT_SECONDS"))
        self.assertGreaterEqual(number(self.text, "timeout-minutes") * 60, wait + 300)

    def test_missing_runner_alerts_at_once_when_nothing_reruns_it(self):
        real = self.lost_jobs() + [self.job(4, "lint", "failure")]
        for name, changes in {"no rerun workflow": {"jobs": self.lost_jobs(), "rerun": None},
                              "disabled rerun workflow": {"jobs": self.lost_jobs(), "rerun": "disabled_manually"},
                              "cancelled by a person": {"jobs": self.lost_jobs(), "annotations": {}},
                              "unreadable annotations": {"jobs": self.lost_jobs(), "broken": ["repos/o/r/check-runs/2/annotations"]},
                              "the aggregate job was cancelled": {"jobs": self.lost_jobs()[:2] + [self.job(3, "ci", "cancelled")]},
                              "a real failure too": {"jobs": real}}.items():
            with self.subTest(name):
                self.assertEqual(self.run_step(**changes)[0][:2], ["POST", "issues"])
                self.assertEqual(self.sleeps, [])

    def test_aggregate_job_without_a_runner_waits_like_the_rerun(self):
        for conclusion in ("cancelled", "failure"):
            with self.subTest(conclusion=conclusion):
                jobs = [self.job(1, "test (linux)"), self.job(2, "ci", conclusion, ran=False)]
                self.assertEqual(self.run_step(jobs=jobs, later={"run_attempt": 2}), [])

    def test_aggregate_job_that_fails_alone_is_listed(self):
        jobs = [self.job(1, "test (linux)"), self.job(3, "ci", "failure")]
        self.assertIn("- `ci`: failure\n", self.run_step(jobs=jobs)[0][2]["body"])

    def test_run_that_neither_passed_nor_failed_writes_nothing(self):
        for conclusion in ("skipped", "neutral"):
            with self.subTest(conclusion=conclusion):
                self.assertEqual(self.run_step(conclusion, issues=self.open_issues()), [])

    def test_run_without_jobs_still_alerts(self):
        self.assertIn("실패한 job을 찾지 못했다", self.run_step("startup_failure", jobs=[self.job(1, "x")])[0][2]["body"])

    def test_failed_read_fails_the_step_and_writes_nothing(self):
        for path in ("commits/main", "issues", "actions/runs/5/attempts/1/jobs"):
            with self.subTest(path=path):
                self.assertEqual(self.run_step(broken=[f"repos/o/r/{path}"], returncode=1), [])

    def test_trigger_condition_and_permissions(self):
        on_block = self.code.split("\non:\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual(on_block, "  workflow_run:\n    workflows: [ci, CI]\n    types: [completed]")
        condition = " ".join(self.code.split("\n    if: >-\n", 1)[1].split("\n    runs-on:", 1)[0].split())
        self.assertEqual(condition, "${{ github.event.workflow_run.event == 'push' "
                         "&& github.event.workflow_run.head_branch == github.event.repository.default_branch "
                         "&& github.event.workflow_run.head_repository.full_name == github.repository }}")
        self.assertIn("\npermissions: {}\n", self.code)
        self.assertNotIn("uses:", self.code)
        self.assertNotIn("${{", self.script)


class RerunUnacquiredWorkflowTests(unittest.TestCase):
    """The step's script against a fake gh that pages, filters and picks the HTTP method the way gh and GitHub do."""
    NOT_ACQUIRED = "The job was not acquired by Runner of type hosted even after multiple attempts"
    REPEATEDLY = "The job was not started because it repeatedly failed to be acquired (5 attempts)."
    # A read is GET only with --method GET: gh turns a call with fields into a POST. --paginate prints the pages one after another.
    GH = r'''
import json, sys
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
tmp = Path(__file__).resolve().parent
args, method, fields, paginate, rest = sys.argv[2:], None, [], False, []
assert sys.argv[1] == "api", sys.argv
while args:
    arg = args.pop(0)
    if arg == "--method":
        method = args.pop(0)
    elif arg == "-f":
        fields.append(tuple(args.pop(0).split("=", 1)))
    elif arg == "--paginate":
        paginate = True
    elif arg != "--silent":
        rest.append(arg)
method = method or ("POST" if fields else "GET")
(url,) = rest
with open(tmp / "calls", "a", encoding="utf-8") as log:
    log.write(json.dumps([method, url, dict(fields)]) + "\n")
number = len((tmp / "calls").read_text(encoding="utf-8").splitlines())
state = json.loads((tmp / "state.json").read_text(encoding="utf-8"))
broken = state["break"].get(str(number))
if broken == "error":
    print('{"message":"Server Error","status":"502"}')
    sys.exit("gh: Server Error (HTTP 502)")
if broken is not None and broken != "late error":
    print(broken, end="")
    sys.exit(0)
query = {**dict(parse_qsl(urlsplit(url).query)), **dict(fields)}
path, run = urlsplit(url).path, state["run"]
if method == "POST":
    sys.exit(0 if path == f"repos/o/r/actions/runs/{run['id']}/rerun-failed-jobs" else "gh: Not Found (HTTP 404)")
size, key = int(query.get("per_page", 30)), None
if path == f"repos/o/r/actions/runs/{run['id']}":
    print(json.dumps(run))
    sys.exit(1 if broken else 0)
if path == f"repos/o/r/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs":
    items, key = state["jobs"], "jobs"
elif path.startswith("repos/o/r/check-runs/") and path.endswith("/annotations"):
    items = [{"annotation_level": "failure", "message": m} for m in state["annotations"].get(path.split("/")[4], [])]
elif path == "repos/o/r/pulls":
    items = [p for p in state["pulls"] if p["state"] == query["state"] and "o:" + p["head"]["ref"] == query["head"]]
elif path == "repos/o/r/commits":
    items = [{"sha": sha} for sha in state["branches"][query["sha"]]]
elif path == "repos/o/r/actions/runs":
    items = [r for r in state["runs"] if r["head_sha"] == query["head_sha"] and r["event"] == query["event"]]
    key = "workflow_runs"
else:
    sys.exit("gh: Not Found (HTTP 404)")
pages = [items[i:i + size] for i in range(0, len(items), size)] or [[]]
total = len(items) + state["missing"] if key == "jobs" else len(items)
for page in pages if paginate else pages[:1]:
    print(json.dumps({"total_count": total, key: page} if key else page), end="")
sys.exit(1 if broken else 0)  # "late error": the pages look whole, but gh failed
'''

    def setUp(self):
        self.text = (ROOT / "github/rerun-unacquired.yml").read_text(encoding="utf-8")
        self.code = "\n".join(line for line in self.text.splitlines() if not line.strip().startswith("#"))
        self.script = workflow_step(self.text, "Re-run jobs that got no runner")["run"]
        block = self.code.split("\n        env:\n", 1)[1].split("\n        run: |", 1)[0]
        env = dict(line.strip().split(": ", 1) for line in block.splitlines())
        self.constants = {name: value.strip("'") for name, value in env.items() if "${{" not in value}

    @staticmethod
    def job(id, name, conclusion="success", ran=True, **changes):
        return {"id": id, "name": name, "status": "completed", "conclusion": conclusion,
                "steps": [{"name": "Set up job"}] if ran else [], "runner_id": 1000 + id if ran else 0,
                "runner_name": f"GitHub Actions {id}" if ran else "",
                "check_run_url": f"https://api.github.com/repos/o/r/check-runs/{id}", **changes}

    def state(self, event="pull_request", branch="topic", message=NOT_ACQUIRED, lost="cancelled", extra=()):
        """A finished run: linux passed, macOS got no runner, the aggregate job failed because of it."""
        run = {"id": 5, "run_attempt": 1, "run_number": 40, "workflow_id": 9, "status": "completed", "conclusion": "failure",
               "event": event, "head_sha": "a" * 40, "head_branch": branch}
        return {"run": run, "runs": [dict(run)], "missing": 0, "break": {},
                "jobs": [self.job(1, "test (linux)"), self.job(2, "test (mac)", lost, ran=False), *extra,
                         self.job(3, "ci", "failure")],
                "annotations": {"2": [message, "Due to capacity constraints, jobs may experience longer queue times."],
                                "3": ["Process completed with exit code 1."]},
                "pulls": [{"state": "open", "head": {"ref": branch, "sha": "a" * 40, "repo": {"full_name": "o/r"}}}],
                "branches": {"main": ["a" * 40]}}

    def run_step(self, state, during_wait=None, **env):
        """Run the script as Actions does (`bash -e`); during_wait changes the state while it sleeps."""
        run = state["run"]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "state.json").write_text(json.dumps(state), encoding="utf-8")
            after = copy.deepcopy(state)
            if during_wait:
                during_wait(after)
            (tmp / "after.json").write_text(json.dumps(after), encoding="utf-8")
            (tmp / "fake.py").write_text(self.GH, encoding="utf-8")
            (tmp / "gh").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I -S "{tmp}/fake.py" "$@"\n', encoding="utf-8")
            (tmp / "sleep").write_text(f'#!/bin/sh\necho "$1" >> "{tmp}/slept"\ncp "{tmp}/after.json" "{tmp}/state.json"\n',
                                       encoding="utf-8")
            for name in ("gh", "sleep"):
                (tmp / name).chmod(0o755)
            (tmp / "step.sh").write_text(self.script, encoding="utf-8")
            result = subprocess.run(
                ["bash", "-e", str(tmp / "step.sh")], cwd=tmp, capture_output=True, text=True, encoding="utf-8",
                env={**os.environ, "PATH": f"{tmp}{os.pathsep}{os.environ['PATH']}", "GITHUB_STEP_SUMMARY": str(tmp / "summary"),
                     "GH_TOKEN": "t", "REPO": "o/r", "DEFAULT_BRANCH": "main", "RUN_ID": str(run["id"]),
                     "ATTEMPT": str(run["run_attempt"]), "EVENT": run["event"], "HEAD_SHA": run["head_sha"],
                     "HEAD_BRANCH": run["head_branch"], **self.constants, **env})
            self.files = sorted(p.name for p in tmp.iterdir())
            self.calls = [json.loads(line) for line in (tmp / "calls").read_text(encoding="utf-8").splitlines()]
            self.slept = (tmp / "slept").read_text().split() if (tmp / "slept").exists() else []
            self.summary = (tmp / "summary").read_text(encoding="utf-8") if (tmp / "summary").exists() else ""
        self.posts = [call for call in self.calls if call[0] != "GET"]
        return result

    def assert_rerun(self, state, during_wait=None, **env):
        result = self.run_step(state, during_wait, **env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.posts, [["POST", "repos/o/r/actions/runs/5/rerun-failed-jobs", {}]], result.stdout)
        self.assertEqual(self.calls[-1], self.posts[0])
        self.assertEqual(self.slept, [self.constants["WAIT_SECONDS"]])
        self.assertIn("다시 돌린다", self.summary)

    def assert_stop(self, reason, state, during_wait=None, waited=False, **env):
        result = self.run_step(state, during_wait, **env)
        self.assertEqual((result.returncode, self.posts), (0, []), result.stdout + result.stderr)
        self.assertIn("다시 돌리지 않는다: ", self.summary)
        self.assertIn(reason, self.summary)
        self.assertIn(self.summary, result.stdout)
        self.assertEqual(bool(self.slept), waited or bool(during_wait))

    def assert_error(self, state, during_wait=None, **env):
        result = self.run_step(state, during_wait, **env)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("::error::", result.stdout)
        self.assertIn("오류라서 다시 돌리지 않는다", self.summary)
        return result

    def test_trigger_and_condition(self):
        on_block = self.code.split("\non:\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual(on_block, "  workflow_run:\n    workflows: [ci, CI]\n    types: [completed]")
        for rel in ("github/ci.yml", ".github/workflows/check.yml"):
            self.assertIn("\nname: ci\n", "\n" + (ROOT / rel).read_text(encoding="utf-8"), rel)
        condition = self.code.split("\n    if: >-\n", 1)[1].split("\n    runs-on:", 1)[0]
        self.assertEqual(" ".join(condition.split()), "${{ github.event.workflow_run.conclusion != 'success' "
                         "&& (github.event.workflow_run.event == 'pull_request' || (github.event.workflow_run.event == 'push' "
                         "&& github.event.workflow_run.head_branch == github.event.repository.default_branch)) "
                         "&& github.event.workflow_run.head_repository.full_name == github.repository }}")
        self.assertNotIn("merge_group", self.code)

    def test_permissions_are_minimal_and_nothing_is_checked_out(self):
        self.assertIn("\npermissions: {}\n", self.code)
        block = self.code.split("\n    permissions:\n", 1)[1].split("\n    steps:", 1)[0]
        self.assertEqual([line.partition("#")[0].strip() for line in block.splitlines()],
                         ["actions: write", "checks: read", "contents: read", "pull-requests: read"])
        self.assertNotIn("uses:", self.code)

    def test_event_values_reach_the_shell_only_through_env(self):
        self.assertNotIn("${{", self.script)
        self.assertNotIn("eval", self.script)
        self.assertEqual(self.constants, {"AGGREGATE_JOBS": '["ci"]', "MAX_ATTEMPTS": "6", "WAIT_SECONDS": "600"})
        timeout = int(self.code.split("\n    timeout-minutes: ", 1)[1].split()[0])
        self.assertLess(int(self.constants["WAIT_SECONDS"]), timeout * 60)

    def test_reruns_a_run_whose_only_problem_is_a_lost_runner(self):
        for event, branch in (("pull_request", "topic"), ("push", "main")):
            for message in (self.NOT_ACQUIRED, self.REPEATEDLY):
                for lost in ("cancelled", "failure"):
                    with self.subTest(event=event, message=message, lost=lost):
                        self.assert_rerun(self.state(event, branch, message, lost))

    def test_reruns_when_the_aggregate_job_is_lost_too_or_jobs_were_skipped(self):
        state = self.state(extra=[self.job(4, "deploy", "skipped", ran=False)])
        state["jobs"][-1] = self.job(3, "ci", "cancelled", ran=False, runner_id=None, runner_name=None)
        state["annotations"]["3"] = [self.REPEATEDLY]
        self.assert_rerun(state)

    def test_a_job_that_ended_for_another_reason_stops_it(self):
        for conclusion in ("failure", "timed_out", "cancelled", "neutral", "action_required"):
            with self.subTest(conclusion=conclusion):
                self.assert_stop("다른 이유로 끝난 job이 있다: `lint`", self.state(extra=[self.job(4, "lint", conclusion)]))
        state = self.state(extra=[self.job(4, "waiting", "cancelled", ran=False)])
        state["annotations"]["4"] = ["Canceling since a higher priority waiting request for ci-1 exists"]
        self.assert_stop("서버를 못 받았다는 기록이 없는 job이 있다: `waiting`", state)
        state = self.state()
        state["jobs"][-1]["conclusion"] = "cancelled"
        self.assert_stop("`ci`(cancelled)", state)

    def test_an_aggregate_failure_without_a_lost_job_stops_it(self):
        state = self.state()
        del state["jobs"][1]
        self.assert_stop("서버를 못 받은 job이 없다", state)
        state["jobs"] = []
        self.assert_stop("서버를 못 받은 job이 없다", state)

    def test_the_message_does_not_count_when_the_job_had_a_step_or_a_runner(self):
        # A job that ran can print the same message with ::error::.
        for changes in ({"steps": [{"name": "Set up job"}]}, {"steps": None}, {"runner_id": 7}, {"runner_name": "GitHub Actions 7"}):
            with self.subTest(changes=changes):
                state = self.state()
                state["jobs"][1].update(changes)
                self.assert_stop("다른 이유로 끝난 job이 있다: `test (mac)`", state)

    def test_attempt_limit(self):
        limit = int(self.constants["MAX_ATTEMPTS"])
        state = self.state()
        state["run"]["run_attempt"] = limit - 1
        self.assert_rerun(state)
        state["run"]["run_attempt"] = limit
        self.assert_stop("한도", state)

    def test_a_stale_commit_is_not_rerun(self):
        def pushed(state):
            state["pulls"][0]["head"]["sha"] = "b" * 40

        def closed(state):
            state["pulls"][0]["state"] = "closed"

        def forked(state):
            state["pulls"][0]["head"]["repo"] = None

        for change in (pushed, closed, forked):
            with self.subTest(change=change.__name__):
                self.assert_stop("열린 PR의 head가 아니다", self.state(), during_wait=change)
                state = self.state()
                change(state)
                self.assert_stop("열린 PR의 head가 아니다", state)
        self.assert_stop("기본 브랜치의 head가 아니다", self.state("push", "main"),
                         during_wait=lambda state: state["branches"]["main"].insert(0, "b" * 40))

    def test_a_newer_run_or_attempt_during_the_wait_stops_it(self):
        def newer(state):
            state["runs"].insert(0, {**state["run"], "id": 6, "run_number": 41, "status": "in_progress"})

        def attempt(state):
            state["run"].update(run_attempt=2, status="in_progress", conclusion=None)

        def running(state):
            state["run"].update(status="in_progress", conclusion=None)

        def passed(state):
            state["run"]["conclusion"] = "success"

        for change, reason in ((newer, "더 새 실행"), (attempt, "다른 시도"), (running, "끝나지 않았다"), (passed, "성공했다")):
            with self.subTest(change=change.__name__):
                self.assert_stop(reason, self.state(), during_wait=change)

    def test_other_runs_of_the_commit_do_not_count_as_newer(self):
        state = self.state()
        state["runs"] += [{**state["run"], "id": 4, "run_number": 39}, {**state["run"], "id": 7, "run_number": 90, "workflow_id": 8},
                          {**state["run"], "id": 8, "run_number": 41, "event": "push"}]
        self.assert_rerun(state)

    def test_jobs_runs_and_annotations_after_the_first_page_count(self):
        many = [self.job(i, f"unit {i}") for i in range(100, 220)]
        self.assert_rerun(self.state(extra=many))
        self.assert_stop("`late`(failure)", self.state(extra=[*many, self.job(300, "late", "failure")]))
        state = self.state()
        state["annotations"]["2"] = ["notice"] * 120 + [self.NOT_ACQUIRED]
        self.assert_rerun(state)
        state = self.state()
        state["runs"] += [{**state["run"], "id": 1000 + i, "run_number": 90 if i == 119 else i - 100} for i in range(120)]
        self.assert_stop("더 새 실행", state)

    def test_an_incomplete_job_list_is_an_error(self):
        state = self.state()
        state["missing"] = 1
        self.assert_error(state)
        for changes in ({"status": "in_progress"}, {"conclusion": None}, {"id": 1},
                        {"check_run_url": "https://x/check-runs/2;id"}):
            with self.subTest(changes=changes):
                state = self.state()
                state["jobs"][1].update(changes)
                self.assert_error(state)
                self.assertEqual(self.posts, [])

    @unittest.skipUnless(os.environ.get("CI") or os.environ.get("BASELINE_SLOW_TESTS"), "느린 테스트: CI나 BASELINE_SLOW_TESTS=1에서 돈다")
    def test_an_error_at_any_call_fails_the_step_without_a_rerun(self):
        for event, branch in (("pull_request", "topic"), ("push", "main")):
            self.assert_rerun(self.state(event, branch))
            total = len(self.calls)
            self.assertEqual(total, 11)
            for number in range(1, total + 1):
                every = event == "pull_request" and number < total
                for answer in ("error", "late error", "", "{}", '[{"', "null") if every else ("error",):
                    with self.subTest(event=event, call=number, answer=answer):
                        state = self.state(event, branch)
                        state["break"] = {str(number): answer}
                        self.assert_error(state, during_wait=lambda after: None)
                        self.assertEqual(len(self.calls), number)
                        self.assertEqual(len(self.posts), int(number == total))

    def test_a_broken_setting_is_an_error(self):
        for name, value in (("AGGREGATE_JOBS", "ci"), ("AGGREGATE_JOBS", '"ci"'), ("MAX_ATTEMPTS", "six"), ("MAX_ATTEMPTS", '"6"')):
            with self.subTest(name=name, value=value):
                self.assert_error(self.state(), **{name: value})
                self.assertEqual(self.posts, [])

    def test_aggregate_names_come_from_the_setting(self):
        state = self.state()
        state["jobs"][-1]["name"] = "all checks"
        self.assert_stop("`all checks`", state)
        self.assert_rerun(state, AGGREGATE_JOBS='["ci", "all checks"]')

    def test_hostile_names_stay_data(self):
        branch = "@x$(touch pwned)`touch pwned`;&state=closed#\"'"
        self.assert_rerun(self.state(branch=branch))
        self.assertEqual({call[2]["head"] for call in self.calls if call[1] == "repos/o/r/pulls"}, {f"o:{branch}"})
        self.assertNotIn("pwned", self.files)
        name = "$(touch pwned)`touch pwned`\n::error::x\t<b>[l](u) ##[error]y" + "z" * 200
        self.assert_stop("다른 이유로", self.state(extra=[self.job(4, name, "failure")]))
        self.assertNotIn("pwned", self.files)
        self.assertEqual(self.summary.count("\n"), 1)
        self.assertEqual(self.summary.count("`"), 2)
        for text in ("<b>", "[", "z" * 101):
            self.assertNotIn(text, self.summary)


class CloseLinkedTest(unittest.TestCase):
    when = "2024-01-01T00:00:00Z"

    def setUp(self):
        self.ns = {"__name__": "wf"}
        import textwrap
        raw = (ROOT / "github/close-linked.yml").read_text()
        exec(textwrap.dedent(raw.split("run: |\n", 1)[1]), self.ns)
        self.env = {"GITHUB_RUN_ATTEMPT": "1", "GITHUB_REPOSITORY": "o/r", "BASELINE_QUEUE_LOGIN": "q[bot]"}
        pr = {"number": 7, "merged": True, "head": {"repo": {"full_name": "o/r"}}, "base": {"ref": "main"},
              "merged_by": {"login": "q[bot]"}, "user": {"login": "alice"}}
        self.ev = {"action": "closed", "pull_request": pr,
                   "repository": {"private": False, "full_name": "o/r", "default_branch": "main"}}
        self.issue = {"__typename": "Issue", "number": 3, "state": "OPEN", "stateReason": None, "updatedAt": self.when,
                      "repository": {"nameWithOwner": "o/r", "isPrivate": False},
                      "labels": {"pageInfo": {"hasNextPage": False}, "nodes": [{"name": "ready-for-agent"}]}}

    def test_gate(self):
        gate = self.ns["gate"]
        self.assertTrue(gate(self.ev, self.env))
        self.assertFalse(gate(self.ev, dict(self.env, GITHUB_RUN_ATTEMPT="2")))
        self.assertFalse(gate(self.ev, dict(self.env, BASELINE_QUEUE_LOGIN="")))
        self.ev["pull_request"]["head"]["repo"] = None
        self.assertFalse(gate(self.ev, self.env))

    def test_skip_false_positives(self):
        eligible = self.ns["eligible"]
        self.assertTrue(eligible(self.issue, "o/r", "2024-01-02T00:00:00Z"))
        self.assertFalse(eligible(self.issue, "o/r", "2023-12-31T00:00:00Z"))  # 병합 후 갱신됨
        self.assertFalse(eligible(self.issue, "x/y", "2024-01-02T00:00:00Z"))
        self.issue["labels"]["nodes"].append({"name": "WontFix"})
        self.assertFalse(eligible(self.issue, "o/r", "2024-01-02T00:00:00Z"))

    def test_close(self):
        cur = {"number": 3, "repository_url": "https://api.github.com/repos/o/r", "state": "open", "updated_at": self.when, "labels": [{"name": "Ready-For-Agent"}]}
        gh = self.ns["gh"] = Mock(return_value=cur)
        self.assertTrue(self.ns["close"]("o/r", self.issue))
        gh.assert_called_with("repos/o/r/issues/3", "-X", "PATCH", "-f", "state=closed", "-f", "state_reason=completed")
        gh.reset_mock()
        cur["updated_at"] = "2024-01-03T00:00:00Z"
        self.assertFalse(self.ns["close"]("o/r", self.issue))
        gh.assert_called_once_with("repos/o/r/issues/3")

    def test_redaction(self):
        err = subprocess.CalledProcessError(1, ["gh", "api"], stderr="ghs_secret")
        self.ns["gh"] = Mock(side_effect=err)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "event.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.ev, f)
            buf = io.StringIO()
            with patch.dict(os.environ, dict(self.env, GITHUB_EVENT_PATH=path)), redirect_stdout(buf):
                self.assertEqual(self.ns["run"](), 1)
        self.assertIn("CalledProcessError", buf.getvalue())
        self.assertNotIn("ghs_secret", buf.getvalue())


class CloudDelegation(unittest.TestCase):
    sha = "a" * 40
    ref = "refs/heads/baseline/task-7"
    url = "https://github.com/owner/repo.git"

    def setUp(self):
        self.writes = []
        self.git = {"branch --show-current": "main", "rev-parse HEAD": self.sha,
                    "status --porcelain --untracked-files=all": "",
                    "remote get-url --all origin": self.url,
                    "remote get-url --push --all origin": self.url}
        self.responses = {
            "user": {"login": "dev"},
            "repos/owner/repo": {"full_name": "owner/repo", "permissions": {"push": True},
                                 "default_branch": "main", "archived": False, "disabled": False},
            "branches/main": {"name": "main", "commit": {"sha": self.sha}},
            "issues/7": {"number": 7, "state": "open", "repository_url": "https://api.github.com/repos/owner/repo"},
            "issues/7/timeline": [], "branches": [], "pulls": [], "pulls?state=all": [],
        }

    def execute(self, action="claim", *extra):
        args = ["cloud", action, "7", *extra]
        if action in ("claim", "prepare"):
            args.extend(["--head", self.sha])
        with patch("subprocess.run", self.request), patch("subprocess.Popen", self.request), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return b.main(args)

    def request(self, cmd, **kwargs):
        if cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, self.git[" ".join(cmd[1:])]+"\n", "")
        self.assertEqual(cmd[:4], ["gh", "api", "--hostname", "github.com"])
        path = cmd[4].removeprefix("repos/owner/repo/")
        if "POST" in cmd:
            self.assertEqual(cmd[5:9], ["--method", "POST", "--include", "-f"])
            self.writes.append((path, dict(field.split("=", 1) for field in cmd[9::2])))
            body = self.create(cmd)
        else:
            if path.startswith("pulls?state=all"):
                self.assertEqual(path, "pulls?state=all&head=owner%3Abaseline%2Ftask-7&per_page=100&page=1")
                key = "pulls?state=all"
            else:
                key = path.split("?per_page=")[0]
            body = json.dumps(self.responses[key])
        process = Mock(stdout=io.BytesIO(body.encode()))
        process.wait.return_value = process.poll.return_value = 0 if body else 1
        return nullcontext(process)

    def create(self, cmd):
        self.responses["branches"].append({"name": "baseline/task-7", "commit": {"sha": self.sha}})
        body = {"ref": self.ref, "object": {"sha": self.sha, "type": "commit"}}
        return "HTTP/2 201 Created\r\n\r\n" + json.dumps(body)

    def test_only_first_claim_succeeds(self):
        self.assertEqual(self.execute(), 0)
        self.assertNotEqual(self.execute(), 0)
        self.assertEqual(self.writes, [("git/refs", {"ref": self.ref, "sha": self.sha})])

    def test_read_only_and_prior_work(self):
        self.assertEqual(self.execute("prepare"), 0)
        for key, value in [
            ("pulls?state=all", [{"number": 12, "state": "closed", "merged_at": "yesterday"}]),
            ("pulls?state=all", [{"number": 12, "state": "closed", "merged_at": None}]),
            ("issues/7/timeline", [{"event": "cross-referenced", "source": {"issue": {"pull_request": {}}}}]),
            ("pulls", [{"head": {"ref": "feature"}, "title": "", "body": "Closes #7"}]),
            ("branches", [{"name": "feature/7-abc", "commit": {"sha": self.sha}}]),
        ]:
            with self.subTest(key=key), patch.dict(self.responses, {key: value}):
                self.assertEqual(self.execute("status"), 0)
                self.assertNotEqual(self.execute(), 0)
        self.assertFalse(self.writes)

    def test_open_pr_issue_number_boundary(self):
        for field in ("title", "body"):
            for mention in ("#7번", "#7을", "#7_fix", "/issues/7입니다"):
                with self.subTest(field=field, mention=mention):
                    self.responses["pulls"] = [{"head": {"ref": "feature"}, "title": "", "body": "", field: mention}]
                    self.assertNotEqual(self.execute("prepare"), 0)
                    self.assertFalse(self.writes)
        self.responses["pulls"] = [{"head": {"ref": "feature"}, "title": "#70", "body": "/issues/70"}]
        self.assertEqual(self.execute("prepare"), 0)

    def test_refuses_uncertain_inputs(self):
        for target, key, value in [
            (self.git, "branch --show-current", "topic"),
            (self.git, "rev-parse HEAD", "b"*40),
            (self.git, "status --porcelain --untracked-files=all", "?? new"),
            (self.git, "remote get-url --push --all origin", self.url+"\n"+self.url),
            (self.responses["repos/owner/repo"], "permissions", {"push": False}),
            (self.responses["branches/main"]["commit"], "sha", "b"*40),
            (self.responses["issues/7"], "pull_request", {}),
            (self.responses["issues/7"], "state", "closed"),
            (self.responses, "branches", None),
        ]:
            with self.subTest(key=key), patch.dict(target, {key: value}):
                self.assertNotEqual(self.execute(), 0)
        self.assertFalse(self.writes)

    def test_race_lost_response_or_late_pr_never_retries(self):
        def race(cmd):
            response = original(cmd)
            if outcome == "lost":
                raise subprocess.TimeoutExpired(cmd, 30)
            if outcome == "conflict":
                return ""
            if outcome == "late":
                self.responses["pulls?state=all"] = [{"number": 8}]
            if outcome == "oversized":
                response += " " * (b.MAX_READ * 32)
            if outcome == "ambiguous":
                response = response.replace("201", "200")
            return response

        for outcome in ("lost", "conflict", "late", "ambiguous", "oversized"):
            self.writes.clear()
            with self.subTest(outcome=outcome), patch.dict(self.responses, {"branches": []}):
                original = self.create
                with patch.object(self, "create", race):
                    self.assertNotEqual(self.execute(), 0)
                self.assertEqual(len(self.writes), 1)

    def test_finish_checks_merge_and_cleanup_separately(self):
        repo = {"full_name": "owner/repo"}
        pr = {"head": {"ref": "baseline/task-7", "repo": repo, "sha": self.sha},
              "base": {"ref": "main", "repo": repo}, "state": "closed", "merged": True,
              "number": 8, "merge_commit_sha": "b"*40, "body": "latency < 5 ms\nCloses #7"}
        self.responses.update({"pulls/8": pr, "pulls?state=all": [pr]})
        args = ("finish", "8", "--reviewed", self.sha)
        self.assertEqual(self.execute(*args), 0)
        for body in ("``example\nCloses #7\n``", "Closes #70\n```\nCloses #7\n```", "<!--\nCloses #7\n-->"):
            with patch.dict(pr, {"body": body}):
                self.assertNotEqual(self.execute(*args), 0)
        for key, value in (("body", "Closes #70"), ("merged", False), ("head", dict(pr["head"], sha="b"*40))):
            with patch.dict(pr, {key: value}):
                self.assertNotEqual(self.execute(*args), 0)
        self.responses["branches"] = [{"name": "baseline/task-7", "commit": {"sha": self.sha}}]
        self.assertNotEqual(self.execute(*args), 0)
        self.assertFalse(self.writes)


if __name__ == "__main__":
    unittest.main()
