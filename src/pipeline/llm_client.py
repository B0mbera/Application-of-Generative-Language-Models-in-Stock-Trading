"""OpenAI-compatible chat client with JSON-schema constrained decoding, validation-retry, JSONL logging and
content-hash caching (a re-run reproduces identical outputs without new calls)."""
from __future__ import annotations
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import requests

from .config import abspath


class LLMClient:
    def __init__(self, cfg: dict, log_path: str | Path | None = None):
        self.c = cfg["llm"]
        self.log_path = Path(log_path) if log_path else abspath(cfg, self.c["log_path"])
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, dict] = {}
        if self.log_path.exists():
            for line in self.log_path.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                # every answered call is replayable, valid or not (transport failures carry no answer)
                if "response_content" in r:
                    self._cache[r["request_sha"]] = r

    # -- low level -----------------------------------------------------------------------------
    def _payload(self, system: str, user: str, schema: dict, name: str, extra_user: str = "") -> dict:
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user + extra_user}]
        return {
            "model": self.c["model"], "messages": msgs, "temperature": self.c["temperature"],
            "seed": self.c["seed"], "max_tokens": self.c["max_tokens"],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": name, "strict": True, "schema": schema}},
        }

    @staticmethod
    def _sha(payload: dict) -> str:
        return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def _post(self, payload: dict) -> dict:
        r = requests.post(self.c["base_url"].rstrip("/") + "/chat/completions", json=payload,
                          timeout=self.c["timeout_s"])
        r.raise_for_status()
        return r.json()

    def _append(self, rec: dict) -> None:
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    @staticmethod
    def _check(content: str, validator: Callable[[dict], list[str]]) -> tuple[dict | None, list[str]]:
        try:
            obj = json.loads(content)
        except json.JSONDecodeError as ex:
            return None, [f"json: {ex}"]
        return obj, validator(obj)

    @staticmethod
    def _feedback(errors: list[str]) -> str:
        return ("\n\nYour previous answer was rejected by the validator: " + "; ".join(errors[:5]) +
                ". Fix these problems and answer again with valid JSON.")

    # -- public --------------------------------------------------------------------------------
    def call_json(self, stage: str, variant: str, decision_date: str, system: str, user: str, schema: dict,
                  validator: Callable[[dict], list[str]], prompt_version: str = "v1") -> tuple[dict | None, list[str]]:
        """Returns (validated object or None, list of error strings from the last failed attempt)."""
        feedback = ""
        errors: list[str] = []
        transport_failures = 0
        for attempt in range(self.c["max_retries"] + 1):
            payload = self._payload(system, user, schema, stage, feedback)
            sha = self._sha(payload)
            if sha in self._cache:          # replay: identical request -> identical (logged) answer
                obj, errors = self._check(self._cache[sha]["response_content"], validator)
                if not errors:
                    return obj, []
                feedback = self._feedback(errors)
                continue
            t0 = time.time()
            try:
                resp = self._post(payload)
                msg = resp["choices"][0]["message"]
                content = msg.get("content") or ""
                reasoning = msg.get("reasoning_content") or ""
                usage = resp.get("usage", {})
            except Exception as ex:  # network/server failure is logged, then retried
                content, reasoning, usage = "", "", {}
                errors = [f"transport: {ex}"]
                transport_failures += 1
                self._append({"ts": datetime.now(timezone.utc).isoformat(), "stage": stage, "variant": variant,
                              "decision_date": decision_date, "attempt": attempt, "valid": False,
                              "errors": errors, "request_sha": sha})
                time.sleep(3)
                continue
            obj, errors = self._check(content, validator)
            rec = {
                "ts": datetime.now(timezone.utc).isoformat(), "stage": stage, "variant": variant,
                "decision_date": decision_date, "attempt": attempt, "prompt_version": prompt_version,
                "model": self.c["model"], "base_url": self.c["base_url"],
                "params": {k: payload[k] for k in ("temperature", "seed", "max_tokens")},
                "system": system, "user": payload["messages"][1]["content"], "schema_name": stage,
                "response_content": content, "reasoning_content": reasoning, "usage": usage,
                "latency_s": round(time.time() - t0, 2), "valid": not errors, "errors": errors,
                "request_sha": sha,
            }
            self._append(rec)
            if not errors:
                self._cache[sha] = rec
                return obj, []
            feedback = ("\n\nYour previous answer was rejected by the validator: " + "; ".join(errors[:5]) +
                        ". Fix these problems and answer again with valid JSON.")
        if transport_failures == self.c["max_retries"] + 1:
            # endpoint unreachable: abort the run instead of recording a fake "invalid output" decision
            raise ConnectionError(f"LLM endpoint unreachable: {errors}")
        return None, errors
