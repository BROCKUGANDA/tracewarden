"""Sandbox isolation: the only place in this service where anything is
executed.

Rules enforced here, never in the operator's environment:

- work happens in a fresh temporary directory that is deleted afterwards;
- the environment is scrubbed to an explicit allow-list;
- wall-clock time and output size are bounded;
- network egress is denied by an injected guard unless the operator opts in.

Nothing in this module ever runs a *trace's* content as a command. Trace
replay (see ``replay``) is pure simulation; the runner exists for
operator-supplied, trusted helper programs only.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

#: Environment variables kept from the parent process (nothing else leaks in).
ENV_ALLOWLIST = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "HOME", "USERPROFILE")


class SandboxViolation(RuntimeError):
    """Raised when a job would break isolation guarantees."""


class NetworkGuard(Protocol):
    """Decides whether network access is permitted for a run.

    The subprocess runner cannot revoke a real socket from inside a child on
    every platform, so the guard is the *policy* seam: it is consulted before
    launch, recorded in the result, and a container runner is expected to
    enforce it (``--network none``). The default denies.
    """

    def allow_network(self) -> bool: ...


@dataclass(frozen=True)
class DenyNetwork:
    def allow_network(self) -> bool:
        return False


@dataclass(frozen=True)
class AllowNetwork:
    """Explicit opt-in; only for trusted helper programs, never trace content."""

    def allow_network(self) -> bool:
        return True


@dataclass(frozen=True)
class SandboxSpec:
    command: tuple[str, ...]
    stdin: bytes = b""
    timeout_s: float = 30.0
    max_output_bytes: int = 1_000_000
    env: dict[str, str] = field(default_factory=dict)
    #: Files copied into the sandbox dir before the run (relative name -> content).
    files: dict[str, bytes] = field(default_factory=dict)


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    stdout: bytes
    stderr: bytes
    duration_ms: int
    truncated: bool
    timed_out: bool
    network_allowed: bool
    sandbox_dir: str


@runtime_checkable
class SandboxRunner(Protocol):
    name: str

    def run(self, spec: SandboxSpec, guard: NetworkGuard) -> SandboxResult: ...


def scrubbed_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Parent environment reduced to the allow-list, plus explicit extras."""
    env = {key: os.environ[key] for key in ENV_ALLOWLIST if key in os.environ}
    if extra:
        env.update(extra)
    return env


class SubprocessSandbox:
    """Runs a trusted helper in a restricted temp dir with a scrubbed env."""

    name = "subprocess"

    def run(self, spec: SandboxSpec, guard: NetworkGuard) -> SandboxResult:
        if not spec.command:
            raise SandboxViolation("empty command")
        network_allowed = guard.allow_network()
        workdir = Path(tempfile.mkdtemp(prefix="tracewarden-sandbox-"))
        try:
            for name, content in spec.files.items():
                target = (workdir / name).resolve()
                if workdir.resolve() not in target.parents:
                    raise SandboxViolation(f"file {name!r} escapes the sandbox directory")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            started = time.monotonic()
            try:
                completed = subprocess.run(
                    list(spec.command),
                    input=spec.stdin,
                    cwd=workdir,
                    env=scrubbed_env(spec.env),
                    capture_output=True,
                    timeout=spec.timeout_s,
                    check=False,
                    shell=False,
                )
                exit_code, stdout, stderr, timed_out = completed.returncode, completed.stdout, completed.stderr, False
            except subprocess.TimeoutExpired as expired:
                exit_code = -1
                stdout = expired.stdout or b""
                stderr = expired.stderr or b""
                timed_out = True
            duration_ms = int((time.monotonic() - started) * 1000)

            truncated = len(stdout) > spec.max_output_bytes
            if truncated:
                stdout = stdout[: spec.max_output_bytes]
            truncated = truncated or len(stderr) > spec.max_output_bytes
            stderr = stderr[: spec.max_output_bytes]
            return SandboxResult(
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr,
                duration_ms=duration_ms,
                truncated=truncated,
                timed_out=timed_out,
                network_allowed=network_allowed,
                sandbox_dir=str(workdir),
            )
        finally:
            shutil.rmtree(workdir, ignore_errors=True)


class ContainerSandbox:
    """Docker-isolated runner: the workdir is bind-mounted at ``/work``.

    Enforced limits: ``--network none`` unless the guard explicitly allows
    network, memory/CPU/PID ceilings, in-container ``timeout`` (with the
    host-side subprocess timeout as a backstop), read-only root filesystem
    over the image layer (the bind-mounted workdir stays writable), and
    only ``spec.env`` passed through — no parent environment leaks in.
    Fails loudly (``NotImplementedError``) when Docker is unavailable
    rather than silently falling back to weaker isolation.
    """

    name = "container"

    #: Hard resource ceilings for every container run.
    MEMORY = "256m"
    CPUS = "1"
    PIDS_LIMIT = "128"

    def __init__(self, image: str = "python:3.13-slim") -> None:
        self.image = image

    def available(self) -> bool:
        if shutil.which("docker") is None:
            return False
        try:
            completed = subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                capture_output=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return completed.returncode == 0

    def run(self, spec: SandboxSpec, guard: NetworkGuard) -> SandboxResult:
        if not spec.command:
            raise SandboxViolation("empty command")
        if shutil.which("docker") is None:
            raise NotImplementedError(
                "ContainerSandbox requires Docker; no `docker` executable is available. "
                "Use SubprocessSandbox for trusted helper programs, or install Docker."
            )
        network_allowed = guard.allow_network()
        workdir = Path(tempfile.mkdtemp(prefix="tracewarden-sandbox-"))
        try:
            for name, content in spec.files.items():
                target = (workdir / name).resolve()
                if workdir.resolve() not in target.parents:
                    raise SandboxViolation(f"file {name!r} escapes the sandbox directory")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            docker_cmd = [
                "docker",
                "run",
                "--rm",
                "-i",
                "--network",
                "bridge" if network_allowed else "none",
                "--memory",
                self.MEMORY,
                "--cpus",
                self.CPUS,
                "--pids-limit",
                self.PIDS_LIMIT,
                "--read-only",
                "-v",
                f"{workdir}:/work",
                "-w",
                "/work",
                self.image,
                "timeout",
                "-k",
                "5s",
                f"{spec.timeout_s + 1}s",
                *spec.command,
            ]
            for key, value in spec.env.items():
                docker_cmd[2:2] = ["-e", f"{key}={value}"]
            started = time.monotonic()
            try:
                completed = subprocess.run(
                    docker_cmd,
                    input=spec.stdin,
                    capture_output=True,
                    timeout=spec.timeout_s + 20,
                    check=False,
                    shell=False,
                )
                exit_code, stdout, stderr, timed_out = (
                    completed.returncode,
                    completed.stdout,
                    completed.stderr,
                    False,
                )
            except subprocess.TimeoutExpired as expired:
                exit_code = -1
                stdout = expired.stdout or b""
                stderr = expired.stderr or b""
                timed_out = True
            duration_ms = int((time.monotonic() - started) * 1000)
            truncated = len(stdout) > spec.max_output_bytes
            if truncated:
                stdout = stdout[: spec.max_output_bytes]
            truncated = truncated or len(stderr) > spec.max_output_bytes
            stderr = stderr[: spec.max_output_bytes]
            return SandboxResult(
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr,
                duration_ms=duration_ms,
                truncated=truncated,
                timed_out=timed_out,
                network_allowed=network_allowed,
                sandbox_dir=str(workdir),
            )
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
