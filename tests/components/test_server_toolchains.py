"""A preset's server and the toolchains the preset requires: decided before the server is built or started, applied
first on the server's paths where they apply, refused with the install command where they apply and are missing,
left out (and said so) where they do not apply or the server runs in a container; and named in the run record."""
from __future__ import annotations

import os

import pytest

from linecaster.catalog import toolchains
from linecaster.catalog.registry import catalog
from linecaster.catalog.toolchains import ToolchainError
from linecaster.components.servers import provision, serve
from linecaster.components.servers.serve import VLMServer

PRESET, TOOLCHAIN = "granite-docling-v2-2b", "cuda-compat-13.2"


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """An empty cache and a machine whose NVIDIA driver is older than the toolchain (CUDA 13.0) and takes it."""
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    answers = {"own": {"init": 0, "version": (13, 0)}, "with": {"init": 0, "version": (13, 2)}}
    monkeypatch.setattr(toolchains, "cuda_driver",
                        lambda library="libcuda.so.1", env=None: answers["own" if env is None else "with"])
    monkeypatch.setattr(serve, "check_default_branch", lambda *a, **k: None)
    return answers


def _installed(monkeypatch, tmp_path):
    """The toolchain as if it were installed: its library folder."""
    lib = tmp_path / "toolchain" / "compat"
    lib.mkdir(parents=True)
    monkeypatch.setattr(toolchains, "require", lambda ids: None)
    monkeypatch.setattr(toolchains, "environment", lambda toolchain, base=None: {
        "LD_LIBRARY_PATH": os.pathsep.join([str(lib), *filter(None, [(base or {}).get("LD_LIBRARY_PATH")])])})
    return str(lib)


def test_the_preset_requires_the_toolchain_and_its_adapter_says_so():
    server = VLMServer(PRESET, server_env="uv")
    assert server.spec.requires == (TOOLCHAIN,) and server.toolchains == []
    assert VLMServer("lightonocr-2-1b", server_env="uv").spec.requires == ()


def test_a_run_stops_before_the_server_is_built_where_the_toolchain_applies_and_is_missing(machine, monkeypatch):
    built = []
    monkeypatch.setattr(provision, "server_env", lambda *a, **k: built.append(a))
    server = VLMServer(PRESET, server_env="uv")
    with pytest.raises(ToolchainError) as raised:
        server.prepare()
    assert f"install with: linecaster toolchains install {TOOLCHAIN}" in str(raised.value)
    assert "it is not installed here" in str(raised.value) and not built


def test_the_server_gets_the_toolchain_s_libraries_first_where_it_applies(machine, monkeypatch, tmp_path):
    lib = _installed(monkeypatch, tmp_path)
    env_dir = tmp_path / "env"
    (env_dir / "bin").mkdir(parents=True)
    monkeypatch.setattr(provision, "server_env", lambda *a, **k: env_dir)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/machine/lib")
    server = VLMServer(PRESET, port=40123, server_env="uv")
    server.prepare()
    assert [(t["id"], t["applied"]) for t in server.toolchains] == [(TOOLCHAIN, True)]
    assert "below 13.2; with the toolchain CUDA 13.2 initializes" in server.toolchains[0]["reason"]
    command = server.launch_command()
    paths = next(x for x in command if x.startswith("LD_LIBRARY_PATH=")).split("=", 1)[1].split(os.pathsep)
    assert paths.index(lib) < paths.index("/opt/machine/lib") and paths.count(lib) == 1
    assert not any(x.startswith("PATH=") and lib in x for x in command)      # it has no programs
    # on PATH instead of built by uv: the same libraries, first
    here = VLMServer(PRESET, port=40123, server_env="path")
    here.prepare = lambda: None
    here._toolchain_env = server._toolchain_env
    assert f"LD_LIBRARY_PATH={lib}{os.pathsep}/opt/machine/lib" in here.launch_command()


@pytest.mark.parametrize(("own", "reason"), [
    ({"init": 0, "version": (13, 2)}, "not below 13.2"), (None, "no NVIDIA driver")])
def test_on_a_newer_driver_the_server_starts_as_if_nothing_were_required(machine, monkeypatch, tmp_path, own, reason):
    machine["own"] = own
    env_dir = tmp_path / "env"
    (env_dir / "bin").mkdir(parents=True)
    monkeypatch.setattr(provision, "server_env", lambda *a, **k: env_dir)
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    server = VLMServer(PRESET, port=40123, server_env="uv")
    server.prepare()                                                    # the toolchain is not installed: no matter
    assert [(t["id"], t["applied"]) for t in server.toolchains] == [(TOOLCHAIN, False)]
    assert reason in server.toolchains[0]["reason"] and server._toolchain_env == {}
    command = server.launch_command()                                   # no library path is set for it
    assert not any(x.startswith("LD_LIBRARY_PATH=") for x in command) and "cuda-compat" not in " ".join(command)


def test_a_server_in_a_container_gets_none_and_the_decision_says_so(machine):
    env, records = provision.use_toolchains([TOOLCHAIN], "vllm for a model", container=True)
    assert env == {} and records == [{"id": TOOLCHAIN, "applied": False,
                                      "reason": "the server runs in its image, with the image's own libraries"}]
    assert provision.use_toolchains([], "vllm for a model") == ({}, [])


def test_the_toolchains_folders_go_before_the_current_ones():
    env = {"LD_LIBRARY_PATH": "/t/lib"}
    assert provision.with_toolchains(env, "LD_LIBRARY_PATH", "/a:/t/lib:/b") == "/t/lib:/a:/b"
    assert provision.with_toolchains(env, "LD_LIBRARY_PATH", None) == "/t/lib"
    assert provision.with_toolchains(env, "PATH", "/usr/bin") == "/usr/bin"          # nothing of its own: untouched
    assert provision.with_toolchains({}, "LD_LIBRARY_PATH", None) is None


def test_the_run_record_names_the_toolchain_and_whether_it_applies_where_the_run_was_launched(machine):
    from linecaster.execution.provenance import catalog_entries
    from linecaster.execution.record import CatalogEntry

    pipeline = [{"components": [{"name": "PageRecognizer", "params": {"preset": PRESET}}]}]
    used = {(e["kind"], e["id"]): e for e in catalog_entries(pipeline)}
    entry = used[("toolchain", TOOLCHAIN)]
    assert entry["sha256"] == catalog().toolchain(TOOLCHAIN).sha256 and entry["settings"]["applies"]
    assert "applied" not in entry and "not installed" in entry["reason"]             # it applies here and is missing
    CatalogEntry.model_validate(entry)
    assert used[("preset", PRESET)]["settings"]["requires"] == [{"id": TOOLCHAIN, "sha256": entry["sha256"]}]
    machine["own"] = {"init": 0, "version": (13, 5)}
    entry = {(e["kind"], e["id"]): e for e in catalog_entries(pipeline)}[("toolchain", TOOLCHAIN)]
    assert entry["applied"] is False and "not below 13.2" in entry["reason"]
    assert CatalogEntry.model_validate(entry).applied is False
    assert not [e for e in catalog_entries([{"components": [{"params": {"preset": "lightonocr-2-1b"}}]}])
                if e["kind"] == "toolchain"]
