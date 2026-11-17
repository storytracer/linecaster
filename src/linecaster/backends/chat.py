"""``Chat``: a chat preset's VLM behind an OpenAI-compatible server (vLLM, SGLang, a hosted endpoint), reached
through saturate on ``/chat/completions``."""
from __future__ import annotations

from typing import Any

from linecaster.secrets import EnvVar
from linecaster.backends.served import check_secrets, request_headers



class Chat:
    """Runs a chat preset's VLM (engine ``chat.v1``) behind an OpenAI-compatible server, reached through saturate.

    The server is vLLM, SGLang or a hosted endpoint, on ``/chat/completions``. The preset's adapter
    (``linecaster.engines.chat``) builds each request and parses each completion; saturate keeps a window of requests
    in flight, adapted to the server's queue gauges and 429s. Secrets are read in the task, when the block's client
    opens (``warm_up()`` reads them first); a key given as text is refused (``PipelineConfigError``).

    Args:
        preset: the chat preset (``id``, or a model's Hugging Face id: its preset with unit
            ``prefer``) or a configured adapter (``linecaster.engines.chat.chat_model``).
        endpoint: the server's ``.../v1`` base URL; ``None``: the server the task starts for the model
            (``VLMServer``), whose address the task gives the backend when it starts.
        served_name: the name the server hosts the model under; ``None``: the preset's, else the Hub id.
        max_window: the most requests in flight.
        initial_window: the requests in flight at the start; saturate adapts the window between it and
            ``max_window``.
        read_timeout: seconds per request before it fails (the page's error).
        api_key: an ``EnvVar`` naming the key (never the key itself), sent as ``Authorization: Bearer <key>``;
            ``None``: no authorization header.
        headers: headers sent with every request, values plain or ``EnvVar``.
        prefer: the unit of the preset a Hugging Face id picks when the model has several: ``page`` or ``region``.
        overrides: options over the preset's settings (``linecaster.engines.chat.ChatAdapter.Options``: ``max_tokens``,
            ``temperature``, ``top_p``, ``repair_max_tokens``, ``repair_temperature``), applied to the adapter;
            the ones that differ from the preset's are recorded with it.

    Example:
        from linecaster.backends import Chat
        from linecaster.components.recognition import PageRecognizer

        PageRecognizer(Chat("lightonocr-2-1b", "http://127.0.0.1:8000/v1", max_window=48, initial_window=8))
    """

    served = True
    #: the engine of chat presets
    engine = "chat.v1"

    def __init__(self, preset, endpoint: str | None = None, served_name: str | None = None, max_window: int = 32,
                 initial_window: int = 4, read_timeout: float = 600.0, api_key: EnvVar | None = None,
                 headers: dict | None = None, prefer: str = "page", overrides: dict | None = None):
        from linecaster.engines.chat import ChatAdapter, chat_model

        check_secrets("Chat", api_key, headers)
        if isinstance(preset, ChatAdapter):
            adapter = preset
            if served_name:
                adapter.served_name = served_name
            adapter.apply_overrides(overrides)
        else:
            adapter = chat_model(preset, served_name=served_name, prefer=prefer, overrides=overrides)
        self.adapter = adapter
        #: the endpoint the backend was built with; None: the task's own server, a port it reserves when it starts
        self.given = endpoint
        self.endpoint = endpoint
        self.max_window, self.initial_window, self.read_timeout = max_window, initial_window, read_timeout
        self.api_key, self.headers = api_key, headers

    @property
    def preset(self) -> str | None:
        """The preset (``id``)."""
        return self.adapter.preset

    @property
    def preset_sha256(self) -> str | None:
        return self.adapter.preset_sha256

    @property
    def model(self) -> str:
        """The name the server hosts the model under (what each request names)."""
        return self.adapter.served_name

    def request_headers(self) -> dict[str, str]:
        """The headers every request carries, secrets read now (in the task)."""
        return request_headers(self.api_key, self.headers)

    def warm_up(self) -> None:
        """The secrets are read (a missing one fails the task before its first page); the client opens with the
        component's run."""
        self.request_headers()

    def describe(self) -> str:
        return f"served {self.endpoint} ({self.model})" if self.endpoint else f"served ({self.model})"

    def to_dict(self) -> dict[str, Any]:
        """The backend as the run record names it: the adapter (preset and its hash, model, revision, adapter
        class, served name), the endpoint, the window and timeout, and the secrets by name (``{"env": NAME}``)."""
        from linecaster.core.component import plain

        out = {"backend": "chat", **self.adapter.to_dict(), "endpoint": self.given, "max_window": self.max_window,
               "initial_window": self.initial_window, "read_timeout": self.read_timeout}
        if out["endpoint"] is None:              # the task's own server: its port is the task's, not the run's
            del out["endpoint"]
        for k in ("api_key", "headers"):
            if getattr(self, k) is not None:
                out[k] = getattr(self, k)
        return plain(out)

    def __repr__(self) -> str:
        return f"Chat({self.preset!r}, endpoint={self.endpoint!r})"
