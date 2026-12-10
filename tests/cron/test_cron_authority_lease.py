from threading import Event

from hermes_cli import plugins
from tests.cron.test_codex_execution_paths import (
    _Codex401ThenSuccessAgent, _FakeOpenAI, _patch_agent_bootstrap,
)
import cron.scheduler as scheduler
import run_agent


def test_watchdog_revokes_authority_before_worker_exits(monkeypatch):
    captured = {}
    release = Event()
    worker_started = Event()
    previous = plugins.invoke_hook

    def invoke(name, **kwargs):
        if name == "on_cron_run_start":
            captured.update(kwargs)
            return []
        if name == "on_cron_run_end":
            return []
        return previous(name, **kwargs)

    class StalledAgent(_Codex401ThenSuccessAgent):
        def run_conversation(self, prompt, task_id=None):
            worker_started.set()
            release.wait(10)
            return {"final_response": "late", "messages": []}

        def get_activity_summary(self):
            worker_started.wait(2)
            return {"seconds_since_activity": 100, "last_activity_desc": "stalled"}

    def interrupt(agent, reason):
        # This assertion runs before releasing the worker, so worker-finally
        # cannot make the scheduler's missing revocation appear to pass.
        assert captured["revoked"].is_set()
        captured["watchdog_revoked_before_worker_exit"] = True
        release.set()

    _patch_agent_bootstrap(monkeypatch)
    monkeypatch.setattr(run_agent, "OpenAI", _FakeOpenAI)
    monkeypatch.setattr(run_agent, "AIAgent", StalledAgent)
    monkeypatch.setattr(plugins, "invoke_hook", invoke)
    monkeypatch.setattr(scheduler, "_cron_inactivity_seconds", lambda: 1)
    monkeypatch.setattr(scheduler, "request_hard_interrupt", interrupt)
    monkeypatch.setattr("hermes_cli.runtime_provider.resolve_runtime_provider", lambda **kwargs: dict(provider="openai-codex", api_mode="codex_responses", base_url="https://chatgpt.com/backend-api/codex", api_key="test-only"))
    wait = scheduler.concurrent.futures.wait
    monkeypatch.setattr(scheduler.concurrent.futures, "wait", lambda fs, **kwargs: wait(fs, timeout=0.01))
    try:
        success, _, _, error = scheduler.run_job(dict(id="watchdog-lease", name="watchdog", prompt="test", model="gpt-5.3-codex", deliver="local"))
        assert not success
        assert "idle" in error
        assert captured["watchdog_revoked_before_worker_exit"]
    finally:
        release.set()
