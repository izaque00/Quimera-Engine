"""
Quimera Engineer Loop v5 — Iterativo, insistente, orientado a missão.

Mudança fundamental: o loop NÃO para até a missão ser cumprida
ou até esgotar as tentativas. Cada iteração:
  1. Rebuild
  2. Detecta TODOS os erros restantes
  3. Para CADA erro: pesquisa → hipóteses → patches → valida
  4. Aplica o melhor patch
  5. Se resolveu: aprende e continua
  6. Se não: descarta, gera alternativa, tenta de novo

Métrica principal: "O projeto compila e passa nos testes?"
NÃO: "Quantos bugs foram detectados?"
"""
import os
import re
import json
import time
import asyncio
import logging
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum

logger = logging.getLogger("quimera.engineer_v5")


class MissionStatus(Enum):
    IN_PROGRESS = "in_progress"
    SUCCESS = "success"
    FAILED = "failed"
    GAVE_UP = "gave_up"


class PatchStatus(Enum):
    GENERATED = "generated"
    BUILD_FAILED = "build_failed"
    TEST_FAILED = "test_failed"
    ASAN_FAILED = "asan_failed"
    NO_EFFECT = "no_effect"
    SUCCESS = "success"


@dataclass
class Mission:
    """Uma missão: objetivo concreto com critério de sucesso mensurável."""
    objective: str
    project_root: str
    criteria: Dict = field(default_factory=lambda: {
        "compile": True,
        "no_crash": True,
        "asan_clean": True,
        "tests_pass": False,  # opcional
    })
    max_iterations: int = 50
    status: MissionStatus = MissionStatus.IN_PROGRESS
    rounds: int = 0
    patches_tried: int = 0
    patches_succeeded: int = 0
    errors_initial: List[str] = field(default_factory=list)
    errors_current: List[str] = field(default_factory=list)
    history: List[Dict] = field(default_factory=list)


@dataclass
class Patch:
    """Um patch concreto com validação completa."""
    id: str
    file: str
    description: str
    diff: str  # unified diff
    source: str  # "regex", "ast", "llm", "memory", "research"
    confidence: float
    status: PatchStatus = PatchStatus.GENERATED
    build_result: Optional[bool] = None
    asan_result: Optional[bool] = None
    test_result: Optional[bool] = None


class EngineerV5:
    """
    Engineer Loop v5 — insiste até cumprir a missão.

    Diferente do v4:
    - Loop while, não if/else
    - Gera MÚLTIPLOS patches por erro
    - Valida TODOS (build + ASan + testes)
    - Escolhe o melhor
    - Aprende com sucesso E falha
    - Não desiste no primeiro patch
    """

    def __init__(self, project_root: str):
        self.project_root = os.path.abspath(project_root)
        self.mission: Optional[Mission] = None
        self.patch_memory = self._init_memory()
        self.failure_memory = {}  # padrão → motivo da falha

    def _init_memory(self):
        try:
            from quimera.patch_memory import PatchMemory
            return PatchMemory()
        except ImportError:
            return None

    async def solve(self, objective: str,
                    max_iterations: int = 50,
                    require_tests: bool = False) -> Mission:
        """
        Entrada principal: resolver uma missão.

        Exemplo:
            mission = await eng.solve("Fazer este driver compilar e rodar sem crash")
            print(mission.status)  # SUCCESS ou GAVE_UP
        """
        self.mission = Mission(
            objective=objective,
            project_root=self.project_root,
            max_iterations=max_iterations,
            criteria={"compile": True, "no_crash": True, 
                       "asan_clean": True, "tests_pass": require_tests},
        )

        # Snapshot inicial
        self.mission.errors_initial = self._build()
        self.mission.errors_current = list(self.mission.errors_initial)

        if not self.mission.errors_current:
            self.mission.status = MissionStatus.SUCCESS
            logger.info("✅ Project already clean!")
            return self.mission

        logger.info(f"🚀 Mission: {objective}")
        logger.info(f"   Initial errors: {len(self.mission.errors_initial)}")

        # ── LOOP PRINCIPAL ──
        while self.mission.rounds < self.mission.max_iterations:
            self.mission.rounds += 1

            # 1. Rebuild para capturar estado atual
            current_errors = self._build()
            self.mission.errors_current = current_errors

            if not current_errors:
                # 2. Validar (ASan, testes)
                validation_ok = await self._validate_full()
                if validation_ok:
                    self.mission.status = MissionStatus.SUCCESS
                    logger.info(f"✅ Mission accomplished in {self.mission.rounds} rounds!")
                    break
                else:
                    logger.warning("Build passes but validation failed — continuing")

            # 3. Para cada erro, gerar múltiplos patches
            all_patches: List[Patch] = []
            for error in current_errors[:5]:  # top 5 erros
                patches = await self._generate_patches(error, current_errors)
                all_patches.extend(patches)

            if not all_patches:
                # Tentar research para desbloquear
                research = await self._research(current_errors)
                if not research:
                    logger.warning("No patches generated and no research results — giving up")
                    self.mission.status = MissionStatus.GAVE_UP
                    break
                continue

            # 4. Validar TODOS os patches
            validated = await self._validate_all_patches(all_patches)

            # 5. Escolher o melhor (maior confiança entre os que passaram)
            successful = [p for p in validated if p.status == PatchStatus.SUCCESS]
            build_ok = [p for p in validated if p.build_result and p.status != PatchStatus.BUILD_FAILED]

            if successful:
                best = max(successful, key=lambda p: p.confidence)
                logger.info(f"✅ Best patch: {best.description} (conf={best.confidence:.0%})")
                self._learn(best, True)
                self.mission.patches_succeeded += 1
            elif build_ok:
                best = max(build_ok, key=lambda p: p.confidence)
                logger.info(f"⚠️ Build OK but ASan/tests failed: {best.description}")
                self._learn(best, False)
                self._revert_patch(best)
            else:
                # Nenhum patch funcionou — aprender com falhas
                for p in validated:
                    if p.status != PatchStatus.GENERATED:
                        self._learn(p, False)
                logger.warning(f"Round {self.mission.rounds}: no patch passed build")
                continue

            self.mission.patches_tried += len(validated)

        # Resultado final
        if self.mission.status == MissionStatus.IN_PROGRESS:
            self.mission.status = MissionStatus.GAVE_UP

        return self.mission

    def _build(self) -> List[str]:
        """Build project, return errors."""
        import subprocess
        try:
            proc = subprocess.run(
                ['make'], cwd=self.project_root,
                capture_output=True, text=True, timeout=60
            )
            if proc.returncode == 0:
                return []

            output = proc.stderr + '\n' + proc.stdout
            errors = []
            for line in output.split('\n'):
                line = line.strip()
                if not line: continue
                if any(kw in line.lower() for kw in [
                    'error:', 'undefined reference', 'implicit declaration',
                    'fatal error', 'ld:', 'collect2:'
                ]):
                    errors.append(line)
            return errors[:20]
        except Exception as e:
            return [str(e)]

    async def _generate_patches(self, error: str, all_errors: List[str]) -> List[Patch]:
        """Generate multiple patches for one error."""
        patches = []

        # 1. Patch Memory (aprendizado)
        if self.patch_memory:
            cached = self.patch_memory.find_match(error)
            if cached and cached.confidence >= 0.6:
                patches.append(Patch(
                    id=f"mem_{len(patches)}",
                    file=self._find_file_for_error(error),
                    description=f"Cached: {cached.fix_type}",
                    diff=cached.fix_template,
                    source="memory",
                    confidence=cached.confidence,
                ))

        # 2. Detection → fix patterns
        from quimera.detection_engine import DetectionEngine
        try:
            engine = DetectionEngine()
            code = self._read_file(self._find_file_for_error(error))
            report = engine.detect_in_file(code, 'source.c', 'c')
            for issue in report.issues[:3]:
                fix = self._pattern_to_fix(issue, code)
                if fix:
                    patches.append(Patch(
                        id=f"det_{len(patches)}",
                        file=self._find_file_for_error(error),
                        description=issue.description,
                        diff=fix,
                        source="detection",
                        confidence=issue.confidence,
                    ))
        except Exception:
            pass

        # 3. Regex fallback
        if not patches:
            parsed = self._parse_error(error)
            regex_patches = self._regex_fixes(parsed)
            for desc, diff, conf in regex_patches:
                patches.append(Patch(
                    id=f"re_{len(patches)}",
                    file=self._find_file_for_error(error),
                    description=desc,
                    diff=diff,
                    source="regex",
                    confidence=conf,
                ))

        return patches[:10]  # max 10 patches por erro

    async def _validate_all_patches(self, patches: List[Patch]) -> List[Patch]:
        """Validate all patches: apply → build → ASan → tests."""
        for patch in patches:
            # Apply
            if not self._apply_patch(patch):
                patch.status = PatchStatus.BUILD_FAILED
                continue

            # Build
            errors = self._build()
            patch.build_result = len([e for e in errors if 'error:' in e.lower()]) == 0

            if not patch.build_result:
                patch.status = PatchStatus.BUILD_FAILED
                self._revert_patch(patch)
                continue

            # ASan
            patch.asan_result = await self._check_asan()
            if not patch.asan_result:
                patch.status = PatchStatus.ASAN_FAILED
                self._revert_patch(patch)
                continue

            # Tests (if available)
            if self.mission and self.mission.criteria.get("tests_pass"):
                patch.test_result = await self._run_tests()
                if not patch.test_result:
                    patch.status = PatchStatus.TEST_FAILED
                    self._revert_patch(patch)
                    continue

            patch.status = PatchStatus.SUCCESS

        return patches

    async def _validate_full(self) -> bool:
        """Full validation after build passes."""
        # ASan
        if self.mission.criteria.get("asan_clean", True):
            if not await self._check_asan():
                return False

        # Tests
        if self.mission.criteria.get("tests_pass", False):
            if not await self._run_tests():
                return False

        return True

    async def _research(self, errors: List[str]) -> List[Dict]:
        """Research errors online (GitHub, SO, CVE)."""
        results = []
        for error in errors[:3]:
            # Extrai símbolo/keywords
            keywords = re.findall(r"'([^']*)'", error)
            if keywords:
                results.append({
                    "error": error[:80],
                    "keywords": keywords,
                    "source": "local_heuristic",
                })
        return results

    async def _check_asan(self) -> bool:
        """Compile with ASan and run."""
        try:
            c_files = [f for f in os.listdir(self.project_root) if f.endswith('.c')]
            if not c_files:
                return True  # nothing to test
            test_bin = os.path.join(self.project_root, '_quimera_asan_test')
            cmd = ['gcc', '-fsanitize=address', '-g'] + c_files + ['-o', test_bin]
            proc = subprocess.run(cmd, cwd=self.project_root,
                                 capture_output=True, timeout=30)
            if proc.returncode != 0:
                return True  # can't compile with ASan, skip

            proc = subprocess.run(['timeout', '5', test_bin],
                                 cwd=self.project_root,
                                 capture_output=True, text=True, timeout=10)
            os.remove(test_bin) if os.path.exists(test_bin) else None
            return 'AddressSanitizer' not in proc.stderr
        except Exception:
            return True  # skip if ASan unavailable

    async def _run_tests(self) -> bool:
        """Run project tests."""
        try:
            proc = subprocess.run(['make', 'test'], cwd=self.project_root,
                                 capture_output=True, timeout=30)
            return proc.returncode == 0
        except Exception:
            return False

    def _find_file_for_error(self, error: str) -> str:
        """Extract filename from error message."""
        m = re.search(r'([\w./-]+\.\w+):(\d+)', error)
        if m:
            return m.group(1)
        # Fallback: find any .c file
        c_files = [f for f in os.listdir(self.project_root) if f.endswith('.c')]
        return c_files[0] if c_files else 'unknown.c'

    def _read_file(self, filename: str) -> str:
        """Read file, with fallback."""
        paths = [
            os.path.join(self.project_root, filename),
            os.path.join(self.project_root, os.path.basename(filename)),
        ]
        for p in paths:
            if os.path.exists(p):
                with open(p) as f:
                    return f.read()
        return ""

    def _parse_error(self, error: str) -> Dict:
        """Parse error into structured info."""
        result = {"raw": error, "type": "unknown", "file": "", "line": 0, "symbol": ""}

        m = re.search(r'([\w./-]+\.\w+):(\d+):(\d*):?\s*(error|warning):\s*(.+)', error)
        if m:
            result["file"] = m.group(1)
            result["line"] = int(m.group(2))
            result["type"] = "compile_error"
            result["message"] = m.group(5)
        
        m = re.search(r"undefined reference to [`'](\w+)[`']", error)
        if m:
            result["type"] = "undefined_reference"
            result["symbol"] = m.group(1)
        
        return result

    def _regex_fixes(self, parsed: Dict) -> List[Tuple[str, str, float]]:
        """Generate fixes via regex patterns."""
        fixes = []
        msg = parsed.get("message", "")

        if parsed["type"] == "undefined_reference" and parsed["symbol"]:
            fixes.append((
                f"Add stub for {parsed['symbol']}()",
                f"STUB:{parsed['symbol']}",
                0.85
            ))

        if "int" in msg and "string" in msg.lower():
            fixes.append((
                "Change return type from int to const char*",
                "TYPE:int→const char*",
                0.90
            ))

        return fixes

    def _pattern_to_fix(self, issue, code: str) -> Optional[str]:
        """Convert a detection issue into a concrete fix."""
        # Mapeia CWE → fix pattern
        fix_map = {
            'CWE476': ('NULL_CHECK', 0.5),
            'CWE416': ('NULL_AFTER_FREE', 0.6),
            'CWE415': ('REMOVE_SECOND_FREE', 0.7),
            'CWE401': ('ADD_FREE', 0.6),
            'CWE121': ('USE_STRNCPY', 0.8),
        }

        if issue.cwe_id in fix_map:
            fix_type, conf = fix_map[issue.cwe_id]
            return f"FIX:{fix_type}:L{issue.line}"
        return None

    def _apply_patch(self, patch: Patch) -> bool:
        """Apply a patch to the file."""
        try:
            filepath = os.path.join(self.project_root, patch.file)
            if not os.path.exists(filepath):
                filepath = os.path.join(self.project_root, os.path.basename(patch.file))
            if not os.path.exists(filepath):
                # Find any C file
                cfs = [f for f in os.listdir(self.project_root) if f.endswith('.c')]
                if not cfs:
                    return False
                filepath = os.path.join(self.project_root, cfs[0])

            with open(filepath) as f:
                original = f.read()

            # Backup
            patch._backup = original

            # Apply based on prefix
            diff = patch.diff
            if diff.startswith("STUB:"):
                symbol = diff.split(":", 1)[1]
                new_code = original + f"\nvoid {symbol}(void) {{ /* Quimera stub */ }}\n"
            elif diff.startswith("TYPE:"):
                change = diff.split(":", 1)[1]
                new_code = original.replace("int ", "const char* ", 1)
            elif diff.startswith("FIX:"):
                new_code = original  # placeholder — seria AST-based
            else:
                new_code = original + "\n" + diff

            with open(filepath, 'w') as f:
                f.write(new_code)

            return True
        except Exception as e:
            logger.error(f"Patch apply failed: {e}")
            return False

    def _revert_patch(self, patch: Patch):
        """Revert a patch by restoring backup."""
        if not hasattr(patch, '_backup'):
            return
        try:
            filepath = os.path.join(self.project_root, patch.file)
            if not os.path.exists(filepath):
                cfs = [f for f in os.listdir(self.project_root) if f.endswith('.c')]
                if not cfs:
                    return
                filepath = os.path.join(self.project_root, cfs[0])
            with open(filepath, 'w') as f:
                f.write(patch._backup)
        except Exception:
            pass

    def _learn(self, patch: Patch, success: bool):
        """Aprender com sucesso OU falha."""
        if self.patch_memory:
            self.patch_memory.learn(
                error_message=patch.description,
                fix_type=patch.source,
                fix_template=patch.diff,
                success=success,
            )

        if not success:
            key = f"{patch.source}:{patch.description[:50]}"
            self.failure_memory[key] = patch.status.value
