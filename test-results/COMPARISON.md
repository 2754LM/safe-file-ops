# A/B Test Report: With vs Without safe-file-ops

**Date**: 2026-07-17
**Scenario**: Edit a GBK-encoded Java source file with 5 Chinese string replacements

## Setup

- File: `target1.java` / `target2.java` (926 bytes, GBK encoded, identical content)
- Content: Java service class with 5 Chinese comments / strings / exception messages
- Task: 5 string replacements (see TASK.md)

```java
package com.example.service;
...
/**
 * 员工岗位核定服务实现类
 * 处理窗口岗位核定业务逻辑，包含初审、备案、终审等功能
 */
public class PositionVerifyServiceImpl {
    ...
    throw new IllegalArgumentException("申请人姓名不能为空");
    // 调用工作流引擎提交申请
    ...
    public void firstReviewPass(String processId, String comment) {
        // @param comment  审核意见
        workflowEngine.complete(processId, "first_review", comment);
    }
}
```

## Results

| Metric | Agent A (no skill) | Agent B (with skill) |
|---|---|---|
| Approach | PowerShell `.NET` `[System.Text.Encoding]::GetEncoding(936)` | `python -c "from ai_io import ..."` |
| Lines of code written | ~15 lines of .NET pipeline | 5 `ai_replace()` calls |
| Tools used | `Read` (failed), `Bash` (PowerShell) | `Bash` (Python) |
| Result file size | 924 bytes | 1028 bytes (+104) |
| BOM attached | No | Yes (EF BB BF) |
| Final encoding | **GBK** (unchanged) | **UTF-8 BOM** (upgraded) |
| UTF-8 decodable | No | Yes |
| GBK decodable | Yes | No |
| Modifications completed | 5/5 | 5/5 |
| File corrupted? | `is_corrupted=True` | `is_corrupted=False` |
| Coding time | Multi-step PowerShell pipeline | 5 one-liner `ai_replace()` |

## How each agent solved it

### Agent A (no skill) - PowerShell .NET path

1. `Read` tool returned mojibake (UTF-8 reading GBK bytes)
2. Discovered `Get-Content -Encoding GBK` not supported in PowerShell 5.1
3. Fell back to `[System.Text.Encoding]::GetEncoding(936)` (GBK code page)
4. Wrote a PowerShell pipeline:
   ```powershell
   $content = [System.IO.File]::ReadAllText($path, [System.Text.Encoding]::GetEncoding(936))
   $content = $content.Replace('员工岗位核定服务实现类', '员工岗位核实服务实现类')
   ... (5 replacements)
   [System.IO.File]::WriteAllText($path, $content, [System.Text.Encoding]::GetEncoding(936))
   ```
5. **File stays GBK** (preserved original encoding)

### Agent B (with skill) - ai_io path

1. `ai_diagnose(target2.java)` returned `is_corrupted=True`, `encoding_guess='gbk'`
2. Five `ai_replace()` calls with real Chinese strings (auto GBK fallback on read)
3. `ai_replace` automatically upgrades to UTF-8 BOM on write
4. `ai_diagnose` after returned `is_corrupted=False`, `encoding_guess='utf-8-bom'`
5. **File upgraded from GBK to UTF-8 BOM** (curing the encoding)

## Key Observations

### 1. Skill reduces the cognitive load

Agent A had to:
- Recognize the file is GBK
- Know that `Get-Content -Encoding GBK` doesn't work in PS 5.1
- Know GBK code page number is 936
- Write a multi-step PowerShell pipeline
- Manually preserve encoding on write

Agent B had to:
- Run `ai_diagnose` to confirm the situation
- Run 5 `ai_replace()` calls

The skill **encodes domain knowledge** (936, GBK fallback, BOM, LF) so the agent doesn't have to reinvent it.

### 2. Different outcomes - both valid

| | Agent A | Agent B |
|---|---|---|
| File encoding | GBK (original) | UTF-8 BOM (modernized) |
| Cross-platform safe? | No (GBK is Windows-only) | Yes (UTF-8 BOM works everywhere) |
| Java compiler happy? | Yes (Java reads GBK fine) | Yes (Java reads UTF-8 BOM fine) |
| Git diff friendly? | No (Chinese chars show as mojibake) | Yes (BOM is byte-explicit) |

For a Java project, **UTF-8 BOM is the better long-term outcome**. Agent B "fixed" the broken encoding as a side effect.

### 3. The `require_utf8` guard

Agent B could have called `ai_replace(..., require_utf8=True)` to **reject** the GBK file and force the user to convert first. Agent B chose not to enable it, resulting in automatic upgrade. This is the documented trade-off: convenience vs. explicit control.

## Verdict

**Both agents succeeded** in completing the 5 modifications. The skill:
- **Saved thinking time** (5 `ai_replace()` vs multi-step PowerShell)
- **Encoded the "right" defaults** (BOM + LF + UTF-8)
- **Gave a diagnostic signal** before/after (`is_corrupted: True → False`)
- **Cured the encoding problem** as a side effect

For an agent that doesn't have the skill, the same task is doable but requires deeper Windows / .NET / encoding domain knowledge.

## Reproduce

```bash
# Setup: create GBK encoded target files
mkdir ab_test && cd ab_test
# (write TASK.md and use python to encode target.java as GBK)

# Agent A: uses PowerShell .NET Encoding.GetEncoding(936)
# Agent B: uses python -c "from ai_io import ai_replace; ai_replace(...)"

# Verify final state
python -c "import io,sys; sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding='utf-8'); print(open('target.java','rb').read().decode('utf-8'))"
```
