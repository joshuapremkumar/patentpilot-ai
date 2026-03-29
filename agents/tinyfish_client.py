"""
agents/tinyfish_client.py
--------------------------
Low-level TinyFish Web Agent API client.

TinyFish REST contract used here:
  POST /v1/agent/run          → submit a browser automation task
  GET  /v1/agent/{id}         → poll task status
  GET  /v1/agent/{id}/result  → fetch structured result after completion

Critical flags enforced on every call:
  - "mode": "browser"   → real browser-based execution (not headless fetch)
  - "max_steps": N      → raised per source to support multi-step workflows

Ref: https://docs.tinyfish.io
"""

import time
from dataclasses import dataclass, field
from typing import Any

import requests
from requests.exceptions import ConnectionError, HTTPError, ReadTimeout, Timeout

from config.settings import TINYFISH_API_KEY, TINYFISH_BASE_URL, TINYFISH_TIMEOUT
from utils.logger import get_logger

logger = get_logger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────────

POLL_INITIAL_INTERVAL: float = 3.0       # seconds between first polls
POLL_MAX_INTERVAL: float = 15.0          # cap on exponential backoff
POLL_BACKOFF_FACTOR: float = 1.5
SUBMIT_TIMEOUT: int = 30                 # seconds for the submit POST
POLL_TIMEOUT: int = 15                   # seconds per poll GET
RESULT_TIMEOUT: int = 20                 # seconds for the result GET


# ── Data Models ────────────────────────────────────────────────────────────────


@dataclass
class AgentTask:
    task_id: str
    status: str           # pending | running | completed | failed | timeout
    result: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    steps_taken: int = 0


@dataclass
class BrowserTaskConfig:
    """
    Encapsulates a full TinyFish browser task payload.

    Enforces 'mode': 'browser' and requires explicit step-by-step instructions
    rather than a single natural-language prompt, ensuring real multi-step
    browser navigation.
    """
    instructions: list[str]       # ordered step-by-step instructions for the agent
    start_url: str                 # mandatory: first URL to open
    extract_schema: dict[str, Any] # schema describing data to extract
    max_steps: int = 40            # raised from default 15 — supports multi-site workflows
    mode: str = "browser"          # MUST be "browser" for real browser execution
    wait_for_network_idle: bool = True
    screenshot_on_error: bool = True

    def to_payload(self) -> dict[str, Any]:
        """Serialise to TinyFish API payload format."""
        # Join step-by-step instructions into a numbered prompt
        numbered = "\n".join(
            f"Step {i + 1}: {step}" for i, step in enumerate(self.instructions)
        )
        return {
            "mode": self.mode,
            "prompt": numbered,
            "start_url": self.start_url,
            "extract_schema": self.extract_schema,
            "max_steps": self.max_steps,
            "options": {
                "wait_for_network_idle": self.wait_for_network_idle,
                "screenshot_on_error": self.screenshot_on_error,
            },
        }


# ── Client ─────────────────────────────────────────────────────────────────────


class TinyFishClient:
    """
    Thin, production-hardened wrapper around the TinyFish Web Agent REST API.

    All tasks are submitted with "mode": "browser" to guarantee real browser
    execution.  Each public method accepts a BrowserTaskConfig so callers
    explicitly define multi-step workflows rather than relying on vague prompts.

    Usage:
        client = TinyFishClient()
        config = BrowserTaskConfig(
            instructions=[
                "Navigate to https://patents.google.com",
                "Type 'foldable solar panel' into the search bar and press Enter",
                "Wait for results to load",
                "Open the first result link",
                "Extract title, abstract, patent number, and inventors",
                ...
            ],
            start_url="https://patents.google.com",
            extract_schema={"patents": [...]},
            max_steps=40,
        )
        result = client.run_browser_task(config)
    """

    def __init__(self) -> None:
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {TINYFISH_API_KEY}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "PatentPilotAI/1.0",
            }
        )
        self._base = TINYFISH_BASE_URL.rstrip("/")
        logger.info("TinyFishClient initialised → base_url=%s", self._base)

    # ── Public API ─────────────────────────────────────────────────────────────

    def run_browser_task(self, config: BrowserTaskConfig) -> dict[str, Any]:
        """
        Submit a multi-step browser task and block until completion.

        Args:
            config: BrowserTaskConfig with step-by-step instructions,
                    start URL, extraction schema, and browser mode set.

        Returns:
            Structured result dict from TinyFish matching the extract_schema.

        Raises:
            RuntimeError:  Task failed or API returned an error.
            TimeoutError:  Task did not complete within TINYFISH_TIMEOUT seconds.
        """
        payload = config.to_payload()

        logger.info(
            "[TinyFish] Submitting browser task | mode=%s | start_url=%s | max_steps=%d | steps=%d",
            payload["mode"],
            payload["start_url"],
            payload["max_steps"],
            len(config.instructions),
        )
        logger.debug("[TinyFish] Full payload:\n%s", payload)

        task = self._submit(payload)
        logger.info("[TinyFish] Task submitted → task_id=%s | initial_status=%s", task.task_id, task.status)

        task = self._poll(task.task_id)

        if task.status == "failed":
            logger.error("[TinyFish] Task %s FAILED: %s", task.task_id, task.error)
            raise RuntimeError(
                f"TinyFish browser task failed (task_id={task.task_id}): {task.error}"
            )

        logger.info(
            "[TinyFish] Task %s COMPLETED | steps_taken=%d",
            task.task_id,
            task.steps_taken,
        )
        return task.result

    # ── Private: Submit ────────────────────────────────────────────────────────

    def _submit(self, payload: dict[str, Any]) -> AgentTask:
        """POST /v1/agent/run — returns AgentTask with task_id."""
        url = f"{self._base}/agent/run"
        logger.debug("[TinyFish] POST %s", url)

        try:
            resp = self._session.post(url, json=payload, timeout=SUBMIT_TIMEOUT)
            resp.raise_for_status()
        except HTTPError as exc:
            status_code = exc.response.status_code if exc.response else "N/A"
            body = exc.response.text if exc.response else "no body"
            logger.error(
                "[TinyFish] Submit HTTP error | status=%s | body=%s", status_code, body[:500]
            )
            raise RuntimeError(
                f"TinyFish API submit error (HTTP {status_code}): {body[:300]}"
            ) from exc
        except (ConnectionError, Timeout, ReadTimeout) as exc:
            logger.error("[TinyFish] Submit network error: %s", exc)
            raise RuntimeError(f"TinyFish network error during submit: {exc}") from exc

        data = resp.json()
        task_id = data.get("task_id") or data.get("id")
        if not task_id:
            raise RuntimeError(
                f"TinyFish submit response missing 'task_id'. Got: {data}"
            )

        return AgentTask(
            task_id=str(task_id),
            status=data.get("status", "pending"),
        )

    # ── Private: Poll ──────────────────────────────────────────────────────────

    def _poll(self, task_id: str) -> AgentTask:
        """
        Poll GET /v1/agent/{task_id} with exponential backoff until
        a terminal state (completed | failed) or timeout is reached.
        """
        url = f"{self._base}/agent/{task_id}"
        deadline = time.monotonic() + TINYFISH_TIMEOUT
        interval = POLL_INITIAL_INTERVAL
        poll_count = 0

        logger.info("[TinyFish] Polling task %s (timeout=%ds)…", task_id, TINYFISH_TIMEOUT)

        while time.monotonic() < deadline:
            poll_count += 1
            remaining = deadline - time.monotonic()

            try:
                resp = self._session.get(url, timeout=min(POLL_TIMEOUT, remaining))
                resp.raise_for_status()
                data = resp.json()
            except (ConnectionError, Timeout, ReadTimeout) as exc:
                logger.warning(
                    "[TinyFish] Poll #%d network error (will retry): %s", poll_count, exc
                )
                time.sleep(min(interval, remaining))
                interval = min(interval * POLL_BACKOFF_FACTOR, POLL_MAX_INTERVAL)
                continue
            except HTTPError as exc:
                status_code = exc.response.status_code if exc.response else "N/A"
                logger.error("[TinyFish] Poll HTTP error status=%s", status_code)
                raise RuntimeError(
                    f"TinyFish poll error (HTTP {status_code}) for task {task_id}"
                ) from exc

            status = data.get("status", "pending")
            steps_taken = data.get("steps_taken", 0)

            logger.info(
                "[TinyFish] Poll #%d → task=%s | status=%s | steps=%s | remaining=%.1fs",
                poll_count,
                task_id,
                status,
                steps_taken,
                remaining,
            )

            if status == "completed":
                result = self._fetch_result(task_id)
                return AgentTask(
                    task_id=task_id,
                    status="completed",
                    result=result,
                    steps_taken=steps_taken,
                )

            if status == "failed":
                return AgentTask(
                    task_id=task_id,
                    status="failed",
                    error=data.get("error") or data.get("message", "Unknown TinyFish error"),
                    steps_taken=steps_taken,
                )

            # Still running — wait then backoff
            sleep_time = min(interval, remaining - 1)
            if sleep_time <= 0:
                break
            time.sleep(sleep_time)
            interval = min(interval * POLL_BACKOFF_FACTOR, POLL_MAX_INTERVAL)

        raise TimeoutError(
            f"TinyFish task {task_id} did not complete within {TINYFISH_TIMEOUT}s "
            f"(polled {poll_count} times)."
        )

    # ── Private: Fetch Result ─────────────────────────────────────────────────

    def _fetch_result(self, task_id: str) -> dict[str, Any]:
        """GET /v1/agent/{task_id}/result — fetch the completed task payload."""
        url = f"{self._base}/agent/{task_id}/result"
        logger.debug("[TinyFish] Fetching result for task %s → GET %s", task_id, url)

        try:
            resp = self._session.get(url, timeout=RESULT_TIMEOUT)
            resp.raise_for_status()
        except HTTPError as exc:
            status_code = exc.response.status_code if exc.response else "N/A"
            raise RuntimeError(
                f"TinyFish result fetch error (HTTP {status_code}) for task {task_id}"
            ) from exc
        except (ConnectionError, Timeout, ReadTimeout) as exc:
            raise RuntimeError(
                f"TinyFish network error fetching result for task {task_id}: {exc}"
            ) from exc

        data = resp.json()
        logger.debug("[TinyFish] Result keys for %s: %s", task_id, list(data.keys()))
        return data
