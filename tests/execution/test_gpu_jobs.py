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
