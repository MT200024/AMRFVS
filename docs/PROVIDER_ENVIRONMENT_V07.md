# Provider environment migration

v0.3 uses the protected GitHub environment `ai-reasoning`. The v0.7 acceptance provider job now selects the same environment, checks the existing repository master enable variable and respects the existing per-provider free-account attestations. It does not move or expose any secrets, change deployment branch protections, or execute external model code.

The existing environment variables are:
- AMRFVS_GEMINI_FREE_ACCOUNT
- AMRFVS_OPENROUTER_FREE_ACCOUNT

The repository variable AMRFVS_FREE_REASONING_ENABLED gates the job. Secret names remain GEMINI_API_KEY and OPENROUTER_API_KEY. The v0.7 adapter additionally requires AMRFVS_GEMINI_FREE_ONLY=true only after the operator confirms billing is disabled for the Gemini API project, and AMRFVS_GEMINI_FREE_MODEL set to an eligible model ID. The old free-account assertion alone does not prove billing is disabled. OpenRouter automatically selects a zero-priced :free variant if no model is configured, with paid fallback disabled.

If the environment restricts deployments to development-v0.3, the owner must explicitly authorize development-v0.7 if desired. Do not broaden the environment to all branches. The separate local knowledge job uses no credentials. The provider job uses a fixed public arithmetic exercise only. It records key presence booleans, free-account gates, provider statuses and usage receipts, never key values. No manuscript data is sent.
