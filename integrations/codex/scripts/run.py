"""Run a CrewAI workflow or native CLI command from a selected project directory."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import os
from pathlib import Path
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[3]


def build_environment(project: Path, env_file: Path) -> dict[str, str]:
    """Load defaults, the process environment, then project-specific values."""
    from dotenv import load_dotenv

    original_environment = dict(os.environ)
    try:
        if env_file.is_file():
            load_dotenv(env_file, override=False, encoding="utf-8-sig")
        project_env = project / ".env"
        if project_env.is_file():
            load_dotenv(project_env, override=True, encoding="utf-8-sig")
        environment = dict(os.environ)
    finally:
        os.environ.clear()
        os.environ.update(original_environment)
    scripts = REPO_ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    environment["PATH"] = os.pathsep.join([str(scripts), environment.get("PATH", "")])
    return environment


def main(argv: Sequence[str] | None = None) -> int:
    """Forward arguments and return the workflow or CLI command's exit status."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project", type=Path, default=Path.cwd(), help="CrewAI project directory"
    )
    parser.add_argument(
        "--env-file", type=Path, help="Default settings file, replacing the fork's .env"
    )
    parser.add_argument(
        "--python",
        dest="workflow",
        type=Path,
        help="Python workflow script, relative to --project or an absolute path",
    )
    parser.add_argument(
        "command_args",
        nargs=argparse.REMAINDER,
        help="Workflow or native CrewAI arguments after --",
    )
    options = parser.parse_args(arguments)
    project = options.project.expanduser().resolve()
    env_file = (options.env_file or REPO_ROOT / ".env").expanduser().resolve()
    scripts = REPO_ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    python = scripts / ("python.exe" if os.name == "nt" else "python")
    workflow = None
    if options.workflow is not None:
        workflow = options.workflow.expanduser()
        if not workflow.is_absolute():
            workflow = project / workflow
        workflow = workflow.resolve()

    if not project.is_dir():
        sys.stderr.write(
            f"CrewAI launcher: project directory does not exist: {project}\n"
        )
        return 2
    if options.env_file is not None and not env_file.is_file():
        sys.stderr.write(f"CrewAI launcher: settings file does not exist: {env_file}\n")
        return 2
    if workflow is not None and not workflow.is_file():
        sys.stderr.write(
            f"CrewAI launcher: workflow script does not exist: {workflow}\n"
        )
        return 2
    if not python.is_file():
        sys.stderr.write(
            f"CrewAI launcher: Python environment is missing at {python}. "
            "Run integrations/codex/install.ps1 first.\n"
        )
        return 2

    try:
        # Bootstrap with the fork's dependencies even when another Python starts us.
        if Path(sys.prefix).resolve() != (REPO_ROOT / ".venv").resolve():
            command = [str(python), str(Path(__file__).resolve()), *arguments]
            return subprocess.run(command, check=False).returncode  # noqa: S603

        command_args = options.command_args
        if command_args[:1] == ["--"]:
            command_args = command_args[1:]
        if workflow is None:
            command = [str(python), "-m", "crewai_cli.cli", *(command_args or ["run"])]
        else:
            command = [str(python), str(workflow), *command_args]
        return subprocess.run(  # noqa: S603
            command, cwd=project, env=build_environment(project, env_file), check=False
        ).returncode
    except (OSError, UnicodeError) as error:
        detail = getattr(error, "strerror", None) or type(error).__name__
        sys.stderr.write(f"CrewAI launcher: unable to start CrewAI ({detail}).\n")
        return 1
    except ImportError:
        sys.stderr.write(
            "CrewAI launcher: dependencies are missing. "
            "Run integrations/codex/install.ps1 first.\n"
        )
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
