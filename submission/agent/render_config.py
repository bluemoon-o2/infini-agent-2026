#!/usr/bin/env python3
"""把环境变量渲染成 Pi 的 models.json，避免把 API Key 写进仓库。

用法: python render_config.py <输出路径>
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def pick(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return default


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: render_config.py <models.json>", file=sys.stderr)
        return 2

    base_url = pick("AGENT_API_BASE_URL", "INFINILM_BASE_URL")
    model_id = pick("AGENT_MODEL_ID", "INFINILM_MODEL_ID")
    if not base_url or not model_id:
        print(
            "AGENT_API_BASE_URL/INFINILM_BASE_URL and AGENT_MODEL_ID/INFINILM_MODEL_ID are required",
            file=sys.stderr,
        )
        return 2

    provider = pick("AGENT_PROVIDER_ID", "INFINILM_PROVIDER_ID", default="infinilm")
    api_key = pick("AGENT_API_KEY", "INFINILM_API_KEY", default="infinilm")
    reasoning = os.environ.get("AGENT_MODEL_REASONING", "").lower() in {"1", "true", "yes"}

    model: dict = {"id": model_id}
    if reasoning:
        model["reasoning"] = True

    cfg = {
        "$schema": "https://pi.dev/schemas/models.schema.json",
        "providers": {
            provider: {
                "baseUrl": base_url,
                "api": "openai-completions",
                "apiKey": api_key,
                "models": [model],
            }
        },
    }

    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} (provider={provider}, model={model_id})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
