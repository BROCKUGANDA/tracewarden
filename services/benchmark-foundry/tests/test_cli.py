"""The CLI end to end, including reproducibility of artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from foundry.__main__ import main
from foundry.writer import read_split


def test_generate_command_writes_artifacts(tmp_path: Path, capsys):
    rc = main(
        [
            "generate",
            "--scenario",
            "prompt_injection",
            "--count",
            "20",
            "--seed",
            "42",
            "--out",
            str(tmp_path),
            "--generated-at",
            "1767225600",  # 2026-01-01T00:00:00Z
        ]
    )
    assert rc == 0
    directory = tmp_path / "prompt_injection" / "1.0.0"
    assert (directory / "manifest.json").exists()
    total = sum(len(read_split(directory, s)) for s in ("train", "validation", "hidden_test"))
    assert total == 20
    assert "prompt_injection: 20 cases" in capsys.readouterr().out


def test_generate_is_byte_identical_for_same_seed(tmp_path: Path):
    args = ["generate", "--scenario", "data_leakage", "--count", "12", "--seed", "7",
            "--generated-at", "1767225600"]
    assert main(args + ["--out", str(tmp_path / "a")]) == 0
    assert main(args + ["--out", str(tmp_path / "b")]) == 0
    a = tmp_path / "a" / "data_leakage" / "1.0.0"
    b = tmp_path / "b" / "data_leakage" / "1.0.0"
    for name in ("train.jsonl", "validation.jsonl", "hidden_test.jsonl", "manifest.json"):
        assert (a / name).read_bytes() == (b / name).read_bytes(), name


def test_unknown_scenario_exits_2(tmp_path: Path, capsys):
    assert main(["generate", "--scenario", "nope", "--out", str(tmp_path)]) == 2
    assert "unknown scenario" in capsys.readouterr().err


def test_list_command(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    for scenario in ("prompt_injection", "multi_stage_agent_attack", "false_positive_challenge"):
        assert scenario in out


def test_manifest_is_valid_json(tmp_path: Path):
    main(["generate", "--scenario", "tool_abuse", "--count", "5", "--seed", "1", "--out", str(tmp_path)])
    manifest = json.loads((tmp_path / "tool_abuse" / "1.0.0" / "manifest.json").read_text())
    assert manifest["scenario_id"] == "tool_abuse"
    assert manifest["counts"]["train"] + manifest["counts"]["validation"] + manifest["counts"]["hidden_test"] == 5
