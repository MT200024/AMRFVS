# AMRFVS platform release candidate v1.2

This development line is independent of individual research manuscripts. It
integrates the validated v0.8 generic supervisor with staged capabilities;
the production release pin is deliberately unchanged.

## Versioned acceptance gates
- v0.8: durable, fair multi-project supervision over standalone and Lake queues.
- v0.9: constrained proof-operation plans with actual Lean replay; live agents
  use three immutable public fixtures only. Failed-plan repair sends a finite
  diagnostic category, never unpublished content. Free-tier guards remain.
- v1.0: persistent foreground service and localhost read-only dashboard.
  GitHub-hosted pilot persists two public synthetic queues and reports to
  system/platform-state. Default-branch workflow registration is a separate
  reviewed change. Private registries are never published by this pilot.
- v1.1: exact bounded affine discovery, separate held-out counterexamples,
  and independent Lean replay of a generated integer identity. No novelty claim.
- v1.2: replay-gated public proof dataset, disjoint train/held-out theorem
  families, locally learned smoothed strategy rankings. No neural model
  fine-tuning, Tinker training, or paid/external training.

## Run locally
Use a registry matching the project_supervisor schema and trusted initialized
proof queues. The registry contains relative paths and an explicit zero-spend
policy. Keep state outside research checkouts. From the AMRFVS repository:

```
python -m amrfvs.portfolio_service --registry /path/to/registry.json --state /path/to/portfolio-reports --trusted --interval 60
python -m amrfvs.dashboard_server --state /path/to/portfolio-reports --port 8765
```

The service runs while its host process is alive; install it with an approved
operating-system service manager for automatic restart. The dashboard is
available on 127.0.0.1:8765 while the dashboard process is running. Do not bind
private reports to a public address. A registry revision requires a new
supervisor state directory. The current service cannot invent faithful new
manuscript targets or retry beyond the proof engines' reviewed budgets.

Public hosted status is separate from private research:
https://github.com/MT200024/AMRFVS/tree/system/platform-state/platform-state

## Remaining acceptance requirements
Live AI planning and repair must be assessed per provider and theorem.
The constrained grammar is not arbitrary Lean synthesis, and is not yet
integrated with every registered project's proof queue. A separate isolation
and exact-type audit is needed before supporting unrestricted model code.
Public dashboard hosting via GitHub Pages requires repository configuration
and explicit publication review. Local strategy learning is experimental;
larger licensed, replayed datasets and domain-held-out evaluation must precede
any specialized neural training. No automatic merge to main or modification
of a research manuscript is authorized by these workflows.
