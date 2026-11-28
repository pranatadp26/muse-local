"""Brain providers for muse-local.

The default provider is ``muse``: it talks to your Muse agent through the
``muse-cli`` binary that is already installed on the machine. Muse itself
runs on its own VM, so it cannot see your local files unless muse-local
sends them as context in the prompt. That is the whole point of this CLI:
muse-local is the local hands, Muse is the brain.

The other providers are real HTTP providers, but they need credentials the
user supplies. They are not magic: without an API key they refuse with a
clear error telling the user exactly what to set. No key is ever read from
a file muse-local writes, and no key is ever printed.
"""
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

PROVIDER_NAMES = ("muse", "anthropic", "openai", "ollama", "mock")


class ProviderError(RuntimeError):
    pass


def _http_json(url, body, headers, timeout=120):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:500]
        raise ProviderError(f"provider HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise ProviderError(f"provider request failed: {e}") from e


def _extract_muse_reply(payload):
    """Extract the assistant text from `muse-cli send --wait` JSON output."""
    if isinstance(payload, dict):
        reply = payload.get("reply")
        if isinstance(reply, dict):
            for key in ("text", "display_text", "content"):
                if reply.get(key):
                    return str(reply[key])
        if payload.get("text"):
            return str(payload["text"])
        if payload.get("note"):
            raise ProviderError(f"muse-cli sent, but no reply: {payload['note']}")
    raise ProviderError(f"could not understand muse-cli output: {payload!r}"[:500])


class MuseProvider:
    """Muse agent, reached through the installed `muse-cli` binary."""

    name = "muse"

    def __init__(self, muse_cli="muse-cli", timeout=300):
        self.muse_cli = muse_cli
        self.timeout = timeout

    def ask(self, prompt, timeout=None):
        binary = shutil.which(self.muse_cli)
        if not binary:
            raise ProviderError(
                "muse-cli is not installed or not on PATH. Install it first, "
                "for example with the muse-cli-ungoogled-chromium installer, "
                "then log in with: muse-cli auth export --browser ungoogled-chromium"
            )
        wait = timeout or self.timeout
        try:
            proc = subprocess.run(
                [binary, "send", prompt, "--wait", str(wait)],
                capture_output=True, text=True, timeout=wait + 60,
            )
        except subprocess.TimeoutExpired as e:
            raise ProviderError(f"muse-cli timed out after {wait}s") from e
        if proc.returncode != 0:
            raise ProviderError(
                f"muse-cli failed (exit {proc.returncode}): "
                f"{(proc.stderr or proc.stdout or '').strip()[:500]} "
                "Run `muse-cli status` to check the login."
            )
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise ProviderError(
                f"muse-cli output was not JSON: {proc.stdout[:300]!r}"
            ) from e
        return _extract_muse_reply(payload)


class AnthropicProvider:
    """Anthropic Messages API. Needs ANTHROPIC_API_KEY (or MUSE_LOCAL_API_KEY)."""

    name = "anthropic"

    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("MUSE_LOCAL_API_KEY")
        self.model = model or os.environ.get("MUSE_LOCAL_MODEL") or "claude-sonnet-4-5"

    def ask(self, prompt, timeout=None):
        if not self.api_key:
            raise ProviderError(
                "Anthropic provider needs an API key. Set ANTHROPIC_API_KEY "
                "(or MUSE_LOCAL_API_KEY) in your shell, or use the default "
                "provider: muse-local run --provider muse \"...\""
            )
        payload = _http_json(
            "https://api.anthropic.com/v1/messages",
            {"model": self.model, "max_tokens": 4096,
             "messages": [{"role": "user", "content": prompt}]},
            {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
             "Content-Type": "application/json"},
            timeout=timeout or 120,
        )
        parts = payload.get("content") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if not text:
            raise ProviderError(f"Anthropic returned no text: {payload!r}"[:300])
        return text


class OpenAIProvider:
    """OpenAI Chat Completions API. Needs OPENAI_API_KEY (or MUSE_LOCAL_API_KEY)."""

    name = "openai"

    def __init__(self, api_key=None, model=None, base_url=None):
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("MUSE_LOCAL_API_KEY")
        self.model = model or os.environ.get("MUSE_LOCAL_MODEL") or "gpt-5-mini"
        self.base_url = (base_url or os.environ.get("MUSE_LOCAL_BASE_URL") or "https://api.openai.com/v1").rstrip("/")

    def ask(self, prompt, timeout=None):
        if not self.api_key:
            raise ProviderError(
                "OpenAI provider needs an API key. Set OPENAI_API_KEY "
                "(or MUSE_LOCAL_API_KEY) in your shell, or use the default "
                "provider: muse-local run --provider muse \"...\""
            )
        payload = _http_json(
            f"{self.base_url}/chat/completions",
            {"model": self.model, "messages": [{"role": "user", "content": prompt}]},
            {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            timeout=timeout or 120,
        )
        try:
            return payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError(f"OpenAI returned no text: {payload!r}"[:300]) from e


class OllamaProvider:
    """Local Ollama. Needs Ollama running, default http://localhost:11434."""

    name = "ollama"

    def __init__(self, model=None, base_url=None):
        self.model = model or os.environ.get("MUSE_LOCAL_MODEL") or "llama3.1"
        self.base_url = (base_url or os.environ.get("MUSE_LOCAL_BASE_URL") or "http://localhost:11434").rstrip("/")

    def ask(self, prompt, timeout=None):
        payload = _http_json(
            f"{self.base_url}/api/chat",
            {"model": self.model, "stream": False,
             "messages": [{"role": "user", "content": prompt}]},
            {"Content-Type": "application/json"},
            timeout=timeout or 300,
        )
        try:
            return payload["message"]["content"]
        except (KeyError, TypeError) as e:
            raise ProviderError(f"Ollama returned no text: {payload!r}"[:300]) from e


class MockProvider:
    """Deterministic test provider. Never used for real work.

    If the prompt contains a JSON plan in a ``MOCK_PLAN:`` marker it returns
    that plan, otherwise it returns a plain-text reply. Tests use this so
    they never touch the network or a real Muse login.
    """

    name = "mock"

    def __init__(self, reply=None):
        self.reply = reply

    def ask(self, prompt, timeout=None):
        if self.reply is not None:
            return self.reply
        env_reply = os.environ.get("MUSE_LOCAL_MOCK_REPLY")
        if env_reply:
            return env_reply
        marker = "MOCK_PLAN:"
        if marker in prompt:
            return prompt.split(marker, 1)[1].strip()
        return "mock reply: " + prompt[:200]


def get_provider(name, **kwargs):
    name = (name or "muse").lower()
    if name == "muse":
        return MuseProvider(**kwargs)
    if name == "anthropic":
        return AnthropicProvider(**kwargs)
    if name == "openai":
        return OpenAIProvider(**kwargs)
    if name == "ollama":
        return OllamaProvider(**kwargs)
    if name == "mock":
        return MockProvider(**kwargs)
    raise ProviderError(
        f"unknown provider {name!r}. Choose one of: {', '.join(PROVIDER_NAMES)}"
    )
