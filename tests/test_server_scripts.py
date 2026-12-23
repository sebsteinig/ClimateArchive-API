"""Run the server scripts with stand-ins for docker, sudo, curl and sleep."""
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def run_script(tmp_path):
    calls = tmp_path / "calls.log"
    calls.touch()
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()

    def add_command(name, body):
        path = fake_bin / name
        path.write_text(f"#!/bin/bash\n{body}\n")
        path.chmod(0o755)

    def run(script, *args, http_status="200", pull_works=True):
        pull_status = 0 if pull_works else 1
        add_command("docker", f'echo "docker $*" >> "{calls}"\n[ "$1" != pull ] || exit {pull_status}')
        add_command("sudo", '"$@"')
        add_command("sleep", "exit 0")
        add_command("curl", f"printf {http_status}")
        result = subprocess.run(
            ["bash", str(ROOT / script), *args],
            cwd=tmp_path,
            env={
                "PATH": f"{fake_bin}:{os.environ['PATH']}",
                "HOME": str(tmp_path),
                "LOG_FILE": str(tmp_path / "monitor.log"),
            },
            capture_output=True,
            text=True,
        )
        return result, calls.read_text().splitlines()

    return run


def docker_run_command(calls):
    return next(call for call in calls if call.startswith("docker run"))


def test_deploy_publishes_the_api_on_localhost_only(run_script):
    _, calls = run_script("deploy_api.sh", "abc1234")

    assert "-p 127.0.0.1:4000:4000 " in docker_run_command(calls)


def test_deploy_cannot_change_the_data_or_replace_the_health_check(run_script):
    command = docker_run_command(run_script("deploy_api.sh", "abc1234")[1])

    assert "-v /home/ubuntu/model_data:/data:ro " in command
    # each image brings a health check that works with the programs it contains
    assert "--health" not in command


def test_deploy_starts_the_requested_image_version(run_script):
    _, calls = run_script("deploy_api.sh", "abc1234")

    assert docker_run_command(calls).endswith("sebsteinig/climatearchive-api:abc1234")


def test_deploy_without_a_version_changes_nothing(run_script):
    result, calls = run_script("deploy_api.sh")

    assert result.returncode != 0
    assert calls == []


def test_deploy_keeps_the_running_api_if_the_version_cannot_be_pulled(run_script):
    result, calls = run_script("deploy_api.sh", "typo", pull_works=False)

    assert result.returncode != 0
    assert calls == ["docker pull sebsteinig/climatearchive-api:typo"]


def test_monitor_leaves_a_healthy_api_alone(run_script):
    _, calls = run_script("monitor_api_health.sh", http_status="200")

    assert calls == []


def test_monitor_restarts_a_failing_api_without_changing_its_version(run_script):
    _, calls = run_script("monitor_api_health.sh", http_status="503")

    assert calls == ["docker restart climate-archive-api"]
