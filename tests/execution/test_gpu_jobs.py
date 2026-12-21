"""A task's servers get ports of their own, and its served components are pointed to them; a backend that names a
running server keeps its endpoint."""
import pickle
import socket

import pytest

from linecaster.backends import Chat, Served
from linecaster.components.layout.layout_detector import LayoutDetector
from linecaster.components.recognition.line_recognizer import LineRecognizer
from linecaster.components.recognition.page_recognizer import PageRecognizer
from linecaster.components.servers.serve import EngineServer, VLMServer
from linecaster.errors import PipelineConfigError, ServerError
from linecaster.execution.servers import point_to_servers


def _port(url: str) -> int:
    return int(url.rsplit(":", 1)[1].split("/")[0])


def test_a_task_points_its_components_to_its_own_servers():
    pipeline = [LayoutDetector(Served(None, model="layout")),
                LineRecognizer(Served("https://example.org/v1", model="recognition")),
                EngineServer([{"name": "layout", "spec": "x:Y"}])]
    assert pipeline[2].port is None and pipeline[2].endpoint is None
    point_to_servers(pipeline)
    first = pipeline[0].backend.endpoint
    assert first == pipeline[2].endpoint == f"http://127.0.0.1:{pipeline[2].port}/v1"
    assert pipeline[1].backend.endpoint == "https://example.org/v1"          # a server that runs already
    with socket.socket() as s:                                               # the port is the task's: bound already
        with pytest.raises(OSError):
            s.bind(("127.0.0.1", pipeline[2].port))
    point_to_servers(pipeline)                                               # the next task: another port
    assert pipeline[0].backend.endpoint == pipeline[2].endpoint != first
    pipeline[2]._sock.close()


def test_two_tasks_on_one_machine_never_share_a_port():
    from linecaster.engines.chat import chat_model

    spec = chat_model("lightonai/LightOnOCR-2-1B")

    def task():
        return [PageRecognizer(Chat("lightonocr-2-1b")), LayoutDetector(Served(None, model="layout")),
                EngineServer([{"name": "layout", "spec": "x:Y"}]), VLMServer(spec)]

    a, b = point_to_servers(task()), point_to_servers(task())
    ports = [_port(c.endpoint) for t in (a, b) for c in t[2:]]
    assert len(set(ports)) == 4
    assert a[0].backend.endpoint == a[3].endpoint and a[1].backend.endpoint == a[2].endpoint
    with pytest.raises(ServerError, match="in use by another linecaster task"):
        VLMServer(spec, port=_port(a[3].endpoint)).reserve()                 # a port asked for that a task holds
    for t in (a, b):
        t[2]._sock.close()
        t[3]._release()


def test_a_served_component_without_a_server_is_a_problem():
    with pytest.raises(PipelineConfigError, match="no server of this task hosts the model 'layout'"):
        point_to_servers([LayoutDetector(Served(None, model="layout"))])
    with pytest.raises(ServerError, match="has no server"):
        Served(None, model="layout").warm_up()


def test_a_pickled_pipeline_carries_no_tasks_port():
    pipeline = point_to_servers([LayoutDetector(Served(None, model="layout")),
                                 EngineServer([{"name": "layout", "spec": "x:Y"}])])
    again = pickle.loads(pickle.dumps(pipeline[1]))
    assert again.port is None and again._sock is None
    assert "endpoint" not in pipeline[0].backend.to_dict()                   # the run record names no port
    assert Served("https://example.org/v1", model="m").to_dict()["endpoint"] == "https://example.org/v1"
    pipeline[1]._sock.close()


def test_each_task_s_service_gets_a_port_of_its_own_and_its_engine_server_is_told():
    """vLLM for an engine package (``VendorServer``, ``server: vllm``) listens on a free port the task reserves, and
    the engine server that hosts the preset starts its engine with that address; a vendor's entrypoint keeps the
    image's ports."""
    from linecaster.components.servers.service import DEFAULT_PORT, VendorServer
    from linecaster.serving import model_args

    def task(overrides=None):
        model = {"name": "recognition", "preset": "surya-ocr-2.5", **({"overrides": overrides} if overrides else {})}
        return [PageRecognizer(Served(None, model="recognition")), EngineServer([model]),
                VendorServer("surya-ocr-2.5")]

    a, b = point_to_servers(task()), point_to_servers(task({"gpu_type": "a100-40"}))
    ports = {_port(t[2].endpoint) for t in (a, b)}
    assert len(ports) == 2 and DEFAULT_PORT not in ports
    for t in (a, b):
        engine, service = t[1], t[2]
        assert engine.hosted()[0]["overrides"]["endpoint"] == service.endpoint == f"http://127.0.0.1:{service.port}/v1"
        assert service.command("/m")[5:7] == ["--port", str(service.port)]
        assert service.health()[0] == f"http://127.0.0.1:{service.port}/health"
        assert "endpoint" not in (engine.models[0].get("overrides") or {})   # the run record names no port
        assert f'"endpoint": "{service.endpoint}"' in model_args(engine.hosted())[3]
    assert b[1].hosted()[0]["overrides"]["gpu_type"] == "a100-40"            # the overrides given stay
    with pytest.raises(ServerError, match="in use by another linecaster task"):
        VendorServer("surya-ocr-2.5", port=a[2].port).reserve()              # a port asked for that a task holds
    again = pickle.loads(pickle.dumps(a[2]))                                 # a pickled pipeline: no task's port
    assert again.port is None and again._lock is None
    assert pickle.loads(pickle.dumps(a[1])).hosted() == a[1].models
    point_to_servers(a)                                                      # the next task: reserved anew
    assert a[1].hosted()[0]["overrides"]["endpoint"] == a[2].endpoint
    for t in (a, b):
        t[1]._sock.close()
        t[2]._release()


def test_two_tasks_of_a_vendor_s_pipeline_share_no_port():
    """OXR's pipeline has three services in its makers' image, on fixed ports. Here a task has two servers and names
    no port: its vLLM on a free one, its engine server (which holds the layout model in its own process) on another,
    and the engine is told its own task's vLLM. Two tasks on a machine have four ports between them."""
    from linecaster.components.servers.service import DEFAULT_PORT, VendorServer
    from linecaster.serving import model_args

    def task():
        return [PageRecognizer(Served(None, model="recognition")),
                EngineServer([{"name": "recognition", "preset": "oxr-1.0"}]),
                VendorServer("oxr-1.0", server_env="auto", gpu_memory_utilization=0.3)]

    a, b = point_to_servers(task()), point_to_servers(task())
    ports = [_port(t[2].endpoint) for t in (a, b)] + [t[1].port for t in (a, b)]
    assert len(set(ports)) == 4 and not {DEFAULT_PORT, 8080, 8081} & set(ports)
    for t in (a, b):
        engine, service = t[1], t[2]
        assert engine.hosted()[0]["overrides"]["endpoint"] == service.endpoint == f"http://127.0.0.1:{service.port}/v1"
        assert f'"endpoint": "{service.endpoint}"' in model_args(engine.hosted())[3]
        command = service.command("/m")
        assert command[5:7] == ["--port", str(service.port)]
        assert command[command.index("--gpu-memory-utilization") + 1] == "0.3"
        assert service.health() == [f"http://127.0.0.1:{service.port}/health", f"http://127.0.0.1:{service.port}/v1/models"]
        assert t[0].backend.endpoint == f"http://127.0.0.1:{engine.port}/v1"   # the pipeline reaches its own engine server
    for t in (a, b):
        t[1]._sock.close()
        t[2]._release()


def test_a_service_nothing_can_be_told_about_keeps_the_engines_port():
    """Without an engine server of the task that hosts the preset (the engine in the pipeline's process, or behind a
    server that runs already), or when the model's overrides name an endpoint, vLLM listens where the engines look;
    a second task on the machine is then refused instead of sharing the port."""
    from linecaster.components.servers.service import DEFAULT_PORT, VendorServer

    alone = point_to_servers([VendorServer("surya-ocr-2.5")])
    assert alone[0].port == DEFAULT_PORT
    with pytest.raises(ServerError, match="in use by another linecaster task"):
        point_to_servers([VendorServer("surya-ocr-2.5")])
    alone[0]._release()
    named = point_to_servers([PageRecognizer(Served(None, model="recognition")),
                              EngineServer([{"name": "recognition", "preset": "surya-ocr-2.5",
                                             "overrides": {"endpoint": "http://127.0.0.1:8000/v1"}}]),
                              VendorServer("surya-ocr-2.5")])
    assert named[2].port == DEFAULT_PORT
    assert named[1].hosted()[0]["overrides"]["endpoint"] == "http://127.0.0.1:8000/v1"
    named[1]._sock.close()
    named[2]._release()
    vendor = point_to_servers([VendorServer("falcon-ocr")])                  # the image's ports: nothing reserved
    assert vendor[0].port is None and vendor[0].endpoint is None and vendor[0]._lock is None
