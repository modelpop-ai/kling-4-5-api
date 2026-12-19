#!/usr/bin/env python3
"""Zero-dependency Python SDK & CLI for Kling 4.5 Preview (1080P, 4–45s, $0.149/s) via ModelPop AI."""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

DEFAULT_BASE_URL = "https://modelpop.dev"
MODEL_ID = "kling-4.5-preview"
MAX_PROMPT_CHARS = 2500
DONE_STATUSES = {"completed", "succeeded", "success", "done"}
FAIL_STATUSES = {"failed", "fail", "failure", "error", "expired", "cancelled", "canceled"}
TRANSIENT_HTTP_CODES = {429, 500, 502, 503, 504}


class TransientAPIError(RuntimeError):
    """Raised on retryable HTTP 429/5xx, socket/timeout disconnects, or non-JSON upstream responses."""


def is_trusted_auth_url(target_url: str, base_url: str = DEFAULT_BASE_URL) -> bool:
    """Return True ONLY when target_url is HTTPS on modelpop.dev or the configured base_url host."""
    parsed = urllib.parse.urlsplit(target_url)
    if parsed.scheme.lower() != "https":
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    base_host = (urllib.parse.urlsplit(base_url).hostname or "").strip().lower().rstrip(".")
    return host == "modelpop.dev" or host.endswith(".modelpop.dev") or (bool(base_host) and host == base_host)


def build_download_headers(download_url: str, api_key: str, base_url: str = DEFAULT_BASE_URL) -> dict[str, str]:
    """Attach Authorization Bearer ONLY for trusted ModelPop hosts (never leak keys to third-party CDNs)."""
    headers = {"User-Agent": "kling-4-5-api-python/1.1.0"}
    if is_trusted_auth_url(download_url, base_url):
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def build_kling45_payload(
    *,
    prompt: str,
    duration: int = 5,
    aspect_ratio: str = "16:9",
    start_image_url: str = "",
    end_image_url: str = "",
) -> dict[str, Any]:
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        raise ValueError("Prompt must be non-empty.")
    if len(clean_prompt) > MAX_PROMPT_CHARS:
        raise ValueError(f"kling-4.5-preview prompt max length is {MAX_PROMPT_CHARS} chars (got {len(clean_prompt)}).")
    if isinstance(duration, bool) or not isinstance(duration, int) or duration < 4 or duration > 45:
        raise ValueError(f"kling-4.5-preview requires integer duration in 4..45 seconds (got {duration!r}).")

    clean_start = (start_image_url or "").strip()
    clean_end = (end_image_url or "").strip()
    if clean_start and not clean_start.lower().startswith("https://"):
        raise ValueError(f"start_image_url must be a public https:// URL (got {clean_start[:40]!r}).")
    if clean_end and not clean_end.lower().startswith("https://"):
        raise ValueError(f"end_image_url must be a public https:// URL (got {clean_end[:40]!r}).")
    if clean_end and not clean_start:
        raise ValueError("kling-4.5-preview requires start_image_url whenever end_image_url is provided.")

    body: dict[str, Any] = {
        "model": MODEL_ID,
        "prompt": clean_prompt,
        "duration": duration,
        "seconds": str(duration),
        "resolution": "1080P",
        "generate_audio": True,
    }
    clean_ratio = (aspect_ratio or "").strip()
    if clean_ratio:
        body["aspect_ratio"] = clean_ratio
    if clean_start:
        body["start_image_url"] = clean_start
    if clean_end:
        body["end_image_url"] = clean_end
    return body


def extract_video_url(obj: Any) -> str:
    if not isinstance(obj, dict):
        return ""
    for k in ("url", "video_url", "output_url"):
        val = obj.get(k)
        if isinstance(val, str) and val.lower().startswith("https://"):
            return val
    for k in ("video", "output", "result", "data", "file"):
        found = extract_video_url(obj.get(k))
        if found:
            return found
    return ""


def _request_json(
    method: str,
    url: str,
    api_key: str,
    payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "kling-4-5-api-python/1.1.0",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise TransientAPIError(f"Non-JSON response from {url}: {raw[:240]}") from exc
            if not isinstance(parsed, dict):
                raise TransientAPIError(f"Unexpected JSON type from {url}: {type(parsed).__name__}")
            return parsed
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if exc.code in TRANSIENT_HTTP_CODES:
            raise TransientAPIError(f"Transient HTTP {exc.code} on {method} {url}: {body[:300]}") from exc
        raise RuntimeError(f"HTTP {exc.code} on {method} {url}: {body[:500]}") from exc
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
        raise TransientAPIError(f"Network/timeout error on {method} {url}: {exc}") from exc


def generate_kling45_video(
    *,
    prompt: str,
    duration: int = 5,
    aspect_ratio: str = "16:9",
    start_image_url: str = "",
    end_image_url: str = "",
    api_key: str | None = None,
    base_url: str | None = None,
    idempotency_key: str | None = None,
    poll_interval: float = 15.0,
    timeout_sec: float = 1200.0,
    request_fn=_request_json,
    sleep_fn=time.sleep,
) -> dict[str, Any]:
    key = (api_key or os.environ.get("MODELPOP_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("Set MODELPOP_API_KEY (create one at https://modelpop.dev).")
    root = (base_url or os.environ.get("MODELPOP_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    payload = build_kling45_payload(
        prompt=prompt,
        duration=duration,
        aspect_ratio=aspect_ratio,
        start_image_url=start_image_url,
        end_image_url=end_image_url,
    )
    idem = idempotency_key or f"k45-{uuid.uuid4().hex[:16]}"
    create_url = f"{root}/v1/videos"

    created: dict[str, Any] | None = None
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            created = request_fn("POST", create_url, key, payload, idem, 60)
            break
        except TransientAPIError as exc:
            last_err = exc
            if attempt < 2:
                sleep_fn(min(3.0 * (attempt + 1), poll_interval))
    if created is None:
        raise RuntimeError(f"Kling 4.5 create failed after retries: {last_err}")

    task_id = str(created.get("id") or created.get("task_id") or (created.get("data") or {}).get("id") or "").strip()
    if not task_id:
        raise RuntimeError(f"Missing task id from {create_url}: {created}")

    deadline = time.monotonic() + timeout_sec
    state = created
    last_status = str(state.get("status") or (state.get("data") or {}).get("status") or "submitted").lower()
    while time.monotonic() < deadline:
        if last_status in DONE_STATUSES:
            if state.get("error"):
                raise RuntimeError(f"Kling 4.5 task {task_id} returned error (auto $0 refunded): {state}")
            video_url = extract_video_url(state) or f"{root}/v1/videos/{task_id}/content"
            return {
                "model": MODEL_ID,
                "task_id": task_id,
                "idempotency_key": idem,
                "status": last_status,
                "video_url": video_url,
                "raw": state,
            }
        if last_status in FAIL_STATUSES:
            raise RuntimeError(f"Kling 4.5 task {task_id} failed (auto $0 refunded): {state}")
        sleep_fn(poll_interval)
        try:
            state = request_fn("GET", f"{root}/v1/videos/{task_id}", key, None, None, 60)
            last_status = str(state.get("status") or (state.get("data") or {}).get("status") or "").lower()
        except TransientAPIError:
            continue

    raise TimeoutError(
        f"Timed out after {timeout_sec:.0f}s waiting for Kling 4.5 task {task_id} (last_status={last_status!r}). "
        f"Async production queue takes ~5–15 min; poll GET {root}/v1/videos/{task_id} before retrying."
    )


def download_video(video_url: str, out_path: str, api_key: str, base_url: str = DEFAULT_BASE_URL) -> str:
    headers = build_download_headers(video_url, api_key, base_url)
    req = urllib.request.Request(video_url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=180) as resp:
        with open(out_path, "wb") as fh:
            fh.write(resp.read())
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kling 4.5 Preview (1080P, 4–45s, $0.149/s) CLI via ModelPop AI")
    parser.add_argument("--prompt", required=True, help="Video prompt (max 2500 chars)")
    parser.add_argument("--duration", type=int, default=5, help="Integer seconds 4..45")
    parser.add_argument("--ratio", default="16:9", help="Aspect ratio (e.g. 16:9, 9:16, 1:1)")
    parser.add_argument("--start-image", default="", help="Public https:// start_image_url")
    parser.add_argument("--end-image", default="", help="Public https:// end_image_url")
    parser.add_argument("--idempotency-key", default="", help="Optional Idempotency-Key for 24h $0 replay")
    parser.add_argument("--timeout", type=float, default=1200.0, help="Async poll timeout in seconds (default 1200s / 20m)")
    parser.add_argument("--out", default="", help="Optional output .mp4 path")
    args = parser.parse_args(argv)

    res = generate_kling45_video(
        prompt=args.prompt,
        duration=args.duration,
        aspect_ratio=args.ratio,
        start_image_url=args.start_image,
        end_image_url=args.end_image,
        idempotency_key=args.idempotency_key or None,
        timeout_sec=args.timeout,
    )
    if args.out:
        res["saved_file"] = download_video(
            res["video_url"], args.out, os.environ.get("MODELPOP_API_KEY", "").strip(), os.environ.get("MODELPOP_BASE_URL", DEFAULT_BASE_URL)
        )
    print(json.dumps({k: v for k, v in res.items() if k != "raw"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
