"""Behavior tests for the Codex launcher, without model or network requests."""

from __future__ import annotations

from contextlib import redirect_stderr
import importlib.util
from io import StringIO
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run.py"
SPEC = importlib.util.spec_from_file_location("crewai_codex_run", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Cannot load launcher at {SCRIPT}")
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)


class LauncherTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "crewAI 中文 fork"
        self.root.mkdir()
        self.project = Path(temporary.name) / "游戏 项目"
        self.project.mkdir()
        self.scripts = self.root / ".venv" / ("Scripts" if os.name == "nt" else "bin")
        self.scripts.mkdir(parents=True)
        self.python = self.scripts / ("python.exe" if os.name == "nt" else "python")
        self.python.touch()
        self.addCleanup(patch.stopall)
        patch.object(launcher, "REPO_ROOT", self.root).start()
        patch.object(launcher.sys, "prefix", str(self.root / ".venv")).start()
        self.process_environment = {"PATH": "original-path", "PROCESS_ONLY": "present"}
        patch.dict(os.environ, self.process_environment, clear=True).start()
        self.run = patch.object(launcher.subprocess, "run").start()
        self.run.return_value = subprocess.CompletedProcess([], 0)

    def test_defaults_to_run_and_current_directory(self) -> None:
        with patch.object(Path, "cwd", return_value=self.project):
            result = launcher.main([])
        self.assertEqual(result, 0)
        self.assertEqual(
            self.run.call_args.args[0],
            [str(self.python), "-m", "crewai_cli.cli", "run"],
        )
        self.assertEqual(self.run.call_args.kwargs["cwd"], self.project)
        self.assertIs(self.run.call_args.kwargs["check"], False)
        self.assertNotIn("capture_output", self.run.call_args.kwargs)
        self.assertNotIn("stdout", self.run.call_args.kwargs)
        self.assertNotIn("stderr", self.run.call_args.kwargs)

    def test_forwards_arguments_without_reparsing_or_shell(self) -> None:
        forwarded = [
            "run",
            "--inputs",
            '{"topic":"游戏 A & B"}',
            "--project",
            "literal",
        ]
        result = launcher.main(["--project", str(self.project), "--", *forwarded])
        self.assertEqual(result, 0)
        self.assertEqual(self.run.call_args.args[0][3:], forwarded)
        self.assertNotIn("shell", self.run.call_args.kwargs)

    def test_empty_separator_uses_run(self) -> None:
        launcher.main(["--project", str(self.project), "--"])
        self.assertEqual(self.run.call_args.args[0][-1], "run")

    def test_preserves_native_exit_status(self) -> None:
        self.run.return_value = subprocess.CompletedProcess([], 23)
        self.assertEqual(launcher.main(["--project", str(self.project)]), 23)

    def test_environment_priority_and_dotenv_syntax(self) -> None:
        (self.root / ".env").write_text(
            "GLOBAL_ONLY=default\nSHARED=global\nSHELL_WINS=global\n"
            'QUOTED="two words # literal"\nBARE\n',
            encoding="utf-8",
        )
        (self.project / ".env").write_text(
            "SHARED=project\nPROJECT_ONLY=local\nEMPTY=\nBARE\n", encoding="utf-8"
        )
        os.environ.update({"SHARED": "process", "SHELL_WINS": "process"})
        before = dict(os.environ)
        launcher.main(["--project", str(self.project)])
        environment = self.run.call_args.kwargs["env"]
        self.assertEqual(environment["GLOBAL_ONLY"], "default")
        self.assertEqual(environment["SHARED"], "project")
        self.assertEqual(environment["SHELL_WINS"], "process")
        self.assertEqual(environment["QUOTED"], "two words # literal")
        self.assertEqual(environment["PROJECT_ONLY"], "local")
        self.assertEqual(environment["EMPTY"], "")
        self.assertNotIn("BARE", environment)
        self.assertEqual(dict(os.environ), before)

    def test_explicit_settings_replace_repo_defaults(self) -> None:
        (self.root / ".env").write_text(
            "REPO_ONLY=default\nSHARED=repo\n", encoding="utf-8"
        )
        explicit = self.project / "配置 文件.env"
        explicit.write_text("EXPLICIT_ONLY=yes\nSHARED=explicit\n", encoding="utf-8")
        (self.project / ".env").write_text("SHARED=project\n", encoding="utf-8")
        launcher.main(["--project", str(self.project), "--env-file", str(explicit)])
        environment = self.run.call_args.kwargs["env"]
        self.assertNotIn("REPO_ONLY", environment)
        self.assertEqual(environment["EXPLICIT_ONLY"], "yes")
        self.assertEqual(environment["SHARED"], "project")

    def test_dotenv_interpolation_uses_defaults_and_process_values(self) -> None:
        (self.root / ".env").write_text(
            "HOST=default-host\nAPI_URL=https://${HOST}/v1\nFALLBACK=model-a\n",
            encoding="utf-8-sig",
        )
        (self.project / ".env").write_text(
            "MODEL=${FALLBACK}\nPROJECT_URL=${API_URL}/project\n", encoding="utf-8-sig"
        )
        os.environ["HOST"] = "process-host"
        launcher.main(["--project", str(self.project)])
        environment = self.run.call_args.kwargs["env"]
        self.assertEqual(environment["API_URL"], "https://process-host/v1")
        self.assertEqual(environment["MODEL"], "model-a")
        self.assertEqual(environment["PROJECT_URL"], "https://process-host/v1/project")

    def test_missing_default_settings_are_optional(self) -> None:
        self.assertEqual(launcher.main(["--project", str(self.project)]), 0)
        self.assertEqual(self.run.call_args.kwargs["env"]["PROCESS_ONLY"], "present")

    def test_prepend_fork_python_to_path(self) -> None:
        launcher.main(["--project", str(self.project)])
        self.assertEqual(
            self.run.call_args.kwargs["env"]["PATH"],
            str(self.scripts) + os.pathsep + "original-path",
        )

    def test_relative_paths_resolve_from_invocation_directory(self) -> None:
        (self.project / "settings.env").write_text("EXPLICIT=yes\n", encoding="utf-8")
        invocation_directory = Path.cwd()
        os.chdir(self.project)
        try:
            result = launcher.main(["--project", ".", "--env-file", "settings.env"])
        finally:
            os.chdir(invocation_directory)
        self.assertEqual(result, 0)
        self.assertEqual(self.run.call_args.kwargs["cwd"], self.project)
        self.assertEqual(self.run.call_args.kwargs["env"]["EXPLICIT"], "yes")

    def test_missing_explicit_settings_fail_before_launch(self) -> None:
        errors = StringIO()
        with redirect_stderr(errors):
            result = launcher.main(
                [
                    "--project",
                    str(self.project),
                    "--env-file",
                    str(self.project / "missing.env"),
                ]
            )
        self.assertEqual(result, 2)
        self.assertIn("settings file does not exist", errors.getvalue())
        self.run.assert_not_called()

    def test_invalid_project_fails_before_launch(self) -> None:
        errors = StringIO()
        with redirect_stderr(errors):
            result = launcher.main(["--project", str(self.project / "missing")])
        self.assertEqual(result, 2)
        self.assertIn("project directory does not exist", errors.getvalue())
        self.run.assert_not_called()

    def test_missing_python_environment_has_setup_hint(self) -> None:
        self.python.unlink()
        errors = StringIO()
        with redirect_stderr(errors):
            result = launcher.main(["--project", str(self.project)])
        self.assertEqual(result, 2)
        self.assertIn("install.ps1", errors.getvalue())
        self.run.assert_not_called()

    def test_bootstraps_with_fork_environment(self) -> None:
        arguments = ["--project", str(self.project), "--", "--version"]
        with patch.object(launcher.sys, "prefix", "unrelated-python"):
            self.assertEqual(launcher.main(arguments), 0)
        self.assertEqual(
            self.run.call_args.args[0], [str(self.python), str(SCRIPT), *arguments]
        )
        self.assertNotIn("cwd", self.run.call_args.kwargs)

    def test_runs_python_workflow_with_chinese_paths_and_arguments(self) -> None:
        workflow = self.project / "多智能体 工作流.py"
        workflow.touch()
        forwarded = ["--topic", "玩法 A & B", "--python", "literal.py"]
        result = launcher.main(
            [
                "--project",
                str(self.project),
                "--python",
                str(workflow),
                "--",
                *forwarded,
            ]
        )
        self.assertEqual(result, 0)
        self.assertEqual(
            self.run.call_args.args[0], [str(self.python), str(workflow), *forwarded]
        )
        self.assertEqual(self.run.call_args.kwargs["cwd"], self.project)
        self.assertNotIn("capture_output", self.run.call_args.kwargs)
        self.assertNotIn("shell", self.run.call_args.kwargs)

    def test_relative_python_workflow_resolves_inside_project(self) -> None:
        workflow = self.project / "workflow.py"
        workflow.touch()
        result = launcher.main(
            ["--project", str(self.project), "--python", "workflow.py"]
        )
        self.assertEqual(result, 0)
        self.assertEqual(self.run.call_args.args[0], [str(self.python), str(workflow)])

    def test_missing_python_workflow_fails_before_launch(self) -> None:
        errors = StringIO()
        with redirect_stderr(errors):
            result = launcher.main(
                ["--project", str(self.project), "--python", "missing.py"]
            )
        self.assertEqual(result, 2)
        self.assertIn("workflow script does not exist", errors.getvalue())
        self.run.assert_not_called()

    def test_python_workflow_uses_the_same_environment_priority(self) -> None:
        workflow = self.project / "workflow.py"
        workflow.touch()
        (self.root / ".env").write_text(
            "SHARED=default\nDEFAULT_ONLY=present\n", encoding="utf-8"
        )
        os.environ["SHARED"] = "process"
        (self.project / ".env").write_text("SHARED=project\n", encoding="utf-8")
        before = dict(os.environ)
        launcher.main(["--project", str(self.project), "--python", str(workflow)])
        environment = self.run.call_args.kwargs["env"]
        self.assertEqual(environment["SHARED"], "project")
        self.assertEqual(environment["DEFAULT_ONLY"], "present")
        self.assertEqual(dict(os.environ), before)

    def test_python_workflow_bootstraps_with_arguments_unchanged(self) -> None:
        workflow = self.project / "工作流.py"
        workflow.touch()
        arguments = [
            "--project",
            str(self.project),
            "--python",
            str(workflow),
            "--",
            "--topic",
            "游戏策划",
        ]
        with patch.object(launcher.sys, "prefix", "unrelated-python"):
            self.assertEqual(launcher.main(arguments), 0)
        self.assertEqual(
            self.run.call_args.args[0], [str(self.python), str(SCRIPT), *arguments]
        )
        self.assertNotIn("cwd", self.run.call_args.kwargs)

    def test_python_workflow_preserves_exit_status(self) -> None:
        workflow = self.project / "workflow.py"
        workflow.touch()
        self.run.return_value = subprocess.CompletedProcess([], 17)
        result = launcher.main(
            ["--project", str(self.project), "--python", str(workflow)]
        )
        self.assertEqual(result, 17)

    def test_launch_errors_are_concise_and_hide_environment_values(self) -> None:
        (self.root / ".env").write_text(
            "PRIVATE_VALUE=private-value\n", encoding="utf-8"
        )
        self.run.side_effect = OSError(5, "Access denied")
        errors = StringIO()
        with redirect_stderr(errors):
            result = launcher.main(["--project", str(self.project)])
        self.assertEqual(result, 1)
        self.assertIn("Access denied", errors.getvalue())
        self.assertNotIn("private-value", errors.getvalue())
        self.assertNotIn("Traceback", errors.getvalue())

    def test_interrupt_has_conventional_exit_status(self) -> None:
        self.run.side_effect = KeyboardInterrupt
        self.assertEqual(launcher.main(["--project", str(self.project)]), 130)


if __name__ == "__main__":
    unittest.main()
