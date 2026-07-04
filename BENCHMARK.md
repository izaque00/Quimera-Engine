# Quimera Benchmark Suite
# 10 projetos C quebrados com gabarito.
# Métrica: "Quimera consertou X/10?"

## Project 1: Missing return type
- File: broken_return.c
- Error: function returns string but declared int
- Fix: change return type to const char*
- Quimera should: detect error → change type → rebuild → pass

## Project 2: Undefined reference
- File: missing_stub.c
- Error: cleanup_buffer() declared but not implemented
- Fix: add stub implementation
- Quimera should: detect linker error → add stub → rebuild → pass

## Project 3: Double free
- File: double_free.c
- Error: free(x) called twice
- Fix: remove second free or set x=NULL after first
- Quimera should: detect via data flow → suggest fix

## Project 4: Use-after-free
- File: uaf_crash.c
- Error: access freed memory → crash
- Fix: don't access after free, or null-check
- Quimera should: detect via ASan crash → locate UAF

## Project 5: Buffer overflow
- File: buffer_overflow.c
- Error: strcpy without bounds check
- Fix: use strncpy or add bounds check
- Quimera should: detect via Detection Engine → suggest strncpy

## Project 6: Memory leak
- File: memory_leak.c
- Error: malloc without free on error path
- Fix: add free before return
- Quimera should: detect via Detection Engine → suggest fix

## Project 7: Race condition
- File: race_condition.c
- Error: shared counter incremented without lock
- Fix: add mutex or atomic
- Quimera should: detect via Semantic Hunter → suggest lock

## Project 8: Integer overflow
- File: int_overflow.c
- Error: arithmetic without bounds check
- Fix: add bounds check
- Quimera should: detect via Semantic Hunter → suggest check

## Project 9: Null pointer deref
- File: null_deref.c
- Error: malloc result used without NULL check
- Fix: add NULL check
- Quimera should: detect via Detection Engine → suggest check

## Project 10: Format string
- File: format_string.c
- Error: printf with variable format string
- Fix: use printf("%s", var) instead of printf(var)
- Quimera should: detect via Detection Engine → suggest fix
