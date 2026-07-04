"""
Quimera Engineer — Ciclo de Engenharia Autônomo.

Muda o paradigma de "scanner de vulnerabilidades" para "engenheiro que resolve problemas".

CICLO:
  Objetivo → Pesquisar → Entender → Hipóteses → Experimentar → Medir → Escolher → Repetir

Usa KnowledgeBroker como cérebro de pesquisa.
Usa Detection Engine como fonte de evidência (não mais protagonista).
Usa Sandbox Executor para validar hipóteses com compilação real.

EXEMPLOS DE OBJETIVOS:
  - "Compilar esse kernel ARM com sucesso"
  - "Resolver undefined reference no build"
  - "Portar esse driver de Linux 5.x para 6.x"
  - "Corrigir bootloop no device tree"
  - "Encontrar e corrigir o bug que causa segfault na init"

ARQUITETURA:
  ┌─────────────────────────────────────────────────┐
  │                ENGINEER LOOP                     │
  │                                                  │
  │  1. UNDERSTAND — lê código, docs, Makefile      │
  │  2. RESEARCH   — KnowledgeBroker (7 camadas)    │
  │  3. HYPOTHESIZE — gera N hipóteses ranqueadas   │
  │  4. EXPERIMENT — executa hipótese no sandbox    │
  │  5. MEASURE    — compila, testa, avalia         │
  │  6. LEARN      — registra o que funcionou       │
  │  7. DECIDE     — próxima iteração ou concluir   │
  └─────────────────────────────────────────────────┘
"""

import os
import re
import time
import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("quimera.engineer")


class HypothesisStatus(Enum):
    PENDING = "pending"
    TESTING = "testing"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"


@dataclass
class Hypothesis:
    """Uma hipótese de solução para o problema."""
    id: str
    description: str
    confidence: float = 0.5
    source: str = ""  # de onde veio a ideia
    patch_code: str = ""
    reasoning: str = ""  # por que achamos que isso resolve
    risks: List[str] = field(default_factory=list)
    status: HypothesisStatus = HypothesisStatus.PENDING
    evidence: Dict = field(default_factory=dict)
    experiment_result: Optional[Dict] = None


@dataclass
class EngineerContext:
    """Contexto completo do ciclo de engenharia."""
    objective: str
    project_root: str
    max_iterations: int = 10
    max_hypotheses_per_iteration: int = 5
    
    # Estado
    current_iteration: int = 0
    hypotheses: List[Hypothesis] = field(default_factory=list)
    successful_hypotheses: List[Hypothesis] = field(default_factory=list)
    failed_hypotheses: List[Hypothesis] = field(default_factory=list)
    observations: List[str] = field(default_factory=list)
    knowledge_gained: List[str] = field(default_factory=list)
    
    # Recursos do projeto
    project_files: List[str] = field(default_factory=list)
    build_system: str = ""  # make, cmake, meson, etc.
    build_errors: List[str] = field(default_factory=list)
    relevant_docs: List[str] = field(default_factory=list)


class QuimeraEngineer:
    """
    Engenheiro autônomo que resolve problemas de software.
    
    Não é um scanner. É um resolvedor de problemas.
    Usa todo o resto do Quimera como ferramentas.
    """

    def __init__(self, project_root: str = "."):
        self.project_root = project_root
        self._broker = None
        self._detector = None
        self._sandbox = None

    # ═══════════════════════════════════════════════════════════
    # MAIN LOOP
    # ═══════════════════════════════════════════════════════════

    async def solve(self, objective: str, max_iterations: int = 10) -> EngineerContext:
        """
        Ciclo principal: recebe um objetivo e itera até resolver.
        
        Args:
            objective: descrição do problema a resolver
            max_iterations: máximo de iterações do ciclo
        
        Returns:
            EngineerContext com todas as hipóteses e resultados
        """
        ctx = EngineerContext(
            objective=objective,
            project_root=self.project_root,
            max_iterations=max_iterations,
        )
        
        logger.info(f"🎯 Engineer: starting — '{objective[:80]}'")
        
        for iteration in range(max_iterations):
            ctx.current_iteration = iteration + 1
            logger.info(f"🔄 Iteration {ctx.current_iteration}/{max_iterations}")
            
            # STEP 1: UNDERSTAND the project
            if iteration == 0:
                await self._understand(ctx)
            
            # STEP 2: RESEARCH the problem
            evidence = await self._research(ctx)
            
            # STEP 3: HYPOTHESIZE solutions
            await self._hypothesize(ctx, evidence)
            
            # STEP 4: EXPERIMENT with best hypothesis
            result = await self._experiment(ctx)
            
            # STEP 5: MEASURE success
            solved = await self._measure(ctx, result)
            
            # STEP 6: LEARN from the outcome
            await self._learn(ctx, result)
            
            # STEP 7: DECIDE next action
            if solved:
                logger.info(f"✅ Engineer: SOLVED in {ctx.current_iteration} iterations!")
                break
            elif not ctx.hypotheses:
                logger.warning("⚠️ Engineer: no more hypotheses to test")
                break
        
        # Report
        logger.info(
            f"🏁 Engineer: {len(ctx.successful_hypotheses)} solved, "
            f"{len(ctx.failed_hypotheses)} failed, "
            f"{len(ctx.knowledge_gained)} insights gained"
        )
        return ctx

    # ═══════════════════════════════════════════════════════════
    # STEP 1: UNDERSTAND
    # ═══════════════════════════════════════════════════════════

    async def _understand(self, ctx: EngineerContext):
        """
        Entender o projeto: estrutura, build system, código relevante.
        Não tenta resolver nada ainda — só observa e cataloga.
        """
        logger.info("  📖 UNDERSTAND: analyzing project structure...")
        
        root = ctx.project_root
        
        # Find project files
        for f in self._find_project_files(root):
            ctx.project_files.append(f)
        
        # Detect build system
        ctx.build_system = self._detect_build_system(root)
        
        # Read relevant docs
        ctx.relevant_docs = self._find_docs(root)
        
        # Try to build and capture errors
        build_errors = self._try_build(root, ctx.build_system)
        ctx.build_errors = build_errors
        
        # Record observations
        ctx.observations.append(f"Project has {len(ctx.project_files)} source files")
        ctx.observations.append(f"Build system: {ctx.build_system or 'unknown'}")
        if build_errors:
            ctx.observations.append(f"Build has {len(build_errors)} errors")
            for e in build_errors[:3]:
                ctx.observations.append(f"  Error: {e[:120]}")
        
        logger.info(f"  📖 Found {len(ctx.project_files)} files, build={ctx.build_system}")

    # ═══════════════════════════════════════════════════════════
    # STEP 2: RESEARCH
    # ═══════════════════════════════════════════════════════════

    async def _research(self, ctx: EngineerContext) -> List[Dict]:
        """
        Pesquisar o problema em TODAS as fontes disponíveis.
        KnowledgeBroker faz a busca em 7 camadas.
        Detection Engine contribui como evidência complementar.
        """
        logger.info("  🔍 RESEARCH: searching for solutions...")
        evidence = []
        
        # Build search query from objective + build errors
        query = ctx.objective
        if ctx.build_errors:
            query += " " + " ".join(ctx.build_errors[:2])
        
        # KnowledgeBroker: 7-layer search
        broker = self._get_broker()
        if broker:
            try:
                kb_results = broker.search(query)
                for r in kb_results[:10]:
                    evidence.append({
                        'source': str(r.source.value),
                        'confidence': r.confidence,
                        'summary': r.summary,
                        'url': getattr(r, 'url', ''),
                        'code_snippet': getattr(r, 'code_snippet', ''),
                    })
                    logger.debug(f"    [{r.source.value}] {r.summary[:80]}")
            except Exception as e:
                logger.debug(f"    Broker error: {e}")
        
        # Detection Engine: evidence from code patterns
        detector = self._get_detector()
        if detector and ctx.project_files:
            try:
                for f in ctx.project_files[:5]:  # Limit to top 5 files
                    if f.endswith(('.c', '.cpp', '.h', '.hpp')):
                        full_path = os.path.join(ctx.project_root, f)
                        if os.path.exists(full_path):
                            with open(full_path, errors='replace') as fh:
                                code = fh.read()
                            report = detector.detect_in_file(code, full_path, 'c')
                            if report.issues:
                                evidence.append({
                                    'source': 'detection_engine',
                                    'confidence': 0.6,
                                    'summary': f'{len(report.issues)} potential issues in {f}',
                                    'issues': report.issues[:5],
                                })
            except Exception as e:
                logger.debug(f"    Detector error: {e}")
        
        # Web search for build errors
        if ctx.build_errors:
            for error in ctx.build_errors[:2]:
                evidence.append({
                    'source': 'search_suggested',
                    'confidence': 0.3,
                    'summary': f'Search for: "{error[:80]}" on StackOverflow/GitHub',
                    'search_query': error[:120],
                })
        
        logger.info(f"  🔍 Found {len(evidence)} pieces of evidence")
        return evidence

    # ═══════════════════════════════════════════════════════════
    # STEP 3: HYPOTHESIZE
    # ═══════════════════════════════════════════════════════════

    async def _hypothesize(self, ctx: EngineerContext, evidence: List[Dict]):
        """
        Gerar hipóteses ranqueadas baseadas na evidência coletada.
        Cada hipótese tem: descrição, confiança, patch sugerido, riscos.
        """
        logger.info("  💡 HYPOTHESIZE: generating solution candidates...")
        
        ctx.hypotheses = []  # Clear previous iteration's untested
        
        # Generate from evidence
        for i, ev in enumerate(evidence[:ctx.max_hypotheses_per_iteration]):
            h = Hypothesis(
                id=f"H{ctx.current_iteration}_{i+1}",
                description=ev.get('summary', 'Unknown hypothesis')[:200],
                confidence=ev.get('confidence', 0.3),
                source=ev.get('source', 'unknown'),
                reasoning=f"Based on {ev.get('source')} evidence: {ev.get('summary','')[:100]}",
                patch_code=ev.get('code_snippet', ''),
            )
            ctx.hypotheses.append(h)
        
        # Always add a "read the error message carefully" hypothesis
        if ctx.build_errors and len(ctx.hypotheses) < ctx.max_hypotheses_per_iteration:
            ctx.hypotheses.append(Hypothesis(
                id=f"H{ctx.current_iteration}_doc",
                description=f"Read build error carefully: {ctx.build_errors[0][:150]}",
                confidence=0.4,
                source="build_output",
                reasoning="The build error message itself often contains the fix",
            ))
        
        # Sort by confidence
        ctx.hypotheses.sort(key=lambda h: h.confidence, reverse=True)
        
        logger.info(f"  💡 Generated {len(ctx.hypotheses)} hypotheses")

    # ═══════════════════════════════════════════════════════════
    # STEP 4: EXPERIMENT
    # ═══════════════════════════════════════════════════════════

    async def _experiment(self, ctx: EngineerContext) -> Optional[Dict]:
        """
        Pegar a melhor hipótese pendente e testá-la.
        Se tem patch → aplicar e compilar no sandbox.
        Se é "ler documentação" → buscar e extrair solução.
        """
        pending = [h for h in ctx.hypotheses if h.status == HypothesisStatus.PENDING]
        if not pending:
            logger.info("  🧪 EXPERIMENT: no pending hypotheses")
            return None
        
        best = pending[0]
        best.status = HypothesisStatus.TESTING
        logger.info(f"  🧪 EXPERIMENT: testing {best.id} — {best.description[:80]}")
        
        result = {
            'hypothesis_id': best.id,
            'success': False,
            'output': '',
            'new_errors': [],
            'resolved_errors': [],
        }
        
        # If hypothesis has a code patch, apply and compile
        if best.patch_code and best.patch_code.strip():
            sandbox = self._get_sandbox()
            if sandbox:
                try:
                    # Find the target file from the evidence
                    target_file = best.evidence.get('target_file', '')
                    if target_file and os.path.exists(target_file):
                        with open(target_file, errors='replace') as f:
                            original = f.read()
                        patched = self._apply_patch(original, best.patch_code)
                        validation = sandbox.validate_patch(original, patched)
                        result['success'] = validation.get('fixed', False)
                        result['output'] = str(validation)
                except Exception as e:
                    result['output'] = str(e)
        
        # If hypothesis is "read build error", extract actionable info
        if best.source == 'build_output' and ctx.build_errors:
            parsed = self._parse_build_error(ctx.build_errors[0])
            result.update(parsed)
        
        best.experiment_result = result
        
        if result.get('success'):
            best.status = HypothesisStatus.SUCCESS
            ctx.successful_hypotheses.append(best)
        else:
            best.status = HypothesisStatus.FAILED
            ctx.failed_hypotheses.append(best)
        
        logger.info(f"  🧪 Result: {'✅' if best.status == HypothesisStatus.SUCCESS else '❌'}")
        return result

    # ═══════════════════════════════════════════════════════════
    # STEP 5: MEASURE
    # ═══════════════════════════════════════════════════════════

    async def _measure(self, ctx: EngineerContext, result: Optional[Dict]) -> bool:
        """
        Medir se o problema foi resolvido.
        
        Critérios:
        - Build errors resolvidos?
        - Testes passam?
        - Objetivo atingido?
        """
        if not result:
            return False
        
        if result.get('success'):
            # Verify: rebuild and check
            if ctx.build_system:
                remaining_errors = self._try_build(ctx.project_root, ctx.build_system)
                if not remaining_errors:
                    logger.info("  📏 MEASURE: ✅ Build succeeded! Problem solved.")
                    return True
                else:
                    logger.info(f"  📏 MEASURE: ⚠️ Build improved but {len(remaining_errors)} errors remain")
                    ctx.build_errors = remaining_errors
                    return False
        
        return False

    # ═══════════════════════════════════════════════════════════
    # STEP 6: LEARN
    # ═══════════════════════════════════════════════════════════

    async def _learn(self, ctx: EngineerContext, result: Optional[Dict]):
        """Aprender com o resultado para melhorar próximas iterações."""
        if not result:
            return
        
        hyp_id = result.get('hypothesis_id', '')
        
        if result.get('success'):
            ctx.knowledge_gained.append(f"✅ {hyp_id}: worked! {result.get('output','')[:100]}")
        else:
            ctx.knowledge_gained.append(f"❌ {hyp_id}: failed. {result.get('output','')[:100]}")
        
        # Cross-pollinate: insights from this experiment inform future hypotheses
        for h in ctx.hypotheses:
            if h.status == HypothesisStatus.PENDING:
                # If similar to a failed hypothesis, reduce confidence
                if h.source == result.get('source', ''):
                    h.confidence *= 0.8

    # ═══════════════════════════════════════════════════════════
    # HELPERS
    # ═══════════════════════════════════════════════════════════

    def _find_project_files(self, root: str) -> List[str]:
        """Find relevant source files in project."""
        files = []
        extensions = {'.c', '.cpp', '.h', '.hpp', '.py', '.rs', '.go', '.js', '.ts',
                     '.mk', '.cmake', '.txt', '.md', '.rst', '.yml', '.yaml', '.json',
                     '.toml', '.cfg', '.ini', '.conf'}
        skip_dirs = {'.git', '__pycache__', 'node_modules', 'build', 'target', 'dist',
                    '.venv', 'venv', '.idea', '.vscode'}
        
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            for f in filenames:
                ext = os.path.splitext(f)[1].lower()
                if ext in extensions:
                    rel = os.path.relpath(os.path.join(dirpath, f), root)
                    files.append(rel)
        
        return files[:200]  # Limit

    def _detect_build_system(self, root: str) -> str:
        """Detect which build system the project uses."""
        indicators = {
            'Makefile': 'make',
            'CMakeLists.txt': 'cmake',
            'meson.build': 'meson',
            'setup.py': 'python_setup',
            'pyproject.toml': 'python_pyproject',
            'Cargo.toml': 'cargo',
            'go.mod': 'go',
            'package.json': 'npm',
            'build.gradle': 'gradle',
            'pom.xml': 'maven',
            'SConstruct': 'scons',
            'BUILD': 'bazel',
        }
        for fname, system in indicators.items():
            if os.path.exists(os.path.join(root, fname)):
                return system
        return "unknown"

    def _find_docs(self, root: str) -> List[str]:
        """Find documentation files."""
        docs = []
        for f in os.listdir(root):
            lower = f.lower()
            if any(lower.startswith(p) for p in ['readme', 'install', 'building', 'contributing']):
                docs.append(f)
            if lower.endswith('.md') or lower.endswith('.rst'):
                docs.append(f)
        return docs[:10]

    def _try_build(self, root: str, build_system: str) -> List[str]:
        """Try to build and capture errors."""
        import subprocess
        
        build_cmds = {
            'make': ['make', '-j4'],
            'cmake': ['cmake', '--build', '.'],
            'meson': ['meson', 'compile', '-C', 'build'],
            'cargo': ['cargo', 'build'],
        }
        
        cmd = build_cmds.get(build_system)
        if not cmd:
            return []
        
        try:
            proc = subprocess.run(
                cmd, cwd=root, capture_output=True, text=True, timeout=60
            )
            stderr = proc.stderr + '\n' + proc.stdout
            errors = []
            for line in stderr.split('\n'):
                line = line.strip()
                if not line:
                    continue
                if any(kw in line.lower() for kw in ['error:', 'undefined reference', 
                        'implicit declaration', 'no such file', 'cannot find',
                        'fatal error', 'make:', 'failed', 'segfault', 'abort']):
                    errors.append(line)
            return errors[:50]
        except Exception as e:
            return [str(e)]

    def _parse_build_error(self, error: str) -> Dict:
        """Parse a build error into actionable information."""
        result = {
            'error_type': 'unknown',
            'file': '',
            'line': 0,
            'symbol': '',
            'suggestion': '',
        }
        
        # undefined reference to `symbol'
        m = re.search(r"undefined reference to [`'](\w+)[`']", error)
        if m:
            result['error_type'] = 'undefined_reference'
            result['symbol'] = m.group(1)
            result['suggestion'] = f"Link missing library providing '{m.group(1)}' or add implementation"
            return result
        
        # implicit declaration of function 'func'
        m = re.search(r"implicit declaration of function ['`](\w+)['`]", error)
        if m:
            result['error_type'] = 'implicit_declaration'
            result['symbol'] = m.group(1)
            result['suggestion'] = f"Add #include for header declaring '{m.group(1)}'"
            return result
        
        # file:line: error
        m = re.search(r'([\w./-]+):(\d+):\d*:\s*(?:error|warning):\s*(.+)', error)
        if m:
            result['error_type'] = 'compile_error'
            result['file'] = m.group(1)
            result['line'] = int(m.group(2))
            result['suggestion'] = f"Fix compilation error at {m.group(1)}:{m.group(2)}"
            return result
        
        result['suggestion'] = f"Analyze: {error[:100]}"
        return result

    def _apply_patch(self, original: str, patch: str) -> str:
        """Simple patch application."""
        if patch in original:
            return original  # Already applied?
        
        # Try to find old_str → new_str patterns in the patch
        lines = patch.strip().split('\n')
        for i, line in enumerate(lines):
            if '→' in line or '->' in line:
                parts = re.split(r'\s*->\s*|\s*→\s*', line)
                if len(parts) == 2:
                    return original.replace(parts[0].strip(), parts[1].strip())
        
        return original

    def _get_broker(self):
        if self._broker is None:
            try:
                from quimera.knowledge_broker import KnowledgeBroker
                self._broker = KnowledgeBroker(project_root=self.project_root)
            except ImportError:
                pass
        return self._broker

    def _get_detector(self):
        if self._detector is None:
            try:
                from quimera.detection_engine import DetectionEngine
                self._detector = DetectionEngine()
            except ImportError:
                pass
        return self._detector

    def _get_sandbox(self):
        if self._sandbox is None:
            try:
                from quimera.sandbox_executor import DockerSandbox
                self._sandbox = DockerSandbox()
            except ImportError:
                pass
        return self._sandbox
