"""LLM helpers. The LLM only writes text; it never decides which actions run."""
from __future__ import annotations

import os

from .models import Incident


class AnthropicLLM:
    """Optional. Needs `pip install anthropic` and ANTHROPIC_API_KEY."""

    def __init__(self, model: str = "claude-haiku-5-5"):
        import anthropic  # imported lazily so the core has no dependencies
        self.client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self.model = model

    def complete(self, prompt: str) -> str:
        msg = self.client.messages.create(
            model=self.model, max_tokens=300, messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text


def template_summary(inc: Incident) -> str:
    d = inc.diagnosis
    steps = ", ".join(f"{r.action}({'ok' if r.ok else 'FAILED'})" for r in inc.results) or "none"
    t = inc.seconds_to_recover
    took = f"{t:.2f}s" if t is not None else "n/a"
    return (f"[{inc.anomaly.service}] {d.failure.value if d else 'undiagnosed'} "
            f"(confidence {d.confidence if d else 0}). Actions: {steps}. "
            f"{'Resolved' if inc.resolved else 'NOT resolved'} in {took}.")


class Summarizer:
    """Uses the LLM when given one, and falls back to the template on any error."""

    def __init__(self, llm=None):
        self.llm = llm

    def summarize(self, inc: Incident) -> str:
        base = template_summary(inc)
        if not self.llm:
            return base
        try:
            return self.llm.complete(
                "Write a 2-sentence incident report for an on-call engineer from these facts. "
                "Do not add facts.\n" + base
            ).strip()
        except Exception:
            return base

    def suggest_playbook(self, inc: Incident) -> str:
        """Advisory text only, for failures the playbooks do not cover."""
        if not self.llm:
            return "No playbook for this failure; escalate to a human."
        try:
            return self.llm.complete(
                f"Suggest manual next steps for: {inc.anomaly.detail} on {inc.anomaly.service}."
            ).strip()
        except Exception:
            return "No playbook for this failure; escalate to a human."
