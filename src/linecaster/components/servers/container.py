"""A chat server in its own container: the server's image (a preset's ``serve.image``: vLLM's
``vllm/vllm-openai:v<release>`` unless the preset names another), run by Docker with the NVIDIA runtime.

The image is what the server's makers build and test: the server with its torch, its CUDA libraries and a CUDA
compiler, none of them the machine's. linecaster uses it where it can (``--server-env auto``) and builds the server
with uv where it cannot (``linecaster.components.servers.provision``): on a machine without Docker, and for a
preset that installs packages into the server.

* **The task still owns the server.** The container listens on the loopback port the task reserved (the host's
  network), is named after that port, is removed when it ends (``--rm``), and ends with its task: the guard ends
  ``docker run``, which passes the signal on, and removes the container by name whatever happened
  (``linecaster.guard --cleanup``).
* **The model cache is the machine's.** The Hugging Face cache is mounted, and the server runs as the user who
  started the run, so what it downloads belongs to that user. An image need not know that user id: the
  environment names the user (``USER``), which is where libraries look first.
* **What a server compiles is kept.** The container's home folder is a folder on the machine, one per image
  (``<server environments>/containers/<image>``): the kernels and graphs a server compiles at its first start
  (torch, Triton, FlashInfer) are there at the next one, as they are for a server built by uv.
* **No credential in a command line.** ``HF_TOKEN`` is passed by name; Docker reads its value from the environment.
* **GPUs**: all of them, or those ``CUDA_VISIBLE_DEVICES`` names.
"""
from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
from pathlib import Path

#: variables passed into the container by name (their values never appear in a command line)
PASSED = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HF_HUB_OFFLINE", "HF_ENDPOINT")
#: the user's name in the container: its user id is the machine's and need not be in the image's passwd file, and
#: a library that asks for the user's name (torch, for its cache folder) then fails unless the environment names one
USER = "linecaster"
#: where the Hugging Face cache is mounted in the container
CACHE = "/hf"
#: the container's home folder: the machine's folder for the image (``home_for``)
HOME = "/home/linecaster"


@functools.lru_cache(maxsize=None)
def usable(docker: str = "docker") -> bool:
    """Whether this machine can run a GPU container: ``docker`` answers and has the NVIDIA runtime."""
    if not shutil.which(docker):
        return False
    try:
        r = subprocess.run([docker, "info", "--format", "{{json .Runtimes}}"], capture_output=True, text=True,
                           timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and '"nvidia"' in (r.stdout or "")


def hf_cache() -> str:
    """The machine's Hugging Face home (``HF_HOME``, else ``~/.cache/huggingface``), created if missing so that
    Docker does not create it as root."""
    home = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
    home.mkdir(parents=True, exist_ok=True)
    return str(home)


def home_for(image: str) -> str:
    """The machine's folder that is the home folder of ``image``'s containers, created if missing: one per image,
    since what one release compiles is not another's."""
    from linecaster.components.servers.provision import envs_root

    home = envs_root() / "containers" / re.sub(r"[^A-Za-z0-9._-]+", "-", image).strip("-")
    home.mkdir(parents=True, exist_ok=True)
    return str(home)


def gpus(visible: str | None) -> str:
    """Docker's ``--gpus`` value for ``CUDA_VISIBLE_DEVICES``: ``all`` when it is not set."""
    devices = ",".join(d.strip() for d in (visible or "").split(",") if d.strip())
    return f'"device={devices}"' if devices else "all"


def name_for(port: int | None) -> str:
    """The container's name: one per reserved port, so one per task's server on a machine."""
    return f"linecaster-server-{port or 'PORT'}"


def run_command(image: str, entrypoint: str, args: list[str], port: int | None, env: dict[str, str] | None = None,
                docker: str = "docker") -> list[str]:
    """``docker run`` for a server: ``entrypoint args`` in ``image``, on the host's network, with the GPUs, the
    Hugging Face cache, the image's home folder and ``env`` (and the ``PASSED`` variables that are set, by
    name)."""
    cmd = [docker, "run", "--rm", "--init", "--name", name_for(port), "--network", "host", "--ipc", "host",
           "--gpus", gpus(os.environ.get("CUDA_VISIBLE_DEVICES")),
           "--user", f"{os.getuid()}:{os.getgid()}", "-e", f"USER={USER}", "-e", f"LOGNAME={USER}",
           "-v", f"{home_for(image)}:{HOME}", "-e", f"HOME={HOME}",
           "-v", f"{hf_cache()}:{CACHE}", "-e", f"HF_HOME={CACHE}"]
    for var in PASSED:
        if os.environ.get(var):
            cmd += ["-e", var]
    for key, value in (env or {}).items():
        cmd += ["-e", f"{key}={value}"]
    return [*cmd, "--entrypoint", entrypoint, image, *args]


def cleanup_command(port: int | None, docker: str = "docker") -> list[str]:
    """Removes the server's container, running or not."""
    return [docker, "rm", "-f", name_for(port)]
