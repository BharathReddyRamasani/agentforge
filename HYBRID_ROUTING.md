# AgentForge native inference

## Operating plan

1. Run existing compilers, contract checks and templates wherever supported. Preserve approvals, checkpoints, browser tests, static analysis and release gates.
2. Try one local candidate for a bounded task with a checkable output. Keep the entire prompt and source intact. Use only the local Ollama HTTP endpoint on IPv4 loopback. No cloud keys, environment proxies, arbitrary model names or redirects are passed to Ollama.
3. Validate the candidate against the agent schema and task checks. On rejection, cancellation takes priority. Otherwise return to the existing free pool with the remaining time. Only outbound cloud attempts reserve cloud capacity.
4. Track route latency, failures and initial acceptance separately from final build success. Broaden eligibility only after checking quality on independent workflows.

## Agent defaults

These are starting preferences for the live development launcher with all current free flags and credentials. Read each row from left to right. Local paths run only for eligible inputs. The first two cloud choices assume idle, healthy routes without prior performance data. Cooldowns, quota, size, task history and provider diversity can change both. The final reserve for regular three-route calls is SandBase DeepSeek Flash free, then its 1214 free alias if the first is unavailable at selection. They share a single reserve slot. Large generation calls may have only two routes.

| Agent | Local path | First cloud preference | Next cloud preference |
|---|---|---|---|
| Requirement analysis | Supported record compiler, otherwise short brief on 1.5B or 3B | Gemini | Groq |
| Planning | Existing deterministic plan where supported, validated local fallback when available | Gemini | Groq |
| Product/UX prototype | Existing local rendering and actions, then bounded custom markup or behavior on 3B | Gemini for ordinary design, Lightning for journeys, Flint for implementation | Cloudflare Coder for ordinary design, Gemini for journeys or implementation |
| Architecture | Existing compiler path for supported records | Gemini | Groq |
| Frontend | Scaffold, deterministic components, small existing-file edits on 3B | Flint | Gemini |
| Backend | Scaffold, small existing-file edits on 3B | Flint | Gemini |
| Database | Existing schema compiler and file generators | Flint | Gemini |
| Integration | Contract checks, custom data-flow review if needed | Groq | Gemini |
| Testing | Baseline tests, small workflow test drafts on 3B, isolated execution | Groq | Gemini |
| Debugging | Existing deterministic fixes, 1.5B or 3B for small diagnoses | Groq | Gemini |
| Review | Required independent review for custom changes | Gemini | Cloudflare Large |
| Security | Static scans and required review | Gemini | Cloudflare Large |
| Documentation | Generated directly from project artifacts | None | None |
| Deployment | Generated deployment files | None | None |

For short PreviewBehavior implementation calls, a healthy fast route (normally Gemini) moves ahead of Flint. Oversized Groq prompts prefer alternative providers. The static agent profiles also contain NVIDIA, additional Groq, Gemini and OpenRouter candidates. A single task does not try every model.

* Gemini uses gemini-3.5-flash-lite. Groq uses qwen/qwen3.8-27b.
* Flint uses OpenRouter recursive/flint-v1.1:free. Lightning uses OpenRouter nvidia/nemotron-3.5-lightning:free.
* Cloudflare Coder uses @cf/qwen/qwen2.5-coder-32b-instruct. Cloudflare Large uses @cf/openai/gpt-oss-120b.
* Local 1.5B and 3B use qwen2.5-coder:1.5b and qwen2.5-coder:3b.

This table describes standard and automatic native mode. Advanced OpenCode uses its existing SDK restrictions. In APP_ENV=production the existing free-provider policy excludes development-only Gemini, Groq and NVIDIA Build routes. Cloudflare, free OpenRouter and SandBase are subject to their own flags and credentials. The native free pool still requires an eligible cloud configuration. This feature does not make arbitrary projects fully offline.

## Local boundaries and recovery

- Both models use a 4,096-token context and a ten-minute keep-alive. Each task gets at most one local attempt. The full rendered prompt must fit 9,000 UTF-8 bytes. A size estimate reduces output capacity for longer prompts. This is a heuristic and cannot guarantee tokenizer fit.
- Short briefs up to 160 bytes use 1.5B. Briefs up to 450 bytes and four lines use 3B above that threshold. Check required fields, feature and flow presence, and keyword coverage. Confirm the resulting analysis because wording overlap does not guarantee correctness.
- One-file debugging at up to 6,000 prompt bytes uses 1.5B. Other eligible diagnoses use 3B. An explicitly configured local GGUF file takes precedence for debugging.
- Only one journey and up to two source files are eligible. Multi-file and repeated correction workloads generally go to cloud. Backend and frontend proposals must edit existing files in the right component. Static source validation and subsequent verification still apply. Large scaffold prompts will often bypass local inference.
- The default caps are 25 seconds and 768 output tokens for 1.5B, 45 seconds and 1,536 tokens for 3B. Shorter task limits win. Queue and inference time reduce the first free-pool budget.
- Workers sharing the same database and signing secret coordinate one expiring GPU lease. The FIFO holds at most eight entries including the active lease, with one outstanding entry per owner. Busy requests wait up to two seconds then use cloud. An expired worker lease can be reclaimed. Cancellation releases the lease. Independent databases, external Ollama clients and replica GPUs need separate capacity planning.
- Transport errors cause a per-model cooldown starting at 15 or 30 seconds, doubling up to 60 or 120 seconds. A malformed response alone leaves the model available. After at least three samples, a decayed penalty of 4.5 or higher pauses that task/model pair for two minutes before another probe.
- Local model output must be treated as untrusted. Eligible failed inputs can still reach configured cloud providers. Do not use hybrid mode for data that must remain local.

## Configuration and verification

Install both model tags with ollama pull. In the root .env set LLM_FREE_ONLY=true, OLLAMA_HYBRID=true and OLLAMA_REPAIR=true. Restart idle workers. Set OLLAMA_HYBRID=false to restore repair-only routing. Set OLLAMA_REPAIR=false and leave LOCAL_REPAIR_GGUF empty as well to disable local model repairs.

From the backend directory, use the following commands in PowerShell. Point DATABASE_URL to the intended worker database before generating reports.

```powershell
python -m pytest -q tests/test_local_router.py tests/test_capacity_routes.py tests/test_free_routing.py
python -m app.agents.llm.benchmark
python -m app.agents.llm.benchmark --html | Set-Content -Encoding utf8 ../tmp/inference.html
```

The HTML dashboard is an offline snapshot. It contains aggregate task and model data only. The project evidence endpoint and completion events show the selected provider for a completed stage. Local acceptance measures initial validation, not downstream correctness.
