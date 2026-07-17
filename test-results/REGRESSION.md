# Regression Test Summary

**Date**: 2026-07-17  
**Version**: post-fix (generic mojibake detection + require_utf8 guard)  
**Python**: 3.10 / Windows  

## Results: 12/12 PASS

| # | Test | What it verifies | Status |
|---|---|---|---|
| A | Basic read/write | UTF-8 BOM + LF on write, exact roundtrip | ✅ |
| B | Chinese + BOM | Multi-byte chars preserved, BOM attached | ✅ |
| C | require_utf8 guard | GBK file rejected with require_utf8=True | ✅ |
| D | Batch replace | 10 files replaced in one call | ✅ |
| E | Regex replace | Group capture, exact count | ✅ |
| F | expected_count | Multi-match raises when expected_count=1 | ✅ |
| G | Not found | Missing string raises ValueError | ✅ |
| H | Backup/restore | ai_backup → modify → ai_restore recovers | ✅ |
| I | Diagnose GBK | is_corrupted=True, encoding_guess='gbk' | ✅ |
| J | CJK Ext A mojibake | is_corrupted=True for U+3400-4DBF dense text | ✅ |
| K | No false positive | Normal Chinese not flagged | ✅ |
| L | No false positive (vars) | Chinese + variable names not flagged | ✅ |

## Key Bugs Fixed

### Bug 1: Mojibake detection was character-table based (brittle)
**Before**: hardcoded 9 specific code points (U+9322, U+9127, ...) — missed U+93C8「鏈」, U+7E6B「繫」 etc.  
**After**: 3 independent statistical signals:
- UTF-8 decode failure (most reliable)
- GBK byte density (0x81-0xFE > 30%) + UTF-8 decode failure
- CJK Extension A character density (U+3400-4DBF) > 5%

### Bug 2: `ai_replace` silently "healed" GBK files
**Before**: GBK file → `ai_read` fallback to GBK → `ai_write` UTF-8 BOM → original encoding info lost, agent never knew.  
**After**: New `require_utf8=True` parameter rejects non-UTF-8 files with clear error message:
```
File is not valid UTF-8: path/to/file.txt
encoding_guess: gbk
is_corrupted: True
Set require_utf8=False to allow fallback encoding (not recommended)
```
Default behavior unchanged (backward compatible).

## Run

```bash
python regression_test.py
```
