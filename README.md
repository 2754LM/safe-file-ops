# safe-file-ops

> Safe file read/write/modify for AI agents. Prevents encoding corruption, CRLF/LF
> line ending drift, and silent BOM loss when editing source code.

A single-file Python module (`scripts/ai_io.py`) plus a Claude/OpenCode skill
wrapper. Drop it into any project, or load it as a skill, and your AI agent will
stop corrupting `你好世界` into `浣犲ソ涓栫晫`.

---

## Table of Contents

- [What is this?](#what-is-this)
- [The Problem](#the-problem)
- [Why Python](#why-python)
- [Features](#features)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [API Reference](#api-reference)
- [Integration with AI Agents](#integration-with-ai-agents)
- [Use Cases](#use-cases)
- [Test Results](#test-results)
- [License](#license)
- [Author](#author)

---

## What is this?

`safe-file-ops` is a small file I/O toolkit purpose-built for AI coding agents
(Claude Code, OpenCode, Codex, Cursor, etc.) that routinely need to read and
rewrite existing source files.

The default tools an agent reaches for — PowerShell `Set-Content`, .NET
`File.WriteAllText`, Python `open('w', encoding='utf-8')`, full-file `Write`
overwrites — are deceptively unsafe for source code that contains non-ASCII
text, git-tracked line endings, or BOM markers. This module replaces all of
those with a small set of functions that:

1. Force a consistent encoding (UTF-8 with BOM by default).
2. Force consistent line endings (LF by default).
3. Detect already-corrupted files before touching them.
4. Write atomically (tmp + rename) so a crash mid-write cannot truncate the file.
5. Validate `oldString` match counts before rewriting, so silent no-op edits
   don't slip through.

It is intentionally tiny: ~450 lines of pure Python 3 standard library, zero
dependencies, one file you can vendor or `pip install`.

---

## The Problem

Three failure modes bite agents on Windows + multilingual codebases. All three
are silent: `git diff` may show the file as "changed" but with garbled bytes,
and a downstream parser (Vue, Java compiler, XML loader) crashes hours later.

### 1. GBK encoding (PowerShell + Windows)

Windows PowerShell's `Set-Content -Encoding UTF8` does **not** write UTF-8.
It writes UTF-8 *bytes that the OS shell then mislabels as the active code
page*, which on zh-CN systems is CP936/GBK. The result: a file that says
`encoding="utf-8"` in its header but is actually GBK on disk.

```text
# Source (intended UTF-8)
公告标题 = "新版本发布"

# What lands on disk after PowerShell Set-Content
公告鏍囬 = "鏂扮増鏈彂甯�"
```

Symptoms in `git diff`:

```
- 公告标题 = "新版本发布"
+ 公告鏍囬 = "鏂扮増鏈彂甯�"
```

### 2. CRLF / LF mix

Git on Windows checks out `.vue`/`.xml` as CRLF; on Linux/macOS as LF. An
agent that uses a tool which writes whatever line endings the host prefers
produces a diff that is 100% `\r` churn, breaks `prettier`, and trips
`parsers` that reject `\r` before `\n`.

```text
# Vue parser error on CRLF in <template>
[vue/compiler-sfc] SyntaxError: Unexpected CR character
```

### 3. Lost BOM

Windows editors (and some CLI tools) strip the UTF-8 BOM (`EF BB BF`) on
rewrite. For files that downstream consumers *expect* to be UTF-8-BOM (e.g.
SQL Server `sqlcmd`, some Java compilers in zh-CN locale, certain legacy
config loaders), the result is `???` everywhere in the rendered output.

```sql
-- BOM present:    -- 注释正常显示
-- BOM stripped:   -- ???????
PRINT N'订单已完成';
```

`ai_write(path, text)` solves all three by writing exactly
`BOM + UTF-8(bytes) + LF-only-lines`, atomically, every time.

---

## Why Python

Python is the only scripting language guaranteed to be installed on every
machine an agent runs on: macOS, Linux, Windows, CI containers, devcontainers,
Codespaces. The whole module is one file using only `os`, `re`, `shutil`,
`argparse` — no `pip install`, no virtualenv, no native extension. If the agent
can spawn a shell, it can run this.

The trade-off: one extra `python` invocation per file op. In practice this is
negligible (< 20 ms for a typical source file) and well worth the correctness
guarantee.

---

## Features

| Feature                          | Description                                                                                  |
|----------------------------------|----------------------------------------------------------------------------------------------|
| UTF-8 BOM enforced on write      | Default `with_bom=True` writes `EF BB BF` prefix; opt out for `.py`/`.json`/`.md` if needed. |
| LF enforced on write             | `with_lf=True` normalizes `\r\n` and bare `\r` to `\n` before writing.                       |
| GBK corruption detection         | `ai_diagnose` flags files containing known mojibake characters (`U+9322` 鏈, `U+9127` 鈧, etc.). |
| Atomic write                     | Writes to `path.tmp`, `fsync`, then `os.replace` — no half-written files.                    |
| Backup / restore                 | One-call `ai_backup` + `ai_restore` for risky edits.                                         |
| Strict replace validation        | `ai_replace(..., expected_count=N)` raises `ValueError` on mismatch — no silent no-ops.      |
| Regex replace                    | `ai_replace_regex` with the same safety guarantees.                                          |
| Multi-file batch                 | `ai_replace_in_files` returns a per-file result dict.                                       |
| Zero dependencies                | Pure Python 3 standard library.                                                              |
| CLI                              | `python ai_io.py diagnose <file>` for emergency inspection.                                 |

---

## Installation

Three options, pick one.

### Option A: Single-file copy (simplest)

```bash
cp scripts/ai_io.py /your/project/tools/ai_io.py
```

Then in your agent code:

```python
import sys
sys.path.insert(0, '/your/project/tools')
from ai_io import ai_read, ai_write, ai_replace, ai_diagnose
```

### Option B: Git submodule

```bash
cd /your/project
git submodule add https://github.com/2754LM/safe-file-ops vendor/safe-file-ops
```

Reference as `vendor/safe-file-ops/scripts/ai_io.py`.

### Option C: pip install (placeholder)

A `pyproject.toml` is not yet published. To install once it is:

```bash
pip install safe-file-ops
```

This will expose the same functions at the package root.

---

## Quick Start

```python
import sys
sys.path.insert(0, 'scripts')
from ai_io import ai_read, ai_write, ai_replace, ai_diagnose

# 1. Diagnose first (cheap, ~50 tokens of output)
diag = ai_diagnose('src/components/Hello.vue')
print(diag)
# {'exists': True, 'has_bom': True, 'is_utf8_valid': True,
#  'is_gbk_decodable': False, 'has_crlf': False,
#  'is_corrupted': False, 'encoding_guess': 'utf-8-bom', ...}

# 2. Write — atomic, UTF-8 with BOM, LF only
ai_write('hello.txt', '你好世界\n')

# 3. Read — auto-handles BOM, falls back to GBK if needed
text = ai_read('hello.txt')
assert text == '你好世界\n'

# 4. Replace — validates match count, raises on miss
count = ai_replace('hello.txt', '你好世界', 'Hello World')
assert count == 1
```

Standard workflow for any risky edit:

```python
diag = ai_diagnose(path)
if diag.get('is_corrupted'):
    # File already broken — recover first, do not modify
    subprocess.run(['git', 'checkout', '--', path])

ai_backup(path)
ai_replace(path, old_str, new_str, expected_count=1)

new_diag = ai_diagnose(path)
assert not new_diag['has_crlf']
assert not new_diag['is_corrupted']
```

---

## API Reference

All functions live in `scripts/ai_io.py`. Default arguments are tuned for source
files in git repos with multilingual content.

### Reading

| Function                       | Returns | Description                                          |
|--------------------------------|---------|------------------------------------------------------|
| `ai_read(path, force_strict=False, fallback_encoding='gbk')` | `str \| None` | Read text. Auto-detects BOM, tries UTF-8, falls back to GBK, then latin-1. Returns `None` if file missing. |
| `ai_read_bytes(path)`          | `bytes` | Raw bytes (use for diagnosis or hash comparison).    |

### Writing

| Function                       | Returns | Description                                          |
|--------------------------------|---------|------------------------------------------------------|
| `ai_write(path, text, with_bom=True, with_lf=True, create_backup=False)` | `None` | Atomic write. `with_bom=True` → UTF-8-BOM. `with_lf=True` → normalize to LF. |

### Modifying

| Function                       | Returns | Description                                          |
|--------------------------------|---------|------------------------------------------------------|
| `ai_replace(path, old, new, expected_count=None, with_bom=True, with_lf=True)` | `int` | Replace `old` with `new`. Raises `ValueError` if `old` not found or count mismatch. Returns actual count. |
| `ai_replace_regex(path, pattern, replacement, expected_count=None, flags=0, with_bom=True, with_lf=True)` | `int` | Regex replace. Same semantics as `ai_replace`. |
| `ai_replace_in_lines(path, old, new, line_predicate, **kwargs)` | `int` | Replace only in lines where `line_predicate(line)` is truthy. |
| `ai_replace_in_files(files, old, new, **kwargs)` | `dict[str, int \| str]` | Batch version. Per-file result is `int` count or `'ERROR: ...'` / `'NOT_FOUND'`. |
| `ai_replace_regex_in_files(files, pattern, replacement, **kwargs)` | `dict[str, int \| str]` | Batch regex version. |

### Diagnosing

| Function                       | Returns | Description                                          |
|--------------------------------|---------|------------------------------------------------------|
| `ai_diagnose(path)`            | `dict`  | Returns keys: `exists`, `size`, `line_count`, `has_bom`, `is_utf8_valid`, `is_gbk_decodable`, `has_crlf`, `is_corrupted`, `encoding_guess`. |
| `ai_find(path, pattern, is_regex=False, use_gbk=False)` | `dict \| None` | First match. Dict has `line` (1-indexed), `col` (1-indexed), `match`, `start` (char offset). `None` if not found. |

### Backup / Restore

| Function                       | Returns | Description                                          |
|--------------------------------|---------|------------------------------------------------------|
| `ai_backup(path, backup_suffix='.bak')` | `str \| None` | Copies `path` to `path.bak`. Overwrites existing backup. Returns backup path or `None`. |
| `ai_restore(backup_path, target_path=None, backup_suffix='.bak')` | `str` | Restore from backup. `target_path=None` → strip suffix. |

### CLI

```bash
python scripts/ai_io.py diagnose <path>
python scripts/ai_io.py read <path>
python scripts/ai_io.py find <path> '<pattern>' [--regex]
python scripts/ai_io.py replace <path> '<old>' '<new>' [--count N]
```

CLI is for emergency inspection. In agent code, import the Python functions.

---

## Integration with AI Agents

This is the primary use case. The skill wraps `ai_io.py` with a short
description so the agent loads it on the right triggers.

### Claude Code / OpenCode

Copy the whole repo into your skills directory:

```bash
# Linux / macOS / WSL
cp -r safe-file-ops ~/.claude/skills/safe-file-ops

# Windows PowerShell
Copy-Item -Recurse safe-file-ops "$env:USERPROFILE\.claude\skills\safe-file-ops"
```

Structure expected:

```
~/.claude/skills/safe-file-ops/
├── SKILL.md
├── scripts/
│   └── ai_io.py
├── agents/
│   └── openai.yaml
└── README.md
```

The agent will pick up `SKILL.md` automatically. Its `description:` field is the
trigger:

> Safe file read/write/modify for AI agents. Prevents encoding corruption
> (GBK), CRLF/LF line ending issues, and silent data loss when editing source
> files. Use this skill whenever reading, writing, or modifying existing files
> in any project (especially those with multi-byte characters like Chinese,
> Japanese, or emoji). Triggers on file operations involving `.vue` / `.java`
> / `.js` / `.ts` / `.xml` / `.json` / `.md` / `.py` / `.sql` / `.yml` files in
> any language.

Triggers activate on any of:

- Non-ASCII content (Chinese, Japanese, Korean, emoji) in the file.
- File extensions: `.vue`, `.java`, `.xml`, `.ts`, `.js`, `.json`, `.md`, `.py`, `.sql`, `.yml`.
- Evidence of prior corruption: `鏈` `鍒` `宸` characters in `git diff`.
- File in a git repo where clean diffs matter.

### Codex

Place `scripts/ai_io.py` somewhere on the agent's `PYTHONPATH` and reference it
from your `AGENTS.md`:

```markdown
## File I/O
Always use `from ai_io import ai_read, ai_write, ai_replace, ai_diagnose`
instead of raw `open()` / `Write` tool calls. Diagnose files before changing.
```

### Cursor

Cursor reads `.cursorrules`. Add:

```text
For any file read/write/modify, prefer the safe-file-ops helpers in
scripts/ai_io.py. Never call open() in UTF-8 mode without BOM for .vue / .java
/ .xml / .ts files. Diagnose first; if is_corrupted=True, git checkout
before modifying.
```

### Generic / Custom Agents

Any agent that can run shell or import Python can use the module directly. The
minimum integration:

1. Vendor `scripts/ai_io.py` into the agent's tool tree.
2. In the agent's system prompt, add: "Use `ai_replace` instead of full-file
   rewrites; use `ai_diagnose` before any edit; never write UTF-8 without BOM
   to `.vue` / `.java` / `.xml` files."
3. Wire the `openai.yaml` `default_prompt` into the agent's UI metadata if it
   supports that schema.

---

## Use Cases

### Editing a Vue component with Chinese template

```python
diag = ai_diagnose('src/components/Hello.vue')
# has_bom=True, is_utf8_valid=True, has_crlf=False  ← expected

ai_replace(
    'src/components/Hello.vue',
    old='<h1>{{ title }}</h1>',
    new='<h1>{{ title }} — 你好</h1>',
    expected_count=1,
)
# File now has BOM, LF only, no GBK contamination.
```

### Editing a Java source file with Chinese comments

```python
# 注释：处理订单状态
ai_replace(
    'src/main/java/com/example/OrderService.java',
    old='// TODO: implement',
    new='// TODO: 实现订单取消逻辑',
    expected_count=1,
)
```

BOM is preserved (some javac configs in zh-CN locale require it); CRLF is
normalized to LF so Git diffs stay clean.

### Batch-editing XML configs

```python
results = ai_replace_in_files(
    files=[
        'config/web.xml',
        'config/spring-beans.xml',
        'config/logback.xml',
    ],
    old='${app.version}',
    new='2.1.0',
    expected_count_per_file=1,
)
# {'config/web.xml': 1, 'config/spring-beans.xml': 1,
#  'config/logback.xml': 'ERROR: pattern not found in ...'}
```

The per-file dict tells you exactly which file failed and why — no silent
partial rollouts.

### Detecting pre-existing GBK corruption

```python
for path in suspicious_files:
    d = ai_diagnose(path)
    if d['is_corrupted']:
        print(f'CORRUPTED: {path} — recommend git checkout')
        # 不要 ai_replace; 先恢复
        subprocess.run(['git', 'checkout', '--', path])
```

`is_corrupted=True` means the file already contains known mojibake characters
(`U+9322` 鏈, `U+9127` 鈧, `U+9335` 錵, etc.) — PowerShell's fingerprint.
The diagnostic is regex-based and runs in O(file size).

### Cross-platform collaboration

Developer on Windows writes a file with `ai_write` → file lands in git as
UTF-8-BOM + LF. Developer on Linux pulls, opens in vim, runs the Java
compiler, deploys to a Linux container — all stages see the same bytes. No
code-page negotiation, no CRLF surprises, no `???` in production logs.

---

## Test Results

### A/B comparison: with vs without the skill

Same task: edit a 926-byte GBK-encoded Java file, replace 5 Chinese strings.
Two agents run in parallel, no skill vs. with `safe-file-ops`.

| Metric | Agent A (no skill) | Agent B (with skill) |
|---|---|---|
| Approach | PowerShell `.NET` `[System.Text.Encoding]::GetEncoding(936)` | `ai_replace()` x5 |
| Lines of code | ~15 lines PowerShell pipeline | 5 one-liners |
| Result file size | 924 B | 1028 B (+104) |
| BOM attached | No | Yes (EF BB BF) |
| Final encoding | GBK (unchanged) | UTF-8 BOM (upgraded) |
| UTF-8 decodable | No | Yes |
| GBK decodable | Yes | No |
| `is_corrupted` after | True | False |
| Modifications completed | 5/5 | 5/5 |

**Both succeeded.** The skill-encoded defaults (BOM + LF + UTF-8) gave a
better long-term outcome: cross-platform safe, Git-diff friendly, Java
compiler happy. Agent A preserved the original GBK encoding by explicitly
using code page 936 — a piece of Windows / .NET knowledge the skill
encodes for free.

**Full report**: [`test-results/COMPARISON.md`](test-results/COMPARISON.md)

### Regression test suite (12 cases)

```
PASS: A_basic_readwrite
PASS: B_chinese_bom
PASS: C_require_utf8_guard
PASS: D_batch_replace
PASS: E_regex_replace
PASS: F_expected_count
PASS: G_not_found
PASS: H_backup_restore
PASS: I_diagnose_mojibake        (GBK byte stream)
PASS: J_cjk_ext_a_mojibake       (CJK Extension A dense text)
PASS: K_no_false_positive        (normal Chinese)
PASS: L_no_false_positive_var    (Chinese + variable names)
```

Run locally:

```bash
python test-results/../scripts/ai_io.py --selftest
# or just the regression script from a clone:
python -c "import sys; sys.path.insert(0, 'scripts'); from ai_io import *; ..."
```

See [`test-results/REGRESSION.md`](test-results/REGRESSION.md) for details.

---

## Encoding Rules Cheat Sheet

| File type | `with_bom` | `with_lf` | Notes |
|-----------|------------|-----------|-------|
| `.vue` / `.java` / `.xml` / `.ts` / `.js` | `True` | `True` | Source in git, may be consumed by zh-CN locale tools. |
| `.py`                       | `False` | `True` | PEP 8 forbids BOM. |
| `.json`                     | `False` | `True` | `json.tool` rejects BOM. |
| `.md`                       | `False` | `True` | Most renderers handle either, but LF is canonical. |
| `.sh` / `.bash`             | `False` | `True` | POSIX requires LF. |
| `.sql`                      | `True`  | `True` | `sqlcmd` and some drivers expect BOM. |
| `.yml` / `.yaml`            | `False` | `True` | PyYAML rejects BOM in some configs. |

The default (`ai_write` with no args) writes UTF-8 with BOM + LF. Override
only when you know the consumer rejects BOM (typically `.py` / `.json` /
`.yml`).

---

## Common Mistakes to Avoid

| Don't                                              | Do                                                    |
|----------------------------------------------------|-------------------------------------------------------|
| PowerShell `Set-Content -Encoding UTF8`            | `ai_write(path, text)`                                |
| `[IO.File]::WriteAllText(path, text)` no encoding  | `ai_write(path, text, with_bom=True)`                 |
| `open('w', encoding='utf-8')`                      | `ai_write(path, text)`                                |
| `text.replace()` without verifying match count     | `ai_replace(path, old, new, expected_count=N)`        |
| PowerShell `Get-Content` returning GBK bytes       | `ai_read(path)`                                       |
| "Fixing" a GBK-corrupted file by re-encoding       | `git checkout -- file` then `ai_read`                 |
| Full-file rewrite when 5 lines changed             | `ai_replace` — diff stays minimal                     |

---

## License

MIT. See `LICENSE` (or add one if publishing).

---

## Author

kano / 2754LM

Contributions welcome: open an issue with a sample file that triggered
corruption, and the diagnostic output.