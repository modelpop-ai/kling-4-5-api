# Kling 4.5 Preview Video API SDK & CLI — 1080P 4–45s Long Takes (`kling-4-5-api`)

Minimal, zero-dependency **Python** and **Node.js 18+** CLI & SDK for **Kling 4.5 Preview (`kling-4.5-preview`)** — native **`1080P` (`1920×1080`)**, **`4–45` second continuous single-pass shots**, synchronized **44.1 kHz stereo audio**, and `start_image_url` / `end_image_url` keyframe control over OpenAI-compatible `POST /v1/videos` at a flat **`$0.149/s`** (**24% below official/fal promo & 39% below official list**), with `Idempotency-Key` retry protection and automatic **`$0` refunds on failed renders**.

- **Full Audited Comparison Guide (EN + ZH):** https://modelpop.dev/blog/seedance-2-6-vs-kling-4-5-api-pricing-guide-2026
- **Live Pricing & Calculator (`GET /api/pricing`):** https://modelpop.dev/pricing/kling-4.5-preview
- **30-Day Public `$0` Failure Refund Telemetry:** https://modelpop.dev/api/public/reliability
- **Open-Source Daily Pricing Tracker:** [modelpop-ai/benchmarks](https://github.com/modelpop-ai/benchmarks) · [Hugging Face Space](https://huggingface.co/spaces/modelpop-ai/multimodal-ai-api-pricing-2026)

---

## Live Audited Pricing Comparison (`2026-12-19` — 4 Days Post-Launch)

| Provider | Resolution & Audio | Per-Second Rate | 5s Clip | 15s Continuous Take | 45s One-Take | Savings vs Market |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **ModelPop AI (`kling-4.5-preview`)** | **Native `1080P` + Stereo Audio** | **`$0.149/s`** flat | **`$0.745`** (`~13`/`$10`) | **`$2.235`** | **`$6.705`** | **`-24%` vs Official/fal Promo · `-39%` vs List** |
| Kling Official / fal.ai Promo (`1080P`) | `1080P` + Native Audio | `$0.197/s` | `$0.985` | `$2.955` | `$8.865` | Official promo baseline |
| Kling Official List (`1080P`) | `1080P` + Native Audio | `$0.246/s` | `$1.230` | `$3.690` | `$11.070` | Standard list baseline |

*`$0/month` subscription · `0%` top-up fee (`$5` min prepaid via Waffo Pancake MoR — Card / Apple Pay / Google Pay / Alipay / WeChat Pay & local wallets; consumed API credits are non-refundable, remaining unused prepaid balance refundable within 14 days) · **2-tier cross-site redundancy** · Native `1080P` only (no low-res 480p filler).*

---

## Copy-Ready `cURL` — 45s Native `1080P` One-Take (`$6.705` vs `$8.87–$11.07`)

```bash
curl -sS -X POST https://modelpop.dev/v1/videos \
  -H "Authorization: Bearer $MODELPOP_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: kling45-45s-$(date +%s)" \
  -d '{
    "model": "kling-4.5-preview",
    "prompt": "Continuous 45-second single-take Steadicam shot gliding from a misty Kyoto bamboo path into a warm lantern-lit teahouse kitchen, panning past a steaming cast-iron kettle and out onto a rain-kissed moss garden; natural gravel footsteps, boiling water hiss, soft bamboo rustle, and distant temple bell.",
    "duration": 45,
    "resolution": "1080P",
    "aspect_ratio": "16:9",
    "generate_audio": true
  }'
```

Poll `GET https://modelpop.dev/v1/videos/<id>` every `15` seconds (`>= 20 min` client timeout) until `status` is `completed`, then download `video_url` (or `GET /v1/videos/<id>/content`). Add optional `"start_image_url"` and `"end_image_url"` (public `https://` URLs) for keyframe-guided transitions.

---

## Multi-Tier Queue Positioning (Why It's 24%–39% Cheaper)

ModelPop's **`kling-4.5-preview`** route runs on **2-tier cross-site redundancy** optimized for production video pipelines:
- **Typical render time:** **`~5 minutes`** (`8–15 minutes` during evening peaks or 15–45s continuous shots).
- **Best fit:** Automated batch pipelines (n8n, ComfyUI, YouTube/ad creatives, storyboard renders, overnight runs) where saving `$2.16–$4.36` on every 45s 1080P take matters far more than sub-minute live preview latency.
- **Built-in SDK defaults:** Polls every `15s` with a **`1200s` (20-minute) bounded timeout** (`--timeout` on both Python & Node CLIs), attaches `60s` per-request timeouts, retries transient `429/5xx`, socket timeouts, TCP resets (`ECONNRESET`), and non-JSON poll responses, attaches a deterministic `Idempotency-Key` (`24h` `$0` replay), and strips `Authorization: Bearer` on third-party CDN downloads.

---

## Built-In `$0` Pre-Flight Guardrails (Aligned 1:1 with Production MCP `v1.1.10`)

1. **Integer Duration Only (`4..45`):** Rejects durations outside `4..45` seconds pre-flight (`$0` charged).
2. **Prompt Length Guard (`≤ 2,500` chars):** Validates prompt length pre-flight before hitting the API.
3. **Start/End Keyframe Dependency & HTTPS Guard:** Rejects `end_image_url` without `start_image_url` and enforces public `https://` URLs on both fields (rejects inline `data:` base64 pre-flight).

---

## Quick Start — Python (Zero Dependencies Beyond Stdlib)

```bash
export MODELPOP_API_KEY="sk-your-key"   # Create at https://modelpop.dev ($5 min prepaid)

# 1. Text-to-Video (15s continuous 1080P one-take + stereo audio = $2.235 vs $2.955–$3.69)
python kling45.py \
  --prompt "Continuous 15-second Steadicam shot gliding from a misty Kyoto bamboo path into a warm lantern-lit teahouse, crisp gravel footsteps, rustling bamboo leaves, and quiet wind chimes" \
  --duration 15 \
  --ratio 16:9 \
  --out kyoto_teahouse_15s.mp4

# 2. First-Frame + Last-Frame Guided 1080P Transition
python kling45.py \
  --prompt "Smooth crane rise pulling back from the ceramic espresso cup on the table to reveal the sunlit coastal cafe outside" \
  --duration 8 \
  --start-image "https://example.com/espresso-start.png" \
  --end-image "https://example.com/cafe-end.png" \
  --out cafe_transition.mp4
```

## Quick Start — Node.js 18+ (Zero Dependencies)

```bash
export MODELPOP_API_KEY="sk-your-key"

node kling45.mjs \
  --prompt "Single continuous 20-second drone shot following a vintage red train curving across an alpine stone viaduct at golden hour, realistic rail clatter and mountain wind" \
  --duration 20 \
  --ratio 16:9 \
  --out alpine_train_20s.mp4
```

---

## Ecosystem Integrations (All MIT Open-Source)

- **Hosted Remote HTTP MCP (`https://modelpop.dev/mcp`, `v1.1.10` · `mcptry 100/100`, `#1` in Design & Creative) & npm Server:** https://github.com/modelpop-ai/modelpop-mcp-server
- **Agent Skills (`npx skills add modelpop-ai/skills`, `v1.2.3`):** https://github.com/modelpop-ai/skills
- **ComfyUI Manager (Official 1-Click Install, `v1.0.3`) & n8n Node (`v1.0.6`):** https://github.com/modelpop-ai/comfyui-modelpop · https://github.com/modelpop-ai/n8n-nodes-modelpop
- **Companion Zero-Dependency SDKs:** [`claude-opus-5-6-api`](https://github.com/modelpop-ai/claude-opus-5-6-api) · [`gpt-6-3-astra-api`](https://github.com/modelpop-ai/gpt-6-3-astra-api) · [`seedance-2-6-api`](https://github.com/modelpop-ai/seedance-2-6-api) · [`minimax-h3-api`](https://github.com/modelpop-ai/minimax-h3-api) · [`magi-2-api`](https://github.com/modelpop-ai/magi-2-api) · [`happywan-api`](https://github.com/modelpop-ai/happywan-api) · [`midjourney-rest-api`](https://github.com/modelpop-ai/midjourney-rest-api) · [`nano-banana-3-api`](https://github.com/modelpop-ai/nano-banana-3-api)

## Run Unit Tests (Zero External Dependencies)

```bash
python3 -m unittest discover -s . -p "test_*.py" -v
node --test test_kling45.mjs
```

## License

MIT
