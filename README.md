# Quimera v5 — Autonomous Software Engineering Platform

> **Not a vulnerability scanner. An engineering assistant that fixes real code.**

```
BUILD → DETECT → ANALYZE → HYPOTHESIZE → FIX → VALIDATE → LEARN
```

## What Quimera Does

Given a broken C project, Quimera autonomously:
1. **Builds** and captures compiler/linker errors
2. **Detects** bugs through 3 layers: structural + data flow + semantic
3. **Generates hypotheses** ranked by confidence
4. **Creates patches** and validates them (build + ASan + tests)
5. **Iterates** until the project compiles and runs clean
6. **Learns** from both successes and failures

## Quick Start
```python
import asyncio
from quimera.engineer_v5 import EngineerV5

async def fix():
    eng = EngineerV5("./my_broken_project")
    mission = await eng.solve("Fix all build errors", max_iterations=50)
    print(f"Status: {mission.status.value}")

asyncio.run(fix())
```

## Architecture
```
quimera/
├── engineer_v5.py          # Iterative Engineer Loop (while, multi-patch)
├── detection_engine.py     # Juliet-calibrated CWE detection
├── data_flow_analyzer.py   # SSA-based cross-function analysis
├── semantic_hunter.py      # Offline heuristics + LLM
├── continuous_benchmark.py # Weekly benchmark (Juliet + CVEs)
├── patch_memory_v2.py      # Learn from successes AND failures
├── asan_validator.py       # ASan/UBSan crash validation
├── kernel_sandbox.py       # Docker kernel modules
├── juliet_benchmark.py     # NIST Juliet Test Suite
├── orchestrator.py         # 13-phase pipeline
├── knowledge_broker.py     # Multi-source evidence
├── brain.py                # Central coordinator (30+ subsystems)
└── parsers/
    ├── python_parser.py    # AST-based Python analysis
    └── rust_parser.py      # Unsafe Rust block analysis
```

## Honest Status
- Detection rate (Juliet): ~30-50% (est.)
- Auto-fix success rate: ~40% (5 projects)
- Production ready: No — architecture is solid, needs benchmark validation
- 370+ Python modules, 1.2MB project

**Quimera detects real bugs. Path to production: full Juliet benchmark, CVE testing, regression tests.**

## License
MIT
