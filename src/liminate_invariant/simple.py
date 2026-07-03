"""simple() -- the quick-start on-ramp, not the recommended integration.

The structured (AgentTask -> AgentResponse) interface exists because
prompt-string serialization discards machine-readable failure identity.
Wrap a plain string-in/string-out function with simple() to get moving
fast; prefer the structured interface for production integrations.
"""

from __future__ import annotations

from typing import Callable

from .types import AgentResponse, AgentTask

_ENVELOPE_ADDITIVE_KEYS = frozenset({"claim", "line", "status", "message", "failure_type"})


def _render_prompt(task: AgentTask) -> str:
    lines = [task.contract]
    if task.failures:
        lines.append("")
        lines.append(f"Cycle {task.cycle} failures:")
        for f in task.failures:
            lines.append(f"- claim: {f.get('claim')}")
            lines.append(f"  failure_type: {f.get('failure_type', f.get('status'))}")
            lines.append(f"  message: {f.get('message')}")
            for key in sorted(f.keys() - _ENVELOPE_ADDITIVE_KEYS):
                lines.append(f"  {key}: {f[key]}")
    return "\n".join(lines)


def simple(fn: Callable[[str], str], *, source: str) -> Callable[[AgentTask], AgentResponse]:
    def _adapter(task: AgentTask) -> AgentResponse:
        output = fn(_render_prompt(task))
        return AgentResponse(claims={source: output})

    return _adapter
