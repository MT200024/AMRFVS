# Free AI reasoning (public benchmark only)

## What is implemented

- Groq: `openai/gpt-oss-120b` at the standard chat-completions endpoint.
- Gemini: `gemini-3-flash-preview` via generateContent.
- OpenRouter: `openrouter/free` with zero prompt/completion/request price caps, no paid fallback.
- DeepSeek-Prover-V2: offline structured-proposal import, not a hosted inference service.
- Exact existing theorem types, bounded proof-plan grammar and separate credential-free Lean replay.
- At most nine hosted requests per campaign (three fixed public targets per configured provider). Stops a provider on errors or rejected responses. No retries. This is a per-run limit, not an account-wide daily counter.

## One-time account and GitHub configuration

Do not put keys in chats, files, repository variables, or logs. Use only dedicated free-only accounts/projects with billing disabled; do not add payment methods, credits or paid BYOK routing. If the account is on a paid tier, do not enable it. AMRFVS cannot independently establish Groq/Gemini account billing state from the completion API.

1. Create free keys at https://console.groq.com/keys, https://aistudio.google.com/apikey and https://openrouter.ai/keys. One provider is enough to begin.
2. In AMRFVS Settings > Environments, create `ai-reasoning`. Restrict deployment branches to exactly `development-v0.3`; review the workflow before putting secrets there. Enable protection rules where supported. This workflow never uses secrets on pull requests.
3. Add environment secrets `GROQ_API_KEY`, `GEMINI_API_KEY`, and/or `OPENROUTER_API_KEY`.
4. Add matching environment variables `AMRFVS_GROQ_FREE_ACCOUNT=true`, `AMRFVS_GEMINI_FREE_ACCOUNT=true`, and/or `AMRFVS_OPENROUTER_FREE_ACCOUNT=true` only after confirming no billing is enabled.
5. Add repository variable `AMRFVS_FREE_REASONING_ENABLED=true` only after reviewing the deployment branch and confirming free-only account setup.
6. Trigger a new reviewed push to development-v0.3 touching config/free-reasoning-activation.json, or use workflow_dispatch when that workflow is available on the default branch. No merge is authorized by this guide. A new push is needed after configuration; the earlier test run cannot establish live access.

To disable, set the repository variable to false and remove environment secrets. Do not enable additional paid services. Free limits and models may change; check provider documentation before enabling. No guarantees of provider availability or zero cost if accounts are later upgraded. Never send private research, including to free-tier services that may retain inputs.

## Evidence

The generate job uploads validated JSON proof plans, not raw response code. The verify job has no provider secrets, checks exact existing formal types and the strict axiom allowlist, and saves evidence. A successful run may contain zero verified proofs. Proof candidates are not automatically installed into the original manuscript library. Manuscript fidelity remains independently required.

DeepSeek can supply the same structured JSON plan using a separately authorized runtime; AMRFVS does not download or execute its weights automatically. See https://github.com/deepseek-ai/DeepSeek-Prover-V2. Use `python -m amrfvs.free_reasoning import-deepseek --task smoke --input plan.json --output state/deepseek-proposals` to prepare a proposal for the credential-free replay path. The runtime and cost remain outstanding.

The first benchmark is deliberately small: Nat.add_zero smoke, smooth geometrically reduced fibers, and function-field functoriality. This is not yet an unrestricted recursive proof synthesis engine.
