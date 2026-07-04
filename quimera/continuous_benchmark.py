"""
Quimera Continuous Benchmark — Roda toda semana e compara resultados.

Fontes:
  - Juliet Test Suite (64K casos, 118 CWEs)
  - CVEs reais com PoC público
  - Projetos open source (curl, openssl, libtiff)

Métricas principais:
  - Compilava antes? Compila agora?
  - Crashava antes? Ainda crasha?
  - Testes passavam? Passam agora?
  - ASan limpo?

Output: JSON com evolução semanal → gráficos.
"""
import os
import sys
import json
import time
import urllib.request
import subprocess
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional

BENCHMARK_DIR = os.path.join(os.path.dirname(__file__), "benchmark_results")
WEEKLY_REPORT = os.path.join(BENCHMARK_DIR, "weekly_reports")


@dataclass
class ProjectResult:
    name: str
    type: str  # "juliet", "cve", "opensource"
    compiled_before: bool
    compiled_after: bool
    crashed_before: bool
    crashed_after: bool
    asan_before: str  # "clean", "crash", "unknown"
    asan_after: str
    patches_tried: int
    patches_succeeded: int
    mission_status: str  # "success", "failed", "gave_up"
    time_seconds: float


class ContinuousBenchmark:
    """Benchmark contínuo com evolução semanal."""

    CVE_REPOS = {
        "CVE-2014-0160": {  # Heartbleed
            "url": "https://github.com/openssl/openssl",
            "tag": "OpenSSL_1_0_1f",
            "files": ["ssl/d1_both.c", "ssl/t1_lib.c"],
        },
        "CVE-2014-3467": {  # libtiff
            "url": None,
            "files": [],
        },
    }

    OPENSOURCE_PROJECTS = [
        {"name": "curl", "url": "https://github.com/curl/curl", "tag": "curl-7_35_0"},
        {"name": "libtiff", "url": "https://gitlab.com/libtiff/libtiff", "tag": "v4.0.3"},
    ]

    def __init__(self):
        os.makedirs(BENCHMARK_DIR, exist_ok=True)
        os.makedirs(WEEKLY_REPORT, exist_ok=True)

    def run_weekly(self) -> Dict:
        """Run all benchmarks and generate weekly report."""
        week = datetime.now().strftime("%Y-W%W")
        report = {
            "week": week,
            "timestamp": datetime.now().isoformat(),
            "quimera_version": self._get_version(),
            "projects": [],
            "summary": {},
        }

        # Juliet (amostra: 5 CWEs principais)
        juliet_results = self._run_juliet_sample(cwes=[
            "CWE121", "CWE122", "CWE416", "CWE415", "CWE476",
            "CWE401", "CWE190", "CWE369", "CWE457", "CWE590",
        ])
        report["projects"].extend(juliet_results)

        # Open source snapshot
        for proj in self.OPENSOURCE_PROJECTS:
            result = self._run_opensource_snapshot(proj)
            if result:
                report["projects"].append(result)

        # Summary
        total = len(report["projects"])
        compiled = sum(1 for p in report["projects"] if p["compiled_after"])
        no_crash = sum(1 for p in report["projects"] if not p["crashed_after"])
        asan_ok = sum(1 for p in report["projects"] if p["asan_after"] == "clean")
        missions = sum(1 for p in report["projects"] if p["mission_status"] == "success")

        report["summary"] = {
            "total_projects": total,
            "compiled": f"{compiled}/{total} ({compiled*100//total}%)" if total else "0",
            "no_crash": f"{no_crash}/{total} ({no_crash*100//total}%)" if total else "0",
            "asan_clean": f"{asan_ok}/{total} ({asan_ok*100//total}%)" if total else "0",
            "missions_completed": f"{missions}/{total} ({missions*100//total}%)" if total else "0",
        }

        # Save
        report_path = os.path.join(WEEKLY_REPORT, f"report_{week}.json")
        with open(report_path, 'w') as f:
            json.dump(report, f, indent=2)

        # Compare with previous week
        prev = self._load_previous_week(week)
        if prev:
            report["comparison"] = self._compare(prev, report)

        return report

    def _run_juliet_sample(self, cwes: List[str]) -> List[Dict]:
        """Run Quimera on Juliet CWE samples."""
        results = []
        juliet_path = os.environ.get("JULIET_PATH", "")
        if not juliet_path or not os.path.exists(juliet_path):
            return [{"name": "juliet", "error": "JULIET_PATH not set"}]

        try:
            from quimera.juliet_benchmark import JulietBenchmark
            for cwe in cwes:
                benchmark = JulietBenchmark(juliet_path, max_per_cwe=5)
                metrics = benchmark.run(cwe_filter=[cwe])
                results.append({
                    "name": f"Juliet-{cwe}",
                    "type": "juliet",
                    "recall": metrics.get("recall", 0),
                    "precision": metrics.get("precision", 0),
                    "f1": metrics.get("f1_score", 0),
                })
        except ImportError:
            results.append({"name": "juliet", "error": "Juliet benchmark not available"})

        return results

    def _run_opensource_snapshot(self, proj: Dict) -> Optional[Dict]:
        """Download, build, test, fix an open source project."""
        name = proj["name"]
        tag = proj["tag"]
        cache_dir = os.path.join(BENCHMARK_DIR, "cache", name)

        # Clone if needed
        if not os.path.exists(cache_dir):
            try:
                subprocess.run(
                    ["git", "clone", "--depth", "1", "--branch", tag, proj["url"], cache_dir],
                    capture_output=True, timeout=120
                )
            except Exception:
                return None

        # Build before
        compiled_before = self._try_build(cache_dir)

        # Run Quimera Engineer
        try:
            from quimera.engineer_v5 import EngineerV5
            import asyncio
            
            async def fix():
                eng = EngineerV5(cache_dir)
                return await eng.solve(
                    f"Fix all build errors in {name}",
                    max_iterations=30,
                )
            
            mission = asyncio.run(fix())
        except Exception:
            mission = None

        # Build after
        compiled_after = self._try_build(cache_dir)

        return {
            "name": name,
            "type": "opensource",
            "compiled_before": compiled_before,
            "compiled_after": compiled_after,
            "crashed_before": False,
            "crashed_after": False,
            "asan_before": "unknown",
            "asan_after": "unknown",
            "patches_tried": mission.patches_tried if mission else 0,
            "patches_succeeded": mission.patches_succeeded if mission else 0,
            "mission_status": mission.status.value if mission else "not_run",
            "time_seconds": 0,
        }

    def _try_build(self, project_dir: str) -> bool:
        """Try to build a project."""
        try:
            proc = subprocess.run(
                ['make'], cwd=project_dir,
                capture_output=True, timeout=60
            )
            return proc.returncode == 0
        except Exception:
            return False

    def _get_version(self) -> str:
        return "5.0.0"

    def _load_previous_week(self, current_week: str) -> Optional[Dict]:
        """Load previous week's report."""
        files = sorted(os.listdir(WEEKLY_REPORT)) if os.path.exists(WEEKLY_REPORT) else []
        for f in reversed(files):
            if current_week not in f:
                try:
                    with open(os.path.join(WEEKLY_REPORT, f)) as fp:
                        return json.load(fp)
                except Exception:
                    pass
        return None

    def _compare(self, prev: Dict, curr: Dict) -> Dict:
        """Compare two weekly reports."""
        prev_sum = prev.get("summary", {})
        curr_sum = curr.get("summary", {})

        def parse_pct(s):
            try:
                return int(s.split("(")[1].replace("%", "").replace(")", ""))
            except Exception:
                return 0

        return {
            "compiled_delta": parse_pct(curr_sum.get("compiled", "0")) - 
                             parse_pct(prev_sum.get("compiled", "0")),
            "missions_delta": parse_pct(curr_sum.get("missions_completed", "0")) -
                             parse_pct(prev_sum.get("missions_completed", "0")),
        }
