"""A task's servers and the components that ask them: when a task starts, each of its server components reserves
a port of its own, every served component without an address is pointed to the server that hosts its model, and
an engine server is told where the service of its preset is (the vLLM an engine package attaches to).

A run then never names a port: two runs on one machine, or several tasks of one run, each talk to their own
servers. A backend built with an address (``--endpoint``, a server that runs already) keeps it.
"""
from __future__ import annotations

from linecaster.errors import PipelineConfigError


def _components(pipeline: list):
    """The components of an executor's steps: the steps themselves and what their wrappers hold."""
    seen = set()
    for step in pipeline:
        for c in (step, getattr(step, "component", None)):
            if c is not None and id(c) not in seen:
                seen.add(id(c))
                yield c


def point_to_servers(pipeline: list) -> list:
    """Reserves a port for every server component of a task's ``pipeline`` (``reserve()``: ``EngineServer``,
    ``VLMServer``) and gives every ``Served`` or ``Chat`` backend without an endpoint the address of its server:
    ``linecaster serve`` by the model's name, the vision-language model's server for ``Chat``. A backend whose model
    no server of the task hosts is a ``PipelineConfigError``. A ``VendorServer`` that starts vLLM for an engine
    package reserves a free port too when an engine server of the task hosts its preset, and that server is told
    the address (``EngineServer.attach``: the engine's ``endpoint``); otherwise it keeps the port the engines look
    at. Returns ``pipeline``, changed in place: each task calls it before its components warm up."""
    from linecaster.backends import Chat, Served

    components = list(_components(pipeline))
    hosts: dict[str, str] = {}
    services: dict[str, str] = {}
    chat = None
    servers = [c for c in components if getattr(c, "kind", None) == "server" and getattr(c, "reserve", None)]
    engine_servers = [c for c in servers if hasattr(c, "models")]
    #: the presets whose engine a server of this task hosts, and can be told where its service is
    told = {m.get("preset") for c in engine_servers if hasattr(c, "attach") for m in c.models
            if "endpoint" not in (m.get("overrides") or {})}
    for c in servers:
        if hasattr(c, "models"):
            url = c.reserve()
            hosts.update({m["name"]: url for m in c.models})
        elif hasattr(c, "serve"):                 # VendorServer: the service of a page preset
            url = c.reserve(told=c.ref in told)
            if url and c.ref in told:
                services[c.ref] = url
        else:
            chat = c.reserve()
    for c in engine_servers:
        if hasattr(c, "attach"):
            c.attach(services)
    for c in components:
        backend = getattr(c, "backend", None)
        if not isinstance(backend, (Served, Chat)) or getattr(backend, "given", None):
            continue
        url = chat if isinstance(backend, Chat) else hosts.get(backend.model)
        if url is None:
            what = "the vision-language model" if isinstance(backend, Chat) else f"the model {backend.model!r}"
            raise PipelineConfigError(f"{type(c).__name__}: no server of this task hosts {what}, and the backend "
                                      "names no endpoint of a running one")
        backend.endpoint = url
    return pipeline


def own_servers(components: list) -> list:
    """The server components a list of ``components`` (composites expanded) needs and does not have: one
    ``EngineServer`` for each engine package whose presets its ``Served`` backends without an endpoint name (each
    model under its backend's name, in the package's environment), and a ``VLMServer`` for a ``Chat`` backend
    without one. Nothing for a backend that names a running server, or when the list has server components
    already."""
    from linecaster.backends import Chat, Served
    from linecaster.components.servers.serve import EngineServer, VLMServer
    from linecaster.execution.environments import environment_of, found

    if any(getattr(c, "kind", None) == "server" for c in components):
        return []
    groups: dict[str | None, list[dict]] = {}
    vlm = []
    for c in components:
        backend = getattr(c, "backend", None)
        if getattr(backend, "given", True) is not None:
            continue
        if isinstance(backend, Chat):
            if not vlm:
                vlm.append(VLMServer(backend.adapter))
        elif isinstance(backend, Served) and backend.preset:
            hosted = groups.setdefault(environment_of(backend.engine), [])
            if all(m["name"] != backend.model for m in hosted):
                hosted.append({"name": backend.model, "preset": backend.preset})
    servers = []
    for name, hosted in groups.items():
        script = found(name)
        servers.append(EngineServer(hosted, script=str(script) if script else None))
    return servers + vlm                          # the model's server last: it starts first
