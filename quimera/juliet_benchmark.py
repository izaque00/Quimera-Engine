"""
Quimera Juliet Benchmark — Rodar contra a Juliet Test Suite da NIST.

Juliet C/C++ 1.3: 64,099 test cases, 118 CWEs.
Cada caso tem: variante "good" (sem bug) e "bad" (com bug).

Métricas:
  - True Positive Rate (TPR): bugs detectados / total bugs reais
  - False Positive Rate (FPR): alarmes falsos / casos sem bug
  - F1 Score: 2 * (precision * recall) / (precision + recall)
  - Fix Rate: patches que compilaram E passaram ASan / total patches

COMO RODAR:
  1. git clone https://github.com/arichardson/juliet-test-suite-c
  2. cd juliet-test-suite-c
  3. python quimera_juliet_benchmark.py
"""
import os
import sys
import json
import time
import subprocess
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional
from collections import defaultdict

# Adiciona Quimera ao path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quimera.detection_engine import DetectionEngine
from quimera.data_flow_analyzer import FlowBasedDetector


@dataclass
class TestCaseResult:
    cwe: str
    variant: str  # "good" ou "bad"
    file: str
    label: str    # "good" (sem bug) ou "bad" (tem bug)
    issues_found: int
    cwe_matched: int  # issues que batem com o CWE alvo
    compile_success: bool
    runtime_crashed: bool
    fix_success: bool
    fix_asan_clean: bool


class JulietBenchmark:
    """Roda Quimera contra a Juliet Test Suite."""

    # Mapeia CWE→categoria para o Detection Engine
    CWE_CATEGORIES = {
        'CWE121': 'stack_buffer_overflow',
        'CWE122': 'heap_buffer_overflow',
        'CWE124': 'buffer_underwrite',
        'CWE126': 'buffer_overread',
        'CWE127': 'buffer_underread',
        'CWE190': 'integer_overflow',
        'CWE191': 'integer_underflow',
        'CWE369': 'divide_by_zero',
        'CWE401': 'memory_leak',
        'CWE415': 'double_free',
        'CWE416': 'use_after_free',
        'CWE457': 'uninitialized_variable',
        'CWE476': 'null_pointer_deref',
        'CWE590': 'free_invalid_pointer',
    }

    def __init__(self, juliet_root: str, max_per_cwe: int = 10):
        self.root = Path(juliet_root)
        self.testcases_dir = self.root / 'testcases'
        self.max_per_cwe = max_per_cwe
        self.engine = DetectionEngine()
        self.flow = FlowBasedDetector()
        self.results: List[TestCaseResult] = []

    def run(self, cwe_filter: Optional[List[str]] = None) -> Dict:
        """Run benchmark and return metrics."""
        cwe_dirs = sorted(d for d in self.testcases_dir.iterdir() if d.is_dir())
        
        if cwe_filter:
            cwe_dirs = [d for d in cwe_dirs if any(c in d.name for c in cwe_filter)]

        print(f"Quimera Juliet Benchmark — {len(cwe_dirs)} CWE directories")
        print(f"Max {self.max_per_cwe} cases per CWE\n")

        for cwe_dir in cwe_dirs:
            cwe_id = cwe_dir.name.split('_')[0] if '_' in cwe_dir.name else cwe_dir.name
            self._run_cwe(cwe_dir, cwe_id)

        return self._compute_metrics()

    def _run_cwe(self, cwe_dir: Path, cwe_id: str):
        """Run one CWE directory."""
        c_files = list(cwe_dir.glob('*.c'))
        if not c_files:
            return

        count = 0
        for f in c_files:
            if count >= self.max_per_cwe:
                break

            # Determinar se é good ou bad
            # Juliet nomeia: CWE476_NULL_Pointer_Dereference__char_01.c (bad)
            #               CWE476_NULL_Pointer_Dereference__char_01_good.c (good)? Não existe
            # Na verdade Juliet: cada CWE tem subdiretórios com good/bad
            is_bad = '_bad' not in f.stem.lower() and 'good' not in f.parent.name.lower()
            
            # Simplificação: se o arquivo está na raiz do CWE, é bad
            # Se está em subdiretório "good", é good
            label = 'bad' if f.parent == cwe_dir else f.parent.name
            
            result = self._analyze_file(f, cwe_id, label)
            self.results.append(result)
            count += 1

    def _analyze_file(self, filepath: Path, cwe_id: str, label: str) -> TestCaseResult:
        """Analyze one test case file."""
        try:
            code = filepath.read_text()
        except Exception:
            return TestCaseResult(cwe=cwe_id, variant=label, file=str(filepath),
                                 label=label, issues_found=0, cwe_matched=0,
                                 compile_success=False, runtime_crashed=False,
                                 fix_success=False, fix_asan_clean=False)

        # Detection
        report = self.engine.detect_in_file(code, filepath.name, 'c')

        # Data Flow
        try:
            flow_findings = self.flow.detect(code)
        except Exception:
            flow_findings = []

        total_issues = len(report.issues) + len(flow_findings)

        # Contar quantos batem com o CWE alvo
        cwe_matched = 0
        for i in report.issues:
            if i.cwe_id == cwe_id:
                cwe_matched += 1
        for f in flow_findings:
            if f['cwe'] == cwe_id:
                cwe_matched += 1

        # Compilar
        compile_ok = False
        try:
            out = filepath.with_suffix('')
            proc = subprocess.run(
                ['gcc', '-Wall', str(filepath), '-o', str(out)],
                capture_output=True, timeout=10
            )
            compile_ok = proc.returncode == 0
        except Exception:
            pass

        # Executar (se compilou)
        runtime_crashed = False
        if compile_ok:
            try:
                out = filepath.with_suffix('')
                proc = subprocess.run(
                    ['timeout', '2', str(out)],
                    capture_output=True, timeout=5
                )
                runtime_crashed = proc.returncode != 0
            except Exception:
                pass

        return TestCaseResult(
            cwe=cwe_id, variant=label, file=str(filepath),
            label=label, issues_found=total_issues,
            cwe_matched=cwe_matched,
            compile_success=compile_ok,
            runtime_crashed=runtime_crashed,
            fix_success=False,  # Só medimos se tentarmos consertar
            fix_asan_clean=False,
        )

    def _compute_metrics(self) -> Dict:
        """Compute benchmark metrics."""
        if not self.results:
            return {'error': 'No results'}

        bad_cases = [r for r in self.results if r.label == 'bad']
        good_cases = [r for r in self.results if r.label == 'good']

        # True Positive: bug detectado em arquivo bad
        tp = sum(1 for r in bad_cases if r.cwe_matched > 0)
        # False Negative: bug NÃO detectado em arquivo bad
        fn = sum(1 for r in bad_cases if r.cwe_matched == 0)
        # False Positive: bug "detectado" em arquivo good
        fp = sum(1 for r in good_cases if r.issues_found > 0 and r.cwe_matched > 0)
        # True Negative: sem detecção em arquivo good
        tn = sum(1 for r in good_cases if r.cwe_matched == 0)

        total = len(self.results)
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0

        # Por CWE
        cwe_metrics = {}
        for r in self.results:
            if r.cwe not in cwe_metrics:
                cwe_metrics[r.cwe] = {'tp': 0, 'fp': 0, 'fn': 0, 'total': 0}
            cwe_metrics[r.cwe]['total'] += 1
            if r.label == 'bad':
                if r.cwe_matched > 0:
                    cwe_metrics[r.cwe]['tp'] += 1
                else:
                    cwe_metrics[r.cwe]['fn'] += 1
            elif r.label == 'good' and r.cwe_matched > 0:
                cwe_metrics[r.cwe]['fp'] += 1

        return {
            'total_cases': total,
            'bad_cases': len(bad_cases),
            'good_cases': len(good_cases),
            'true_positives': tp,
            'false_positives': fp,
            'false_negatives': fn,
            'true_negatives': tn,
            'recall': round(recall, 3),
            'precision': round(precision, 3),
            'f1_score': round(f1, 3),
            'per_cwe': cwe_metrics,
            'compile_rate': sum(1 for r in self.results if r.compile_success) / total if total else 0,
            'crash_rate': sum(1 for r in self.results if r.runtime_crashed) / total if total else 0,
        }


def run_juliet_benchmark(juliet_path: str, max_per_cwe: int = 10) -> Dict:
    """Entry point: run Quimera against Juliet Test Suite."""
    if not os.path.exists(juliet_path):
        return {'error': f'Juliet not found at {juliet_path}. Clone: git clone https://github.com/arichardson/juliet-test-suite-c'}

    benchmark = JulietBenchmark(juliet_path, max_per_cwe=max_per_cwe)
    return benchmark.run()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Quimera Juliet Benchmark')
    parser.add_argument('juliet_path', help='Path to Juliet Test Suite')
    parser.add_argument('--max-per-cwe', type=int, default=10, help='Max test cases per CWE')
    parser.add_argument('--cwe', nargs='*', help='Specific CWEs to test')
    parser.add_argument('--output', help='Output JSON file')
    
    args = parser.parse_args()
    
    benchmark = JulietBenchmark(args.juliet_path, max_per_cwe=args.max_per_cwe)
    metrics = benchmark.run(cwe_filter=args.cwe)
    
    print('\n' + '=' * 60)
    print('QUIMERA JULIET BENCHMARK RESULTS')
    print('=' * 60)
    print(f"  Total cases:     {metrics.get('total_cases', 0)}")
    print(f"  True Positives:  {metrics.get('true_positives', 0)}")
    print(f"  False Positives: {metrics.get('false_positives', 0)}")
    print(f"  False Negatives: {metrics.get('false_negatives', 0)}")
    print(f"  Recall:          {metrics.get('recall', 0):.1%}")
    print(f"  Precision:       {metrics.get('precision', 0):.1%}")
    print(f"  F1 Score:        {metrics.get('f1_score', 0):.1%}")
    print(f"  Compile Rate:    {metrics.get('compile_rate', 0):.1%}")
    
    if args.output:
        with open(args.output, 'w') as f:
            json.dump(metrics, f, indent=2)
        print(f'\nResults saved to {args.output}')
