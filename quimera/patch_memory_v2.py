"""
Patch Memory v2 — Aprende com sucessos E falhas.

Além de lembrar o que funcionou, armazena:
  - Por que um patch falhou (build, ASan, testes, timeout)
  - Padrão do erro → padrão da falha
  - Para EVITAR gerar o mesmo patch ruim de novo
"""
import json
import os
import hashlib
import re
from dataclasses import dataclass, field
from typing import List, Optional, Dict


@dataclass
class SuccessRecord:
    pattern: str
    fix_type: str
    fix_template: str
    confidence: float
    count: int = 0


@dataclass
class FailureRecord:
    pattern: str
    failure_type: str  # "build", "asan", "tests", "timeout", "no_effect"
    fix_attempted: str
    count: int = 0


class PatchMemoryV2:
    """Aprende com TODOS os resultados."""

    def __init__(self):
        self.successes: List[SuccessRecord] = []
        self.failures: List[FailureRecord] = []
        self._success_file = os.path.join(os.path.dirname(__file__), "patch_memory_success.json")
        self._failure_file = os.path.join(os.path.dirname(__file__), "patch_memory_failure.json")
        self._load()

    def _load(self):
        for filepath, target_list, cls in [
            (self._success_file, self.successes, SuccessRecord),
            (self._failure_file, self.failures, FailureRecord),
        ]:
            if os.path.exists(filepath):
                try:
                    with open(filepath) as f:
                        data = json.load(f)
                    for d in data:
                        target_list.append(cls(**d))
                except Exception:
                    pass

    def _save(self):
        for filepath, target_list in [
            (self._success_file, self.successes),
            (self._failure_file, self.failures),
        ]:
            with open(filepath, 'w') as f:
                json.dump([r.__dict__ for r in target_list], f, indent=2)

    def find_success(self, error_message: str) -> Optional[SuccessRecord]:
        """Find a known working fix for this error."""
        for record in self.successes:
            if self._pattern_match(record.pattern, error_message) and record.confidence >= 0.6:
                return record
        return None

    def should_skip(self, error_message: str, fix_attempt: str) -> bool:
        """Check if this fix was tried before and failed."""
        for record in self.failures:
            if (self._pattern_match(record.pattern, error_message) and
                record.fix_attempted == fix_attempt):
                return record.count >= 2  # Skip after 2 failures
        return False

    def learn_success(self, error_message: str, fix_type: str, fix_template: str):
        """Record a successful fix."""
        normalized = self._normalize(error_message)
        for record in self.successes:
            if record.pattern == normalized:
                record.count += 1
                record.confidence = min(1.0, record.confidence + 0.05)
                self._save()
                return
        
        self.successes.append(SuccessRecord(
            pattern=normalized,
            fix_type=fix_type,
            fix_template=fix_template,
            confidence=0.85,
            count=1,
        ))
        self._save()

    def learn_failure(self, error_message: str, failure_type: str, fix_attempted: str):
        """Record a failed fix so we avoid it next time."""
        normalized = self._normalize(error_message)
        for record in self.failures:
            if record.pattern == normalized and record.fix_attempted == fix_attempted:
                record.count += 1
                self._save()
                return

        self.failures.append(FailureRecord(
            pattern=normalized,
            failure_type=failure_type,
            fix_attempted=fix_attempted,
            count=1,
        ))
        self._save()

    def get_success_rate(self) -> float:
        """Overall success rate of stored fixes."""
        total = sum(r.count for r in self.successes)
        if total == 0:
            return 0.0
        return total / (total + sum(r.count for r in self.failures))

    def stats(self) -> Dict:
        """Return memory statistics."""
        return {
            "total_successes": len(self.successes),
            "total_failures": len(self.failures),
            "success_rate": f"{self.get_success_rate():.0%}",
            "top_fixes": [
                {"pattern": r.pattern[:40], "confidence": f"{r.confidence:.0%}", "count": r.count}
                for r in sorted(self.successes, key=lambda x: x.confidence, reverse=True)[:5]
            ],
            "top_failures": [
                {"pattern": r.pattern[:40], "failure": r.failure_type, "count": r.count}
                for r in sorted(self.failures, key=lambda x: x.count, reverse=True)[:5]
            ],
        }

    def _normalize(self, error: str) -> str:
        """Normalize error for pattern matching."""
        e = error.lower()
        e = re.sub(r"'[^']*'", "'NAME'", e)
        e = re.sub(r'[\w/]+\.\w+:\d+', 'FILE:LINE', e)
        e = re.sub(r'0x[0-9a-f]+', '0xADDR', e)
        return e[:80]

    def _pattern_match(self, stored: str, error: str) -> bool:
        """Check if error matches stored pattern."""
        normalized = self._normalize(error)
        stored_words = set(stored.split())
        error_words = set(normalized.split())
        overlap = stored_words & error_words
        return len(overlap) >= max(3, len(stored_words) * 0.4)
