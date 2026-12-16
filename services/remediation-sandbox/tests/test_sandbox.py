"""Sandbox runner isolation: temp dir, scrubbed env, timeout, output cap, network guard."""

from __future__ import annotations

import os
import sys

import pytest

from tracewarden_sandbox.sandbox.runner import (
    AllowNetwork,
    ContainerSandbox,
    DenyNetwork,
    SandboxRunner,
    SandboxSpec,
    SandboxViolation,
    SubprocessSandbox,
    scrubbed_env,
)

PY = sys.executable


def test_subprocess_sandbox_is_a_runner():
    assert isinstance(SubprocessSandbox(), SandboxRunner)


def test_runs_in_temp_dir_not_cwd():
    result = SubprocessSandbox().run(SandboxSpec(command=(PY, "-c", "import os;print(os.getcwd())")), DenyNetwork())
    assert result.exit_code == 0
    out = result.stdout.decode().strip()
    assert "tracewarden-sandbox-" in out
    assert out != os.getcwd()


def test_environment_is_scrubbed():
    os.environ["TRACEWARDEN_SECRET_TOKEN"] = "should-not-leak"
    try:
        result = SubprocessSandbox().run(
            SandboxSpec(command=(PY, "-c", "import os;print(os.environ.get('TRACEWARDEN_SECRET_TOKEN','<absent>'))")),
            DenyNetwork(),
        )
    finally:
        del os.environ["TRACEWARDEN_SECRET_TOKEN"]
    assert result.stdout.decode().strip() == "<absent>"


def test_explicit_env_is_passed_through():
    result = SubprocessSandbox().run(
        SandboxSpec(command=(PY, "-c", "import os;print(os.environ['MODE'])"), env={"MODE": "sandbox"}),
        DenyNetwork(),
    )
    assert result.stdout.decode().strip() == "sandbox"


def test_wall_clock_timeout():
    result = SubprocessSandbox().run(
        SandboxSpec(command=(PY, "-c", "import time;time.sleep(5)"), timeout_s=0.5), DenyNetwork()
    )
    assert result.timed_out
    assert result.exit_code == -1


def test_output_size_cap():
    result = SubprocessSandbox().run(
        SandboxSpec(command=(PY, "-c", "print('x'*10000)"), max_output_bytes=100), DenyNetwork()
    )
    assert result.truncated
    assert len(result.stdout) == 100


def test_network_guard_is_recorded():
    assert SubprocessSandbox().run(SandboxSpec(command=(PY, "-c", "pass")), DenyNetwork()).network_allowed is False
    assert SubprocessSandbox().run(SandboxSpec(command=(PY, "-c", "pass")), AllowNetwork()).network_allowed is True


def test_file_escape_is_refused():
    with pytest.raises(SandboxViolation):
        SubprocessSandbox().run(
            SandboxSpec(command=(PY, "-c", "pass"), files={"../escape.txt": b"x"}), DenyNetwork()
        )


def test_files_are_placed_in_sandbox():
    result = SubprocessSandbox().run(
        SandboxSpec(command=(PY, "-c", "print(open('input.txt').read())"), files={"input.txt": b"hello"}),
        DenyNetwork(),
    )
    assert result.stdout.decode().strip() == "hello"


def test_empty_command_is_refused():
    with pytest.raises(SandboxViolation):
        SubprocessSandbox().run(SandboxSpec(command=()), DenyNetwork())


def test_container_sandbox_requires_docker():
    sandbox = ContainerSandbox()
    if sandbox.available():
        pytest.skip("docker present; exercised by test_container_sandbox_runs_isolated")
    with pytest.raises(NotImplementedError, match="requires Docker"):
        sandbox.run(SandboxSpec(command=(PY, "-c", "pass")), DenyNetwork())


def test_container_sandbox_runs_isolated():
    sandbox = ContainerSandbox()
    if not sandbox.available():
        pytest.skip("docker unavailable")
    result = sandbox.run(
        SandboxSpec(
            command=("python3", "-c", "print(open('input.txt').read())"),
            files={"input.txt": b"from-container"},
            timeout_s=60,
        ),
        DenyNetwork(),
    )
    assert result.exit_code == 0, result.stderr.decode()
    assert result.stdout.decode().strip() == "from-container"
    assert result.network_allowed is False
    assert result.timed_out is False


def test_scrubbed_env_keeps_allowlisted_keys_only():
    os.environ["PATH"] = os.environ.get("PATH", "")
    env = scrubbed_env({"EXTRA": "1"})
    assert "EXTRA" in env
    assert "TRACEWARDEN_SECRET_TOKEN" not in env
