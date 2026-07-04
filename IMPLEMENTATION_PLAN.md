# Quimera v4 — Implementation Plan

## ✅ DONE: New.zip com projeto completo (1.2MB, 370+ arquivos)

---

## 1. REDUZIR FALSOS POSITIVOS ⏳ → Agora

**Problema:** Detection Engine reporta CWE-476 em linhas de include (#include <stdio.h>).
**Solução:** Adicionar filtro de "linhas ignoráveis" (includes, defines, comentários, linhas vazias).

**Arquivo:** `quimera/detection_engine.py`
**Estimativa:** 30 min

---

## 2. INTEGRAR LLM REAL ⏳ → Agora

**Problema:** SemanticHunter tenta LLM mas faz fallback para offline.
**Solução:** Testar com chave OpenRouter real. Confirmar que Mistral Small detecta underflow e double fetch.

**Arquivo:** `quimera/semantic_hunter.py` + `quimera/llm_config.py`
**Estimativa:** 1h (precisa de chave API real)

---

## 3. BENCHMARK PADRONIZADO ⏳ → Hoje

**Problema:** Não tem como medir progresso.
**Solução:** Criar `test_battery/quimera_benchmark/` com 10 projetos C quebrados.
Cada um com Makefile + bugs conhecidos + gabarito.

**Métrica:** "Quimera consertou X/10 projetos?"

**Arquivos novos:** 10 diretórios em `test_battery/quimera_benchmark/`
**Estimativa:** 2h

---

## 4. GITHUB ACTION ⏳ → Esta semana

**Problema:** Quimera só roda local.
**Solução:** Criar `.github/workflows/quimera.yml` + Docker image.

**Arquivo:** `.github/workflows/quimera-engineer.yml`
**Estimativa:** 2h

---

## 5. LEARNING LOOP ⏳ → Esta semana

**Problema:** Engineer não aprende com fixes anteriores.
**Solução:** Salvar fixes bem-sucedidos em `quimera/patch_memory.py` (já existe!).
Adicionar lookup: "já vi esse padrão antes?"

**Arquivo:** `quimera/patch_memory.py` (melhorar) + `quimera/engineer.py` (integrar)
**Estimativa:** 2h

---

## 6. MULTI-FILE SUPPORT ⏳ → Próxima semana

**Problema:** Engineer olha arquivo por arquivo.
**Solução:** `_try_build()` já faz `make`. Só precisa: (a) identificar QUAL arquivo contém o erro,
(b) aplicar patch no arquivo certo, (c) recompilar projeto inteiro.

**Arquivo:** `quimera/engineer.py`
**Estimativa:** 3h

---

## 7. "FAÇA ESSE DRIVER FUNCIONAR NO KERNEL X" ⏳ → Próximo mês

**Problema:** Requer headers específicos, cross-compilation, dependências.
**Solução:** Docker sandbox com kernel headers pré-instalados.
KnowledgeBroker busca documentação e commits relevantes.

**Arquivos:** `Dockerfile.sandbox` (melhorar) + `quimera/knowledge_broker.py`
**Estimativa:** 1 semana

---

## 8. PYTHON + RUST ⏳ → Próximo mês

**Problema:** Só C.
**Solução:** Data Flow Analyzer é genérico. Precisa de parsers específicos:
- Python: `ast` module (built-in)
- Rust: tree-sitter ou `rust-analyzer`

**Arquivos novos:** `quimera/parsers/python_parser.py`, `quimera/parsers/rust_parser.py`
**Estimativa:** 3-4 dias cada
