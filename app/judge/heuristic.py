"""Rule-based judge for semantic-cache candidates."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re

NEGATION_MARKERS = frozenset({"not", "never", "no", "nothing", "without", "avoid", "refuse", "decline"})
BOUND_WORDS = frozenset({"within", "after", "before", "under", "over", "less", "more", "at least", "at most"})
CONSTRAINT_KEYWORDS = frozenset({"damaged", "defective", "gift", "international", "sale", "opened", "used", "accessories", "approval", "packing", "delivered", "delivery", "shipping", "label", "card", "order number"})
INTENT_CLASSES = {
    "eligibility": ("can i", "am i", "may i", "eligible"),
    "status": ("has my", "where is my", "status of", "been processed"),
    "how_to": ("how do i", "how can i", "where can i", "what do i need"),
    "timing": ("when", "how long", "how soon", "what delivery time"),
    "policy": ("what is", "which", "are", "do i"),
}


@dataclass(frozen=True)
class JudgeResult:
    same_intent: bool
    constraints_match: bool
    answer_is_reusable: bool
    reason: str
    decision: str

    def to_dict(self) -> dict[str, bool | str]:
        """Return the judge's stable JSON schema."""
        return asdict(self)


class HeuristicJudge:
    """Accept only question pairs that pass every conservative rule."""

    def evaluate(self, incoming_query: str, cached_query: str, cached_answer: str) -> JudgeResult:
        """Judge whether the cached answer can answer the incoming query."""
        del cached_answer  # The interface deliberately exposes it for later judges.
        checks = (
            ("asymmetric_negation", self._negation_mismatch(incoming_query, cached_query)),
            ("number_or_duration_mismatch", self._number_mismatch(incoming_query, cached_query)),
            ("bound_word_mismatch", self._bound_mismatch(incoming_query, cached_query)),
            ("constraint_keyword_mismatch", self._constraint_mismatch(incoming_query, cached_query)),
            ("intent_class_mismatch", self._intent_mismatch(incoming_query, cached_query)),
        )
        reason = next((name for name, failed in checks if failed), "accepted")
        same_intent = not any(failed for name, failed in checks if name == "intent_class_mismatch")
        constraints_match = not any(failed for name, failed in checks if name != "intent_class_mismatch")
        accepted = same_intent and constraints_match
        return JudgeResult(same_intent, constraints_match, accepted, reason, "accept" if accepted else "reject")

    @staticmethod
    def _words(text: str) -> set[str]:
        return set(re.findall(r"[a-z]+", text.lower()))

    def _negation_mismatch(self, left: str, right: str) -> bool:
        return bool(self._words(left) & NEGATION_MARKERS) != bool(self._words(right) & NEGATION_MARKERS)

    @staticmethod
    def _numbers(text: str) -> set[str]:
        return set(re.findall(r"\b\d+(?:\.\d+)?\b", text.lower()))

    def _number_mismatch(self, left: str, right: str) -> bool:
        return self._numbers(left) != self._numbers(right) and bool(self._numbers(left) or self._numbers(right))

    def _bound_mismatch(self, left: str, right: str) -> bool:
        def found(text: str) -> set[str]:
            lower = text.lower()
            return {word for word in BOUND_WORDS if word in lower}
        return found(left) != found(right)

    def _constraint_mismatch(self, left: str, right: str) -> bool:
        return (self._words(left) & CONSTRAINT_KEYWORDS) != (self._words(right) & CONSTRAINT_KEYWORDS)

    def _intent(self, text: str) -> str | None:
        lower = text.lower()
        for intent, markers in INTENT_CLASSES.items():
            if any(marker in lower for marker in markers):
                return intent
        return None

    def _intent_mismatch(self, left: str, right: str) -> bool:
        return self._intent(left) != self._intent(right)
