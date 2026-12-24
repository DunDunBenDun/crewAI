"""Run the Windows installer against isolated temporary skill directories."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


INSTALLER = Path(__file__).resolve().parents[1] / "install.ps1"
POWERSHELL = shutil.which("powershell.exe") or shutil.which("pwsh")


def is_junction(path: Path) -> bool:
    try:
        return path.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    except FileNotFoundError:
        return False


@unittest.skipUnless(os.name == "nt" and POWERSHELL, "Windows PowerShell is required")
class InstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.repository = self.directory / "crewAI fork with spaces"
        self.integration = self.repository / "integrations" / "codex"
        self.integration.mkdir(parents=True)
        self.installer = self.integration / "install.ps1"
        shutil.copyfile(INSTALLER, self.installer)
        package = self.repository / "lib" / "crewai"
        package.mkdir(parents=True)
        (package / "pyproject.toml").write_text(
            "[project]\nname='crewai'\n", encoding="utf-8"
        )
        self.skills = self.directory / "Codex skills with spaces"
        self.link = self.skills / "crewai"
        self.environment = dict(os.environ)
        self.environment["CODEX_HOME"] = str(self.directory / "isolated Codex home")
        self.addCleanup(self.remove_junctions)

    def remove_junctions(self) -> None:
        for directory in self.directory.rglob("crewai"):
            if is_junction(directory):
                directory.rmdir()

    def invoke(
        self, *arguments: str, installer: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [
                str(POWERSHELL),
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(installer or self.installer),
                *arguments,
            ],
            cwd=self.directory,
            env=self.environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    def test_installs_junction_from_another_directory(self) -> None:
        result = self.invoke("-SkipDependencies", "-SkillsDirectory", str(self.skills))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(is_junction(self.link))
        self.assertEqual(self.link.resolve(), self.integration.resolve())

    def test_repeated_installation_keeps_the_same_link(self) -> None:
        first = self.invoke("-SkipDependencies", "-SkillsDirectory", str(self.skills))
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = self.invoke("-SkipDependencies", "-SkillsDirectory", str(self.skills))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(self.link.resolve(), self.integration.resolve())

    def test_installs_using_codex_home(self) -> None:
        result = self.invoke("-SkipDependencies")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        link = Path(self.environment["CODEX_HOME"]) / "skills" / "crewai"
        self.assertEqual(link.resolve(), self.integration.resolve())

    def test_existing_directory_is_preserved(self) -> None:
        self.link.mkdir(parents=True)
        preserved = self.link / "existing.txt"
        preserved.write_text("keep", encoding="utf-8")
        result = self.invoke("-SkipDependencies", "-SkillsDirectory", str(self.skills))
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(preserved.read_text(encoding="utf-8"), "keep")
        self.assertFalse(is_junction(self.link))

    def test_existing_different_junction_is_preserved(self) -> None:
        other = self.directory / "different integration"
        other.mkdir()
        self.skills.mkdir()
        junction_script = self.directory / "create junction.ps1"
        junction_script.write_text(
            "param([string]$LinkPath, [string]$TargetPath)\n"
            "$ErrorActionPreference = 'Stop'\n"
            "New-Item -ItemType Junction -Path $LinkPath -Target $TargetPath | Out-Null\n",
            encoding="utf-8",
        )
        create = subprocess.run(  # noqa: S603
            [
                str(POWERSHELL),
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(junction_script),
                "-LinkPath",
                str(self.link),
                "-TargetPath",
                str(other),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(create.returncode, 0, create.stdout + create.stderr)
        self.assertTrue(is_junction(self.link))
        result = self.invoke("-SkipDependencies", "-SkillsDirectory", str(self.skills))
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(self.link.resolve(), other.resolve())

    def test_installer_can_run_through_existing_junction(self) -> None:
        first = self.invoke("-SkipDependencies", "-SkillsDirectory", str(self.skills))
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = self.invoke(
            "-SkipDependencies",
            "-SkillsDirectory",
            str(self.skills),
            installer=self.link / "install.ps1",
        )
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(self.link.resolve(), self.integration.resolve())

    def test_invalid_checkout_does_not_create_link(self) -> None:
        (self.repository / "lib" / "crewai" / "pyproject.toml").unlink()
        result = self.invoke("-SkipDependencies", "-SkillsDirectory", str(self.skills))
        self.assertEqual(result.returncode, 1)
        self.assertIn("complete crewAI fork checkout", result.stderr)
        self.assertFalse(self.link.exists())

    def add_failing_uv(self) -> None:
        commands = self.directory / "commands with spaces"
        commands.mkdir()
        (commands / "uv.cmd").write_text("@exit /b 7\n", encoding="utf-8")
        self.environment["PATH"] = os.pathsep.join(
            [str(commands), self.environment.get("PATH", "")]
        )

    def test_failed_dependencies_do_not_create_skill_link(self) -> None:
        self.add_failing_uv()
        result = self.invoke("-SkillsDirectory", str(self.skills))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Dependency installation failed with exit code 7", result.stderr)
        self.assertFalse(self.link.exists())

    def test_correct_environment_skips_dependency_installation(self) -> None:
        self.add_failing_uv()
        environment = self.repository / ".venv"
        create = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "venv", "--without-pip", str(environment)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(create.returncode, 0, create.stdout + create.stderr)
        import_paths = []
        for package, module in [
            ("crewai", "crewai"),
            ("cli", "crewai_cli"),
            ("crewai-core", "crewai_core"),
            ("crewai-tools", "crewai_tools"),
        ]:
            source = self.repository / "lib" / package / "src"
            module_path = source / module
            module_path.mkdir(parents=True)
            (module_path / "__init__.py").touch()
            import_paths.append(str(source))
        (environment / "Lib" / "site-packages" / "fork.pth").write_text(
            "\n".join(import_paths) + "\n", encoding="utf-8"
        )
        result = self.invoke("-SkillsDirectory", str(self.skills))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("CrewAI environment ready", result.stdout)
        self.assertEqual(self.link.resolve(), self.integration.resolve())


if __name__ == "__main__":
    unittest.main()
