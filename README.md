# liminate-invariant

Invariant by Liminate. A deterministic claim-verification correction harness for AI agents, built on `liminate.run()`: it hosts an agent behind a callable, runs a Liminate contract against the agent's output each cycle, reads structured failure details off the result stream, feeds them back to the agent, and re-runs until claims verify, stall, or the ground proves unstable. Per-claim status, partial-pass acceptance, and honest escalation (a stall is not the same as flaky ground, and neither is a plain fail) are the point.

```python
import liminate_invariant as invariant

result = invariant.run(contract_text, agent, probes={"build-output": run_build})
```

`agent` is a callable of `AgentTask -> AgentResponse`: it receives the contract text, the current cycle number, and the failure details from the previous cycle, and returns the claims it produced this round. `probes` are optional callables that acquire ground truth directly (test output, a build status, a metric) — Invariant re-acquires and re-samples them each cycle to tell a genuinely unstable measurement (flaky) apart from a claim the agent keeps getting wrong (a stall).

`run()` never writes anything. It proposes a result; the caller decides what to do with it.

## Status vocabulary

Each claim resolves to one of:

- `verified` — passed on the first cycle.
- `corrected` — failed at least once, then passed after the agent revised its claim.
- `escalated` — did not resolve. `escalation_reason` is one of:
  - `"claim will not converge"` — the same failure recurs across consecutive cycles; re-eliciting from the agent isn't fixing it.
  - `"ground will not stabilize"` — the probe-acquired ground itself won't settle into a stable pass or fail.
- `pending` — reserved for a future prediction capability (condition-gated re-check). This build's loop never assigns it.

## Quick start with `simple()`

For a plain string-in/string-out function, skip the structured interface:

```python
import liminate_invariant as invariant

def call_my_agent(prompt: str) -> str:
    ...  # however you talk to your model of choice

agent = invariant.simple(call_my_agent, source="build-status")
result = invariant.run(contract_text, agent)
```

`simple()` serializes the contract and failure details into a single prompt string for you. It's the fast on-ramp — the structured `AgentTask` / `AgentResponse` interface is the recommended integration, since serializing to a prompt string discards machine-readable failure identity that a real integration can use directly.

## What's next

Handler generation (the Narratia layer, which proposes `inherited when` handlers from repeated failures) ships in the next build. This build's `InvariantResult.new_handlers` is always empty — there's nothing for a caller to commit yet.
