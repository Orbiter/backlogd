"""Post-run verification and stage-decision heuristics."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from backlogd.runner import AgentRunRecord
from backlogd.tickets import TicketDocument


SECTION_PATTERN = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
VERDICT_TYPES = {"verified", "needs-more-work", "failed", "requires-moderation"}


@dataclass(slots=True)
class VerificationVerdict:
    """Structured post-run decision for one autonomous attempt."""

    run_id: str
    ticket_id: str
    verdict: str
    recommended_stage: str
    rationale: str
    evidence: dict[str, object]


def verify_agent_run(
    ticket: TicketDocument,
    run: AgentRunRecord,
    *,
    validation_commands: list[str] | None = None,
) -> VerificationVerdict:
    """Evaluate a captured agent run and recommend the next ticket stage."""
    ticket_id = str(ticket.metadata.get("id", ""))
    acceptance_criteria = _section_text(ticket.body, "Acceptance Criteria")
    evidence = {
        "run_outcome": run.outcome,
        "exit_code": run.exit_code,
        "timed_out": run.timed_out,
        "validation_commands": validation_commands or [],
        "acceptance_criteria_present": bool(acceptance_criteria),
        "stdout_present": bool(run.stdout.strip()),
        "stderr_present": bool(run.stderr.strip()),
    }

    if run.timed_out:
        return VerificationVerdict(
            run_id=run.run_id,
            ticket_id=ticket_id,
            verdict="requires-moderation",
            recommended_stage="gate",
            rationale="The agent run timed out and needs moderator review before continuation.",
            evidence=evidence,
        )
    if not run.success:
        return VerificationVerdict(
            run_id=run.run_id,
            ticket_id=ticket_id,
            verdict="failed",
            recommended_stage="sprint",
            rationale="The agent run failed, so the ticket should stay in sprint for follow-up work.",
            evidence=evidence,
        )
    if not acceptance_criteria or not run.stdout.strip():
        return VerificationVerdict(
            run_id=run.run_id,
            ticket_id=ticket_id,
            verdict="needs-more-work",
            recommended_stage="sprint",
            rationale="Verification evidence is incomplete, so the ticket should remain in sprint.",
            evidence=evidence,
        )
    return VerificationVerdict(
        run_id=run.run_id,
        ticket_id=ticket_id,
        verdict="verified",
        recommended_stage="ready",
        rationale="The run succeeded and produced explicit evidence against the ticket acceptance criteria.",
        evidence=evidence,
    )


def persist_verification_verdict(
    state_root: str | Path,
    run_id: str,
    verdict: VerificationVerdict,
) -> Path:
    """Persist a verification verdict for later operator inspection."""
    verdict_root = Path(state_root) / "verification"
    verdict_root.mkdir(parents=True, exist_ok=True)
    path = verdict_root / f"{run_id}.json"
    path.write_text(json.dumps(asdict(verdict), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load_verification_verdict(path: str | Path) -> VerificationVerdict:
    """Load a previously persisted verification verdict."""
    return VerificationVerdict(**json.loads(Path(path).read_text(encoding="utf-8")))


def _section_text(body: str, title: str) -> str:
    matches = list(SECTION_PATTERN.finditer(body))
    for index, match in enumerate(matches):
        if match.group(1).strip() != title:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        return body[start:end].strip()
    return ""
