"""
Quimera Detection Engine v2 — Juliet-calibrated.
Reescrito para detectar padrões REAIS da Juliet Test Suite.
Foco: CWE476, 416, 415, 401, 121, 122, 124, 126, 127, 190, 369, 457, 590.
"""
import re
from dataclasses import dataclass, field
from typing import List

# Palavras que indicam linha NÃO executável (headers, etc)
SKIP_LINE = re.compile(
    r'^\s*(#|//|/\*|\*|typedef|struct|enum|extern|static\s+(inline|const))'
)


@dataclass
class Issue:
    cwe_id: str
    line: int
    description: str
    confidence: float = 0.8


@dataclass
class DetectionReport:
    issues: List[Issue] = field(default_factory=list)


class DetectionEngine:
    def detect_in_file(self, code: str, path: str, lang: str) -> DetectionReport:
        report = DetectionReport()
        lines = code.split('\n')

        # Build context (funções)
        functions = self._find_functions(lines)

        for i, line in enumerate(lines, 1):
            s = line.strip()
            if SKIP_LINE.match(s) or not s:
                continue

            # ── CWE476: NULL Pointer Dereference ──
            # Padrão: data = NULL; *data = 'X'; (sem NULL check entre)
            self._check_cwe476(line, s, i, lines, report)

            # ── CWE416: Use After Free ──
            # Padrão: free(X); ... X ainda usado sem reassign
            self._check_cwe416(s, i, lines, report)

            # ── CWE415: Double Free ──
            # Padrão: free(X); free(X) sem reassign
            self._check_cwe415(s, i, lines, report)

            # ── CWE401: Memory Leak ──
            # Padrão: malloc sem free em todos os paths
            self._check_cwe401(s, i, lines, report)

            # ── CWE121/122: Buffer Overflow ──
            self._check_buffer_overflow(s, i, report)

            # ── CWE190: Integer Overflow ──
            self._check_cwe190(s, i, report)

            # ── CWE369: Divide by Zero ──
            self._check_cwe369(s, i, report)

        return report

    def _find_functions(self, lines: List[str]) -> List[dict]:
        """Encontra funções e seus escopos."""
        funcs = []
        current = None
        brace_count = 0
        for i, line in enumerate(lines, 1):
            s = line.strip()
            # Detecta início de função
            m = re.match(r'(?:static\s+)?(?:\w+\s+)+\**(\w+)\s*\([^)]*\)\s*\{?', s)
            if m and '{' in s and not s.startswith('#'):
                current = {'name': m.group(1), 'start': i, 'end': 0}
                brace_count = 1
            elif current:
                brace_count += s.count('{') - s.count('}')
                if brace_count == 0:
                    current['end'] = i
                    funcs.append(current)
                    current = None
        return funcs

    def _check_cwe476(self, _line: str, s: str, i: int, lines: List[str], report: DetectionReport):
        """NULL pointer dereference: *ptr after NULL assignment, without NULL check."""
        # Caso compacto: data = NULL; *data = 'X'; na mesma linha ou linhas próximas
        if re.search(r'=\s*NULL', s):
            var_match = re.search(r'(\w+)\s*=\s*NULL', s)
            if var_match:
                var = var_match.group(1)
                # Procura uso do ponteiro nas próximas 3 linhas sem NULL check
                for j in range(i, min(len(lines) + 1, i + 4)):
                    if j - 1 < len(lines):
                        line_j = lines[j - 1]
                        if f'*{var}' in line_j or f'{var}[' in line_j or f'{var}->' in line_j:
                        report.issues.append(Issue(
                            'CWE476', j,
                            f'NULL pointer dereference: {var} is NULL at L{i}, used at L{j}',
                            0.85
                        ))
                        return
        # Caso multilinha: *ptr sem NULL check visível
        if re.search(r'(?:^|\s)\*[a-zA-Z_]\w*\s*=', s) or re.search(r'\w+->', s):
            ctx_start = max(0, i-4)
            ctx = '\n'.join(lines[ctx_start:i])
            if 'NULL' not in ctx and 'if' not in ctx:
                report.issues.append(Issue(
                    'CWE476', i,
                    'Potential NULL pointer dereference — no NULL check visible',
                    0.55
                ))

    def _check_cwe416(self, s: str, i: int, lines: List[str], report: DetectionReport):
        """Use after free."""
        # Procura free(X) e depois uso de X
        if re.search(r'free\s*\(\s*(\w+)', s):
            var = re.search(r'free\s*\(\s*(\w+)', s).group(1)
            # Olha próximas 10 linhas
            for j in range(i, min(len(lines), i + 10)):
                if var in lines[j] and 'free' not in lines[j] and 'malloc' not in lines[j] and 'NULL' not in lines[j]:
                    if re.search(rf'\b{var}\b', lines[j]):
                        report.issues.append(Issue(
                            'CWE416', j + 1,
                            f'Use-after-free: {var} used after free() at line {i}',
                            0.85
                        ))

    def _check_cwe415(self, s: str, i: int, lines: List[str], report: DetectionReport):
        """Double free."""
        if re.search(r'free\s*\(\s*(\w+)', s):
            var = re.search(r'free\s*\(\s*(\w+)', s).group(1)
            for j in range(i, min(len(lines), i + 15)):
                if f'free({var})' in lines[j] or f'free ({var})' in lines[j]:
                    # Verifica se não tem NULL entre
                    has_null = any(f'{var} = NULL' in lines[k] or f'{var}=NULL' in lines[k]
                                  for k in range(i + 1, j))
                    if not has_null:
                        report.issues.append(Issue(
                            'CWE415', j,
                            f'Double free: {var} freed at L{i} and L{j} without NULL between',
                            0.90
                        ))

    def _check_cwe401(self, s: str, i: int, lines: List[str], report: DetectionReport):
        """Memory leak: malloc sem free em todos os paths."""
        if re.search(r'(?:=\s*)?(?:malloc|calloc|strdup)\s*\(', s):
            var_match = re.search(r'(\w+)\s*=\s*(?:malloc|calloc|strdup)', s)
            if not var_match:
                return
            var = var_match.group(1)
            # Procura nas próximas 30 linhas por free(var) em TODOS os paths
            has_free = any(f'free({var})' in lines[j] or f'free ({var})' in lines[j]
                          for j in range(i, min(len(lines), i + 30)))
            has_return = any('return' in lines[j] and 'free' not in lines[j]
                           for j in range(i, min(len(lines), i + 30)))
            if not has_free and has_return:
                report.issues.append(Issue(
                    'CWE401', i,
                    f'Memory leak: {var} allocated but not freed on all paths',
                    0.75
                ))

    def _check_buffer_overflow(self, s: str, i: int, report: DetectionReport):
        """CWE121/122: Buffer overflow."""
        if re.search(r'strcpy\s*\(', s) and 'sizeof' not in s and 'strncpy' not in s:
            report.issues.append(Issue(
                'CWE121', i,
                'Potential buffer overflow: strcpy without bounds check (use strncpy)',
                0.70
            ))
        if re.search(r'sprintf\s*\(', s) and 'snprintf' not in s:
            report.issues.append(Issue(
                'CWE121', i,
                'Potential buffer overflow: sprintf without bounds check (use snprintf)',
                0.70
            ))

    def _check_cwe190(self, s: str, i: int, report: DetectionReport):
        """Integer overflow: soma sem bounds check."""
        if re.search(r'(?:\w+\s*=\s*\w+\s*\+\s*\w+|\w+\+\+)', s) and 'if' not in s:
            report.issues.append(Issue(
                'CWE190', i,
                'Potential integer overflow: addition without bounds check',
                0.30
            ))

    def _check_cwe369(self, s: str, i: int, report: DetectionReport):
        """Divide by zero."""
        if re.search(r'/\s*\w+', s) and 'if' not in s:
            if re.search(r'/\s*(\w+)', s):
                var = re.search(r'/\s*(\w+)', s).group(1)
                if var != '0':
                    report.issues.append(Issue(
                        'CWE369', i,
                        f'Potential divide by zero: divisor {var} not checked',
                        0.50
                    ))
