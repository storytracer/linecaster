"""Server environments built by uv: the release a version installs, the resolution date, the commands, one build per
machine."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from linecaster.components.servers import provision
from linecaster.errors import ServerError


def test_a_build_installs_its_release():
    assert provision.release_of("0.30.0") == "0.30.0"
    assert provision.release_of("0.5.20.dev10+g8d62f5fb9c") == "0.5.20"
    with pytest.raises(ServerError):
        provision.release_of("nightly")


def test_the_resolution_is_the_day_after_the_first_upload(monkeypatch):
    body = {"urls": [{"upload_time_iso_8601": "2026-09-22T18:04:11.123456Z"},
                     {"upload_time_iso_8601": "2026-09-22T17:59:00.000000Z"}]}
    monkeypatch.setattr(provision.urllib.request, "urlopen", lambda url, timeout: io.StringIO(json.dumps(body)))
    assert provision.resolved_at("vllm", "0.30.0") == "2026-09-23T00:00:00Z"


def test_the_commands_install_the_release_then_the_preset_s_packages(tmp_path):
    cmds = provision.install_commands("vllm", "0.32.1rc1.dev602+g5d35ce393", [["--no-deps", "https://x/plugin.whl"]],
                                      tmp_path / "e", exclude_newer="2026-10-01T00:00:00Z")
    py = str(tmp_path / "e" / "bin" / "python")
    assert cmds == [["uv", "venv", "-q", "--python", "3.12", str(tmp_path / "e")],
                    ["uv", "pip", "install", "-q", "--python", py, "--exclude-newer", "2026-10-01T00:00:00Z",
                     "vllm==0.32.1"],
                    ["uv", "pip", "install", "-q", "--python", py, "--no-deps", "https://x/plugin.whl"]]


def test_an_environment_is_built_once(monkeypatch, tmp_path):
    monkeypatch.setenv(provision.ENVS_VAR, str(tmp_path))
    monkeypatch.setattr(provision, "resolved_at", lambda package, version: "2026-09-23T00:00:00Z")
    ran = []

    class Done:
        returncode, stdout, stderr = 0, "", ""

    def run(cmd, **kw):
        ran.append(cmd)
        if cmd[1] == "venv":
            Path(cmd[-1]).mkdir(parents=True)
        return Done()

    monkeypatch.setattr(provision.subprocess, "run", run)
    monkeypatch.setattr(provision, "_toolkit", lambda folder, uv, env: str(folder / "cuda"))   # vLLM gets one too
    a = provision.server_env("vllm", "0.30.0")
    assert a.parent == tmp_path and a.name.startswith("vllm-0.30.0-") and len(ran) == 2
    assert json.loads((a / ".ready").read_text())["exclude_newer"] == "2026-09-23T00:00:00Z"
    assert provision.cuda_home(a) == str(a / "cuda")
    assert provision.server_env("vllm", "0.30.0") == a and len(ran) == 2          # ready: nothing runs again
    assert provision.server_env("vllm", "0.30.0", [["fastokens==0.3.2"]]) != a     # other packages, other folder
    own = provision.server_env("vllm", "0.30.0", setup="uv pip install a-plugin")   # a setup script installs into
    assert own != a and provision.server_env("vllm", "0.30.0", setup="uv pip install a-plugin") == own  # its own


def test_a_failed_build_says_why(monkeypatch, tmp_path):
    monkeypatch.setenv(provision.ENVS_VAR, str(tmp_path))
    monkeypatch.setattr(provision, "resolved_at", lambda package, version: "2026-09-23T00:00:00Z")

    class Failed:
        returncode, stdout, stderr = 1, "", "No solution found"

    monkeypatch.setattr(provision.subprocess, "run", lambda cmd, **kw: Failed())
    with pytest.raises(ServerError, match="No solution found"):
        provision.server_env("vllm", "0.30.0")
    with pytest.raises(ServerError, match=r"no server environment for 'tgi' \(vllm\)"):
        provision.server_env("tgi", "1.0")


def test_a_server_finds_its_environment_s_cuda_libraries_after_the_machine_s(tmp_path):
    lib = tmp_path / "lib" / "python3.12" / "site-packages" / "nvidia" / "cu13" / "lib"
    lib.mkdir(parents=True)
    assert provision.library_path(tmp_path) == [str(lib)]
    assert provision.ld_library_path(tmp_path, "/usr/local/cuda-13.0/compat") == f"/usr/local/cuda-13.0/compat:{lib}"
    assert provision.ld_library_path(tmp_path / "none", None) is None


def test_auto_serves_with_the_server_here_only_at_the_preset_s_release(monkeypatch):
    """``--server-env auto``: vLLM's image at linecaster's pin serves a pinned preset; a preset that names another
    release, or a machine without vLLM, gets the preset's image in a container where the machine runs GPU
    containers, else uv's."""
    from linecaster.components.servers import container
    from linecaster.components.servers.serve import VLMServer

    monkeypatch.setattr(container, "usable", lambda docker="docker": False)
    monkeypatch.setattr(provision, "found_release", lambda server, path, python=None: "0.30.0")
    assert VLMServer("dots-mocr", server_env="auto").found_here() == "path"          # the pin: 0.30.0
    assert VLMServer("lightonocr-2-1b", server_env="auto").found_here() == "uv"     # names 0.26.0
    monkeypatch.setattr(provision, "found_release", lambda server, path, python=None: None)
    assert VLMServer("dots-mocr", server_env="auto").found_here() == "uv"           # no vLLM here
    monkeypatch.setattr(container, "usable", lambda docker="docker": True)         # Docker with the NVIDIA runtime
    assert VLMServer("dots-mocr", server_env="auto").found_here() == "docker"
    assert VLMServer("lightonocr-2-1b", server_env="auto").found_here() == "docker"
    assert VLMServer("nemotron-3.5-parse", server_env="auto").found_here() == "uv"  # installs a plugin: not as it is
    monkeypatch.setattr(provision, "found_release", lambda server, path, python=None: "0.30.0")
    assert VLMServer("dots-mocr", server_env="auto").found_here() == "path"          # in the image already
    # a preset whose setup installs into its server never takes the server here, even at its release (a Job's
    # image): the image's own pins may not fit what it installs
    assert VLMServer("nemotron-3.5-parse", server_env="auto").found_here() == "uv"
    monkeypatch.setattr(provision, "found_release", lambda server, path, python=None: "0.34.0")
    assert VLMServer("granite-docling-v2-2b", server_env="auto").found_here() == "uv"   # its server_packages
    assert VLMServer("minicpm-ocr-1.0", server_env="auto").found_here() == "path"    # installs nothing
    monkeypatch.setattr(provision, "found_release", lambda server, path, python=None: "0.35.0")
    assert VLMServer("unlimited-ocr-2", server_env="auto").found_here() == "path"    # its setup only writes a file


def test_a_server_environment_ignores_an_image_s_uv_settings(monkeypatch, tmp_path):
    """An image's UV_OVERRIDE (vLLM's images pin NCCL so) would change what a server environment resolves, and the
    resolve of a setup script that installs into it: neither sees it."""
    from linecaster.components.servers.serve import VLMServer

    env = {"UV_OVERRIDE": "/etc/uv-overrides.txt", "UV_INDEX_STRATEGY": "unsafe-best-match", "HF_HOME": "/h",
           "VIRTUAL_ENV": "/v"}
    assert provision.without_resolution_env(env) == {"HF_HOME": "/h"}
    monkeypatch.setenv("UV_OVERRIDE", "/etc/uv-overrides.txt")
    s = VLMServer("nemotron-3.5-parse", server_env="uv")
    s._env_dir = str(tmp_path)
    for outside in (True, False):
        s.outside_venv = outside
        cmd = s.launch_command()
        assert cmd[0] == "env" and cmd[cmd.index("UV_OVERRIDE") - 1] == "-u"
        first = next(i for i, a in enumerate(cmd) if "=" in a)            # env: every -u before an assignment
        assert "-u" not in cmd[first:]
    p = VLMServer("dots-mocr", server_env="path")                                  # the image's own server: as it was
    assert "UV_OVERRIDE" not in p.launch_command()


def test_a_server_in_a_container_is_the_tasks_own(monkeypatch, tmp_path):
    from linecaster.components.servers import container
    from linecaster.components.servers.serve import FLASHINFER_SAMPLER, VLMServer
    from linecaster.errors import PipelineConfigError

    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setenv("LINECASTER_SERVER_ENVS", str(tmp_path / "servers"))
    monkeypatch.setenv("HF_TOKEN", "a-secret")
    monkeypatch.setenv("MAX_JOBS", "2")
    monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)
    monkeypatch.delenv(FLASHINFER_SAMPLER, raising=False)
    server = VLMServer("lightonocr-2-1b", port=40123, server_env="docker")
    assert server.prepare() is None
    cmd = server.launch_command()
    image = cmd.index("vllm/vllm-openai:v0.26.0")
    assert cmd[:2] == ["docker", "run"] and cmd[image - 2:image] == ["--entrypoint", "vllm"]
    assert cmd[image + 1:] == server.command()[1:]                              # the same server command
    before = cmd[:image]
    assert before[before.index("--name") + 1] == "linecaster-server-40123"
    assert before[before.index("--gpus") + 1] == "all" and "--rm" in before
    assert f"{tmp_path / 'hf'}:/hf" in before and "HF_HOME=/hf" in before
    assert "USER=linecaster" in before and "LOGNAME=linecaster" in before       # a user id the image may not know
    home = tmp_path / "servers" / "containers" / "vllm-vllm-openai-v0.26.0"     # what the server compiles is kept,
    assert f"{home}:/home/linecaster" in before and "HOME=/home/linecaster" in before and home.is_dir()   # per image
    assert "HF_TOKEN" in before and not any("a-secret" in part for part in cmd)   # by name: no value in a command
    assert f"{FLASHINFER_SAMPLER}=0" in before
    assert container.cleanup_command(40123) == ["docker", "rm", "-f", "linecaster-server-40123"]
    assert container.gpus("1, 3") == '"device=1,3"'
    with pytest.raises(PipelineConfigError, match="--server-env uv"):
        VLMServer("nemotron-3.5-parse", server_env="docker").prepare()


def test_the_guard_cleans_up_after_its_command(tmp_path):
    import subprocess
    import sys

    mark = tmp_path / "cleaned"
    subprocess.run([sys.executable, "-m", "linecaster.guard", "--cleanup", json.dumps(["touch", str(mark)]),
                    "--", "true"], stdin=subprocess.PIPE, timeout=60, check=False,
                   start_new_session=True)          # the guard signals its own process group
    assert mark.exists()


def test_found_release_reads_the_server_s_own_version(monkeypatch, tmp_path):
    exe = tmp_path / "vllm"
    exe.write_text("#!/bin/sh\necho 'INFO some log line 1.2.3-not'\necho 0.30.0\n")
    exe.chmod(0o755)
    assert provision.found_release("vllm", str(tmp_path)) == "0.30.0"
    assert provision.found_release("vllm", str(tmp_path / "none")) is None


def test_a_server_environment_does_not_see_the_machines_cudnn(tmp_path, monkeypatch):
    lib = tmp_path / "lib" / "python3.12" / "site-packages" / "nvidia" / "cudnn" / "lib"
    lib.mkdir(parents=True)
    for name in ("libcudnn.so.9", "libcudnn_cnn.so.9"):
        (lib / name).touch()
    machine = {"libcudnn.so.9", "libcudnn_cnn.so.9", "libcudnn_engines_tensor_ir.so.9", "libcudnn.so.8"}
    shield = provision.cudnn_shield(tmp_path, machine)             # the part only the machine has, same major
    assert sorted(p.name for p in Path(shield).iterdir()) == ["libcudnn_engines_tensor_ir.so.9"]
    assert provision.cudnn_shield(tmp_path, {"libcudnn.so.9"}) is None          # nothing to hide
    assert provision.cudnn_shield(tmp_path / "none", machine) is None           # no cuDNN of its own
    monkeypatch.setattr(provision, "machine_cudnn", lambda: machine)
    assert provision.ld_library_path(tmp_path, "/compat").split(":")[:2] == [shield, "/compat"]
