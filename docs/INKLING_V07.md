# Inkling 2 Small — phase 1 provider integration

The v0.7 protected provider job can now run a third independent strategy agent:
`thinkingmachines/inkling-2-small:free` via the existing OpenRouter credential.
No new API key is required. No paid fallback, no model substitution, one
inference attempt, catalog zero-price validation, and bounded output apply.

## Owner activation

Read the model notice and applicable free research API terms first:
- https://openrouter.ai/thinkingmachines/inkling-2-small:free
- https://thinkingmachines.ai/legal/tml-free-research-api-tier-terms-of-service.pdf

The free service may retain prompts and responses for model improvement.
Only if you agree to the terms, create an environment variable in GitHub
Settings > Environments > ai-reasoning > Environment variables:
`AMRFVS_INKLING_TERMS_ACCEPTED=true`. The existing repository master gate
`AMRFVS_FREE_REASONING_ENABLED=true`, environment free-account attestation
`AMRFVS_OPENROUTER_FREE_ACCOUNT=true`, and `OPENROUTER_API_KEY` secret
must also be present. Do not change branch protection or expose the key.
Re-run the v0.7 provider job after setting the variable.

The adapter permits only the exact built-in synthetic natural-number exercise
and its reviewed strategy labels. No manuscript, private source, personal
data, or arbitrary diagnostics can be submitted by this adapter. Generic
OpenRouter selection excludes Thinking Machines models to prevent bypassing
the opt-in. Free-account quotas are shared with other OpenRouter calls.

Look for the `inkling` receipt in the v07-public-provider-receipts artifact.
`accepted_strategy` means a model response matched a local strategy label,
not that a theorem was formally certified. A skipped or provider-error receipt
does not demonstrate live inference. No provider-generated code is executed.
The validated v0.6 local proof engine and mathematical audit policy remain
unchanged. Extending to reviewed public research targets and kernel replay is
a separate phase; unpublished manuscripts remain excluded.
