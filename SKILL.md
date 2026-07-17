---
name: safe-file-ops
description: Safe file read/write/modify for AI agents. Prevents encoding corruption (GBK), CRLF/LF line ending issues, and silent data loss when editing source files. Use this skill whenever reading, writing, or modifying existing files in any project (especially those with multi-byte characters like Chinese, Japanese, or emoji). Triggers on file operations involving .vue / .java / .js / .ts / .xml / .json / .md / .py / .sql / .yml files in any language.
metadata:
  short-description: Safe file I/O to prevent encoding corruption
---

# Safe File Ops

When AI agents modify files in a project, common tools (PowerShell `Set-Content`, `WriteAllText`, full file overwrites) cause silent data corruption: GBK encoding for multi-byte text, CRLF line endings triggering parser bugs, and lost BOM markers. This skill provides a single Python module (`scripts/ai_io.py`) that handles all file I/O safely.

## When to Use This Skill

**Use this skill for ANY file read/write/modify operation**, especially when:
- The file contains non-ASCII characters (Chinese, Japanese, Korean, emoji)
- The file is in a git repository and you want clean diffs
- You've encountered GBK corruption characters like `鏈` `鍒` `宸` in `git diff` output
- The file is `.vue` / `.java` / `.xml` / `.ts` / `.py` and you need to preserve BOM
- You need to fix CRLF line endings (some parsers reject `\r` before `\n`)

**Do not use raw `open('w')` / PowerShell `Set-Content` / `WriteAllText`** — these cause encoding corruption.

## Core API

All functions are in `scripts/ai_io.py`. Import pattern:

```python
import sys, os
sys.path.insert(0, '<path-to-skill>/scripts')
from ai_io import (
    ai_read, ai_write, ai_replace, ai_replace_regex,
    ai_diagnose, ai_find, ai_backup, ai_restore,
)
```

### Read
- `ai_read(path, force_strict=False)` — auto-detect BOM, fallback to GBK
- `ai_read_bytes(path)` — raw bytes (for diagnosis)

### Write
- `ai_write(path, text, with_bom=True, with_lf=True, create_backup=False)` — atomic write, uniform encoding

### Modify
- `ai_replace(path, old, new, expected_count=None, require_utf8=False)` — raises `ValueError` if `old` not found; `require_utf8=True` rejects GBK files
- `ai_replace_regex(path, pattern, replacement, expected_count=None, flags=0, require_utf8=False)` — same semantics with regex
- `ai_replace_in_files(files, old, new)` — batch version

### Diagnose
- `ai_diagnose(path)` — returns dict with `has_bom`, `is_utf8_valid`, `is_gbk_decodable`, `has_crlf`, `is_corrupted`, `encoding_guess`
- `ai_find(path, pattern, is_regex=False)` — find first match position

### Backup
- `ai_backup(path, backup_suffix='.bak')` — copies to `path.bak`
- `ai_restore(backup_path, target_path=None)` — restores from backup

## Standard Workflow

For ANY file modification, follow this sequence:

```
1. DIAGNOSE first
   diag = ai_diagnose('path/to/file')
   if diag.get('is_corrupted'):
       # File already broken — recover from git or backup, do not modify
       subprocess.run(['git', 'checkout', '--', 'path/to/file'])
       diag = ai_diagnose('path/to/file')

2. BACKUP before modifying (optional, for risky changes)
   ai_backup('path/to/file')

3. REPLACE using ai_replace
   count = ai_replace('path/to/file', 'old_str', 'new_str')

4. VERIFY after modifying
   new_diag = ai_diagnose('path/to/file')
   assert new_diag['has_crlf'] == False
   assert new_diag['is_corrupted'] == False
```

## Encoding Rules

| File type | Recommended settings |
|-----------|---------------------|
| `.vue` / `.java` / `.xml` / `.ts` / `.js` (source in git) | `with_bom=True, with_lf=True` |
| `.py` (modern) | `with_bom=False, with_lf=True` |
| `.json` | `with_bom=False, with_lf=True` |
| `.md` | `with_bom=False, with_lf=True` |
| `.sh` / `.bash` | `with_bom=False, with_lf=True` |

The default (`ai_write` with no args) writes UTF-8 with BOM + LF, which is safe for most source files.

## Common Mistakes to Avoid

| Don't | Do |
|------|-----|
| `Set-Content -Encoding UTF8` in PowerShell | `ai_write(path, text)` |
| `[IO.File]::WriteAllText(path, text)` without `Encoding` | `ai_write(path, text, with_bom=True)` |
| `open('w', encoding='utf-8')` (drops BOM, may add CRLF) | `ai_write(path, text)` |
| `text.replace()` without verifying match count | `ai_replace(path, old, new, expected_count=N)` |
| Read file via PowerShell `Get-Content` (returns GBK garbled bytes) | `ai_read(path)` |
| Try to "fix" a GBK-corrupted file by re-encoding | `git checkout -- file` then `ai_read` |

## Recovery from Corruption

If `ai_diagnose` reports `is_corrupted=True`:
1. **Stop. Do not modify.**
2. Find the original source:
   - If git: `git checkout -- path/to/file`
   - If `.bak` exists: `ai_restore('path/to/file.bak')`
   - Otherwise: ask the user to re-paste the file content
3. Re-run `ai_diagnose` to confirm `is_corrupted=False`
4. Resume normal workflow

## CLI Usage

```bash
# Diagnose a file
python scripts/ai_io.py diagnose path/to/file

# Find a string
python scripts/ai_io.py find path/to/file 'oldString' --regex

# Replace (use with caution — direct file modification)
python scripts/ai_io.py replace path/to/file 'old' 'new' --count 1
```

The CLI is for emergency use; in code, prefer importing the Python functions.

## Token-Efficiency Notes

- `ai_diagnose` is cheap (~50 tokens of output) — call it freely before any modification
- `ai_read` returns the entire file content — for large files, use `grep` to locate first
- `ai_replace` validates `old` exists before writing — saves a wasted write
- For multi-file patterns, prefer `ai_replace_in_files` over looping
- The skill is loaded once; the module is small (~350 lines) — minimal context overhead

## When NOT to Trigger

This skill is for **file I/O safety**. Do not use it for:
- Creating new files from scratch (use the standard `write` tool)
- Network requests (use the bash tool directly)
- Database operations
- Pure reasoning about code (just read the file with `read` tool, no need to trigger this skill)

If the user asks a question like "what does this file do?" — just read it, don't trigger this skill.
