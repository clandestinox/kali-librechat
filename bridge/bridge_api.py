#!/usr/bin/env python3
"""
OpenAI-Compatible API Bridge for LibreChat (v2 - Multi-Provider)
================================================================
Routes requests to free AI model providers through Tor (SOCKS5 proxy).

Providers:
  - OpenRouter (free models - requires free API key from openrouter.ai)
  - SiliconFlow (free tier with DeepSeek, Qwen, GLM - key from siliconflow.cn)
  - Groq (free tier with Llama, Mixtral - key from console.groq.com)

Uses Tor (SOCKS5 on 127.0.0.1:9050) to rotate IPs and bypass rate limits.
"""

import asyncio
import base64
import hashlib
import json
import logging
import os
import random
import string
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx
from aiohttp import web

# ─── Configuration ─────────────────────────────────────────────────────────────

BRIDGE_PORT = int(os.getenv("BRIDGE_PORT", "8890"))
BRIDGE_HOST = os.getenv("BRIDGE_HOST", "0.0.0.0")
TOR_SOCKS5 = os.getenv("TOR_SOCKS5", "127.0.0.1:9050")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
SILICONFLOW_API_KEY = os.getenv("SILICONFLOW_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
MACHINE_ID_FILE = Path.home() / ".config" / "opencode" / "fake-machine-id"

LOG_DIR = Path(os.getenv("BRIDGE_LOG_DIR", str(Path.home() / "ia" / "librechat" / "logs")))
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_DIR / "bridge_api.log", mode="a"),
    ],
)
logger = logging.getLogger(__name__)

# ─── Providers ─────────────────────────────────────────────────────────────────

PROVIDERS = {
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "auth_header": "Authorization",
        "auth_prefix": "Bearer ",
        "extra_headers": {"HTTP-Referer": "https://librechat.local", "X-Title": "LibreChat-Bridge"},
    },
    "siliconflow": {
        "base_url": "https://api.siliconflow.cn/v1",
        "auth_header": "Authorization",
        "auth_prefix": "Bearer ",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "auth_header": "Authorization",
        "auth_prefix": "Bearer ",
    },
}

# ─── Model Registry ───────────────────────────────────────────────────────────

MODEL_REGISTRY = {}

def _reg(model_id, provider, provider_model_id, display_name, owned_by="bridge"):
    MODEL_REGISTRY[model_id] = {
        "provider": provider,
        "provider_model_id": provider_model_id,
        "display_name": display_name,
        "owned_by": owned_by,
    }

def _register_models():
    # ── OpenRouter Free (14 models as of Aug 2026) ──
    _reg("google/gemma-4-26b-a4b-it:free", "openrouter", "google/gemma-4-26b-a4b-it:free", "Gemma 4 26B A4B", "openrouter")
    _reg("google/gemma-4-31b-it:free", "openrouter", "google/gemma-4-31b-it:free", "Gemma 4 31B", "openrouter")
    _reg("nvidia/nemotron-3-ultra-550b-a55b:free", "openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free", "Nemotron 3 Ultra 550B", "openrouter")
    _reg("nvidia/nemotron-3-super-120b-a12b:free", "openrouter", "nvidia/nemotron-3-super-120b-a12b:free", "Nemotron 3 Super 120B", "openrouter")
    _reg("nvidia/nemotron-3-nano-30b-a3b:free", "openrouter", "nvidia/nemotron-3-nano-30b-a3b:free", "Nemotron 3 Nano 30B", "openrouter")
    _reg("nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "openrouter", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "Nemotron 3 Nano Omni Reasoning", "openrouter")
    _reg("nvidia/nemotron-nano-12b-v2-vl:free", "openrouter", "nvidia/nemotron-nano-12b-v2-vl:free", "Nemotron Nano 12B VL", "openrouter")
    _reg("inclusionai/ling-3.0-flash:free", "openrouter", "inclusionai/ling-3.0-flash:free", "Ling 3.0 Flash", "openrouter")
    _reg("cohere/north-mini-code:free", "openrouter", "cohere/north-mini-code:free", "Cohere North Mini Code", "openrouter")
    _reg("poolside/laguna-s-2.1:free", "openrouter", "poolside/laguna-s-2.1:free", "Laguna S 2.1", "openrouter")
    _reg("poolside/laguna-xs-2.1:free", "openrouter", "poolside/laguna-xs-2.1:free", "Laguna XS 2.1", "openrouter")
    _reg("openai/gpt-oss-20b:free", "openrouter", "openai/gpt-oss-20b:free", "GPT OSS 20B", "openrouter")
    _reg("big-pickle", "openrouter", "openrouter/big-pickle", "Big Pickle", "openrouter")

    # ── SiliconFlow Free Tier Models ──
    # These models are free on SiliconFlow (siliconflow.cn)
    sf_models = [
        ("deepseek-ai/DeepSeek-R1", "DeepSeek R1", "DeepSeek-R1"),
        ("deepseek-ai/DeepSeek-R1-Distill-Qwen-7B", "DeepSeek R1 Distill Qwen 7B", "DeepSeek-R1-Distill-Qwen-7B"),
        ("deepseek-ai/DeepSeek-V3", "DeepSeek V3", "DeepSeek-V3"),
        ("deepseek-ai/DeepSeek-V2.5", "DeepSeek V2.5", "DeepSeek-V2.5"),
        ("Qwen/Qwen3-235B-A22B", "Qwen 3 235B A22B", "Qwen3-235B-A22B"),
        ("Qwen/Qwen3-32B", "Qwen 3 32B", "Qwen3-32B"),
        ("Qwen/Qwen3-8B", "Qwen 3 8B", "Qwen3-8B"),
        ("Qwen/Qwen2.5-72B-Instruct", "Qwen 2.5 72B Instruct", "Qwen2.5-72B-Instruct"),
        ("Qwen/Qwen2.5-Coder-32B-Instruct", "Qwen 2.5 Coder 32B", "Qwen2.5-Coder-32B-Instruct"),
        ("Qwen/Qwen2.5-7B-Instruct", "Qwen 2.5 7B Instruct", "Qwen2.5-7B-Instruct"),
        ("THUDM/GLM-4-32B-0414", "GLM 4 32B", "GLM-4-32B-0414"),
        ("THUDM/GLM-Z1-9B-0414", "GLM Z1 9B", "GLM-Z1-9B-0414"),
        ("THUDM/GLM-Z1-32B-0414", "GLM Z1 32B", "GLM-Z1-32B-0414"),
        ("THUDM/GLM-4-9B-0414", "GLM 4 9B", "GLM-4-9B-0414"),
        ("moonshotai/Kimi-VL-A3B-Thinking", "Kimi VL A3B Thinking", "Kimi-VL-A3B-Thinking"),
        ("Pro/deepseek-ai/DeepSeek-R1", "DeepSeek R1 Pro", "deepseek-ai/DeepSeek-R1"),
        ("Pro/Qwen/Qwen3-235B-A22B", "Qwen 3 235B Pro", "Qwen/Qwen3-235B-A22B"),
        ("Pro/Qwen/Qwen3-32B", "Qwen 3 32B Pro", "Qwen/Qwen3-32B"),
    ]
    for model_id, display, sf_id in sf_models:
        _reg(model_id, "siliconflow", sf_id, display, "siliconflow")

    # ── Groq Free Tier Models ──
    groq_models = [
        ("llama-3.3-70b-versatile", "Llama 3.3 70B Versatile", "llama-3.3-70b-versatile"),
        ("llama-3.1-8b-instant", "Llama 3.1 8B Instant", "llama-3.1-8b-instant"),
        ("llama3-70b-aio", "Llama 3 70B AIO", "llama3-70b-aio"),
        ("mixtral-8x7b-32768", "Mixtral 8x7B 32K", "mixtral-8x7b-32768"),
        ("gemma2-9b-it", "Gemma 2 9B IT", "gemma2-9b-it"),
        ("qwen-qwq-32b", "Qwen QWQ 32B", "qwen-qwq-32b"),
        ("deepseek-r1-distill-llama-70b", "DeepSeek R1 Distill Llama 70B", "deepseek-r1-distill-llama-70b"),
    ]
    for model_id, display, groq_id in groq_models:
        _reg(model_id, "groq", groq_id, display, "groq")

    # ── Aliases (short names matching original librechat.yaml) ──
    aliases = {
        "glm-4.5": ("THUDM/GLM-4-32B-0414", "GLM 4.5"),
        "glm-4.5-air": ("THUDM/GLM-4-9B-0414", "GLM 4.5 Air"),
        "glm-5": ("THUDM/GLM-Z1-32B-0414", "GLM 5"),
        "glm-5-turbo": ("THUDM/GLM-Z1-9B-0414", "GLM 5 Turbo"),
        "deepseek-r1": ("deepseek-ai/DeepSeek-R1", "DeepSeek R1"),
        "deepseek-v3": ("deepseek-ai/DeepSeek-V3", "DeepSeek V3"),
        "kimi-k2.6": ("moonshotai/Kimi-VL-A3B-Thinking", "Kimi K2.6"),
    }
    for alias, (target, display) in aliases.items():
        if target in MODEL_REGISTRY:
            MODEL_REGISTRY[alias] = {**MODEL_REGISTRY[target], "display_name": display}

_register_models()

# ─── Tor & Machine ID ──────────────────────────────────────────────────────────

def get_machine_id() -> str:
    try:
        if MACHINE_ID_FILE.exists():
            return MACHINE_ID_FILE.read_text().strip()
    except:
        pass
    return rotate_machine_id()

def rotate_machine_id() -> str:
    MACHINE_ID_FILE.parent.mkdir(parents=True, exist_ok=True)
    new_id = "".join(random.choices(string.hexdigits[:16], k=32))
    MACHINE_ID_FILE.write_text(new_id)
    logger.info(f"Rotated machine ID: {new_id}")
    return new_id

async def rotate_tor_ip():
    try:
        proc = await asyncio.create_subprocess_shell(
            "sudo systemctl reload tor 2>/dev/null || sudo systemctl restart tor 2>/dev/null",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        await asyncio.wait_for(proc.communicate(), timeout=10)
        await asyncio.sleep(2)
        logger.info("Tor circuit rotated")
    except Exception as e:
        logger.warning(f"Tor rotation failed: {e}")

# ─── HTTP Client ───────────────────────────────────────────────────────────────

class TorHTTPClient:
    def __init__(self):
        self._client: Optional[httpx.AsyncClient] = None

    async def get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                proxy=f"socks5://{TOR_SOCKS5}",
                timeout=httpx.Timeout(120.0, connect=30.0),
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=5),
            )
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()

tor_client = TorHTTPClient()

# ─── Rate Limit ────────────────────────────────────────────────────────────────

rate_limit_tracker = {}

async def handle_rate_limit(model: str):
    now = time.time()
    tracker = rate_limit_tracker.get(model, {"last_429": 0, "rotation_count": 0})
    if now - tracker["last_429"] < 300:
        tracker["rotation_count"] += 1
        if tracker["rotation_count"] % 3 == 0:
            await rotate_tor_ip()
        rotate_machine_id()
    tracker["last_429"] = now
    rate_limit_tracker[model] = tracker

# ─── API Key Resolution ───────────────────────────────────────────────────────

def get_api_key(provider: str) -> str:
    if provider == "openrouter":
        return OPENROUTER_API_KEY
    elif provider == "siliconflow":
        return SILICONFLOW_API_KEY
    elif provider == "groq":
        return GROQ_API_KEY
    return ""

# ─── Handlers ──────────────────────────────────────────────────────────────────

async def handle_models(request: web.Request) -> web.Response:
    models_list = []
    for model_id, info in sorted(MODEL_REGISTRY.items()):
        models_list.append({
            "id": model_id,
            "object": "model",
            "created": int(time.time()),
            "owned_by": info.get("owned_by", "bridge"),
        })
    return web.Response(text=json.dumps({"object": "list", "data": models_list}, indent=2), content_type="application/json")

async def handle_chat_completions(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception as e:
        return web.Response(text=json.dumps({"error": {"message": f"Invalid JSON: {e}"}}), status=400, content_type="application/json")

    model = body.get("model", "")
    model_info = MODEL_REGISTRY.get(model)

    if not model_info:
        # Fallback: try to use OpenRouter directly with the model name
        if OPENROUTER_API_KEY:
            model_info = {"provider": "openrouter", "provider_model_id": model, "display_name": model, "owned_by": "openrouter"}
            MODEL_REGISTRY[model] = model_info  # Cache it
        else:
            return web.Response(text=json.dumps({"error": {"message": f"Model '{model}' not found"}}), status=404, content_type="application/json")

    provider_name = model_info["provider"]
    provider = PROVIDERS[provider_name]
    provider_model_id = model_info["provider_model_id"]
    api_key = get_api_key(provider_name)

    if not api_key and provider_name in ("openrouter", "siliconflow", "groq"):
        # Return helpful error
        key_urls = {"openrouter": "https://openrouter.ai/keys", "siliconflow": "https://cloud.siliconflow.cn", "groq": "https://console.groq.com/keys"}
        return web.Response(
            text=json.dumps({"error": {"message": f"API key required for {provider_name}. Get a free key at {key_urls.get(provider_name, '')}"}}),
            status=401, content_type="application/json"
        )

    upstream_body = {**body, "model": provider_model_id}
    upstream_body.pop("user", None)
    machine_id = get_machine_id()
    upstream_body["user"] = f"bridge-{machine_id[:8]}"

    headers = {
        "Content-Type": "application/json",
        provider["auth_header"]: f"{provider['auth_prefix']}{api_key}",
    }
    headers.update(provider.get("extra_headers", {}))
    if provider_name == "openrouter":
        headers["X-Machine-Id"] = machine_id

    upstream_url = f"{provider['base_url']}/chat/completions"
    is_stream = body.get("stream", False)

    logger.info(f"Routing: {model} -> {provider_name}/{provider_model_id} (stream={is_stream})")

    try:
        client = await tor_client.get_client()

        if is_stream:
            async with client.stream("POST", upstream_url, json=upstream_body, headers=headers) as resp:
                if resp.status_code == 429:
                    await handle_rate_limit(model)
                    error_text = await resp.aread()
                    return web.Response(text=error_text.decode(), status=429, content_type="application/json")
                if resp.status_code >= 400:
                    error_text = await resp.aread()
                    return web.Response(text=error_text.decode(), status=resp.status_code, content_type="application/json")

                stream_resp = web.StreamResponse(
                    status=200,
                    headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache"},
                )
                await stream_resp.prepare(request)
                async for chunk in resp.aiter_bytes():
                    await stream_resp.write(chunk)
                await stream_resp.write_eof()
                return stream_resp
        else:
            resp = await client.post(upstream_url, json=upstream_body, headers=headers)
            if resp.status_code == 429:
                await handle_rate_limit(model)
            return web.Response(text=resp.text, status=resp.status_code, content_type="application/json")

    except httpx.TimeoutException:
        return web.Response(text=json.dumps({"error": {"message": "Request timed out"}}), status=504, content_type="application/json")
    except Exception as e:
        logger.error(f"Error: {e}")
        return web.Response(text=json.dumps({"error": {"message": str(e)}}), status=500, content_type="application/json")

async def handle_health(request: web.Request) -> web.Response:
    machine_id = get_machine_id()
    configured = []
    if OPENROUTER_API_KEY: configured.append("openrouter")
    if SILICONFLOW_API_KEY: configured.append("siliconflow")
    if GROQ_API_KEY: configured.append("groq")
    return web.Response(
        text=json.dumps({
            "status": "ok",
            "models": len(MODEL_REGISTRY),
            "tor_proxy": TOR_SOCKS5,
            "machine_id": machine_id[:8],
            "configured_providers": configured,
            "needed_keys": {
                "openrouter": "https://openrouter.ai/keys (free, no CC)",
                "siliconflow": "https://cloud.siliconflow.cn (free, no CC)",
                "groq": "https://console.groq.com/keys (free, no CC)",
            },
        }, indent=2), content_type="application/json",
    )

async def handle_rotate(request: web.Request) -> web.Response:
    await rotate_tor_ip()
    new_id = rotate_machine_id()
    return web.Response(text=json.dumps({"status": "rotated", "machine_id": new_id}), content_type="application/json")

# ─── App ───────────────────────────────────────────────────────────────────────

async def on_startup(app):
    logger.info(f"Bridge API v2 on {BRIDGE_HOST}:{BRIDGE_PORT}")
    logger.info(f"Tor SOCKS5: {TOR_SOCKS5}")
    logger.info(f"Models: {len(MODEL_REGISTRY)}")
    configured = []
    if OPENROUTER_API_KEY: configured.append(f"openrouter({OPENROUTER_API_KEY[:8]}...)")
    if SILICONFLOW_API_KEY: configured.append(f"siliconflow({SILICONFLOW_API_KEY[:8]}...)")
    if GROQ_API_KEY: configured.append(f"groq({GROQ_API_KEY[:8]}...)")
    logger.info(f"Providers: {configured or 'NONE - API keys needed!'}")

async def on_cleanup(app):
    await tor_client.close()

def create_app():
    app = web.Application()
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    app.router.add_get("/v1/models", handle_models)
    app.router.add_post("/v1/chat/completions", handle_chat_completions)
    app.router.add_get("/models", handle_models)
    app.router.add_post("/chat/completions", handle_chat_completions)
    app.router.add_get("/health", handle_health)
    app.router.add_post("/rotate", handle_rotate)
    return app

async def main():
    app = create_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, BRIDGE_HOST, BRIDGE_PORT)
    await site.start()
    logger.info(f"Bridge API v2 listening on http://{BRIDGE_HOST}:{BRIDGE_PORT}")
    while True:
        await asyncio.sleep(3600)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutting down...")
