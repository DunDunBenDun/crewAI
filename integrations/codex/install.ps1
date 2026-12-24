[CmdletBinding()]
param(
    [switch]$SkipDependencies,
    [string]$SkillsDirectory
)

$ErrorActionPreference = 'Stop'

function Get-CrewAIAbsolutePath([string]$Path) {
    return $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
}

function Test-CrewAIEnvironment([string]$PythonPath, [string]$RepositoryPath) {
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        return $false
    }
    $check = @'
from pathlib import Path
import sys
import crewai, crewai_cli, crewai_core, crewai_tools
root = Path(sys.argv[1]).resolve() / "lib"
modules = [(crewai, "crewai"), (crewai_cli, "cli"), (crewai_core, "crewai-core"), (crewai_tools, "crewai-tools")]
valid = all(Path(module.__file__).resolve().is_relative_to(root / name / "src") for module, name in modules)
raise SystemExit(0 if valid else 1)
'@
    try {
        $check | & $PythonPath -I - $RepositoryPath 2>$null | Out-Null
        return $LASTEXITCODE -eq 0
    }
    catch {
        return $false
    }
}

try {
    $integrationItem = Get-Item -LiteralPath $PSScriptRoot -Force
    $integrationPath = $integrationItem.FullName
    if ($integrationItem.LinkType) {
        $integrationPath = Get-CrewAIAbsolutePath ([string]$integrationItem.Target)
    }
    $repositoryPath = Get-CrewAIAbsolutePath (Join-Path $integrationPath '..\..')
    if (-not (Test-Path -LiteralPath (Join-Path $repositoryPath 'lib\crewai\pyproject.toml') -PathType Leaf)) {
        throw 'Run the installer from a complete crewAI fork checkout.'
    }

    if (-not $SkillsDirectory) {
        $codexDirectory = $env:CODEX_HOME
        if (-not $codexDirectory) {
            $codexDirectory = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.codex'
        }
        $SkillsDirectory = Join-Path $codexDirectory 'skills'
    }
    $skillsPath = Get-CrewAIAbsolutePath $SkillsDirectory
    $linkPath = Get-CrewAIAbsolutePath (Join-Path $skillsPath 'crewai')
    if ([IO.Path]::GetDirectoryName($linkPath).TrimEnd('\') -ne $skillsPath.TrimEnd('\')) {
        throw 'The crewai skill path must be directly inside the selected skills directory.'
    }
    if ($linkPath.TrimEnd('\') -eq $integrationPath.TrimEnd('\')) {
        throw 'The skills directory must differ from the integration source directory.'
    }

    $existingLink = Get-Item -LiteralPath $linkPath -Force -ErrorAction SilentlyContinue
    $alreadyLinked = $false
    if ($null -ne $existingLink) {
        if ($existingLink.LinkType -eq 'Junction') {
            $existingTarget = Get-CrewAIAbsolutePath ([string]$existingLink.Target)
            $alreadyLinked = $existingTarget.TrimEnd('\') -eq $integrationPath.TrimEnd('\')
        }
        if (-not $alreadyLinked) {
            throw "The skill path already exists and points elsewhere: $linkPath. Move it before installing this fork."
        }
    }

    if (-not $SkipDependencies) {
        $pythonPath = Join-Path $repositoryPath '.venv\Scripts\python.exe'
        if (-not (Test-CrewAIEnvironment $pythonPath $repositoryPath)) {
            $uvCommand = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            $uvPath = if ($uvCommand) { $uvCommand.Source } else { $null }
            if (-not $uvPath) {
                $localUv = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.local\bin\uv.exe'
                if (Test-Path -LiteralPath $localUv -PathType Leaf) {
                    $uvPath = $localUv
                }
            }
            if (-not $uvPath) {
                throw 'uv was not found. Install uv from https://docs.astral.sh/uv/getting-started/installation/ and run this installer again.'
            }

            $previousEnvironment = $env:UV_PROJECT_ENVIRONMENT
            try {
                $env:UV_PROJECT_ENVIRONMENT = Join-Path $repositoryPath '.venv'
                & $uvPath sync --project $repositoryPath --package crewai --extra tools --no-dev --frozen --inexact
                if ($LASTEXITCODE -ne 0) {
                    throw "Dependency installation failed with exit code $LASTEXITCODE."
                }
            }
            finally {
                if ($null -eq $previousEnvironment) {
                    Remove-Item Env:\UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue
                }
                else {
                    $env:UV_PROJECT_ENVIRONMENT = $previousEnvironment
                }
            }
            if (-not (Test-CrewAIEnvironment $pythonPath $repositoryPath)) {
                throw 'The fork environment could not be verified. Check the dependency installation output.'
            }
        }
        Write-Output "CrewAI environment ready at $(Join-Path $repositoryPath '.venv')"
    }

    if (-not $alreadyLinked) {
        New-Item -ItemType Directory -Path $skillsPath -Force | Out-Null
        New-Item -ItemType Junction -Path $linkPath -Target $integrationPath | Out-Null
    }
    Write-Output "Codex skill ready at $linkPath"
    Write-Output "Source directory is $integrationPath"
    Write-Output 'Open a new Codex conversation to load the skill.'
}
catch {
    [Console]::Error.WriteLine("CrewAI setup failed. $($_.Exception.Message)")
    exit 1
}
