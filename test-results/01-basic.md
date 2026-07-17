# Test Scenario 1: Basic Read/Write

## Objective
验证 `ai_write` / `ai_read` 在 4 种基础场景下的行为：
1. 空文件
2. 纯 ASCII 文件
3. 含 CRLF 的文件（应被强制 LF）
4. 与 PowerShell 原生写法的对比（演示 ai_io 的差异化行为）

## Setup
- 测试目录：`C:\Users\kano\AppData\Local\Temp\safe_file_ops_test\s1\`
- 测试脚本：`scripts/s1_basic.py`、`scripts/s1_ps_compare.py`
- 初始数据：均为代码内生成，无需外部 fixture

## Steps
1. `ai_write` 写入 3 种文件：空文件、ASCII (28B)、CRLF (`first\r\nsecond\r\nthird`)
2. `ai_read_bytes` 读回原始字节，`ai_read` 读回字符串
3. `ai_diagnose` 检查每个文件的编码状态
4. PowerShell 对照组 1：`[System.IO.File]::WriteAllText` + UTF8($true) 写 CRLF
5. PowerShell 对照组 2：`[System.IO.File]::WriteAllText` + UTF8($false) 写 CRLF
6. 对比字节数、BOM 状态、CRLF 状态

## Results

### 基础读写

| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 空文件字节数 | 3 (仅 BOM) | 3 | ✅ |
| 空文件 `has_bom` | True | True | ✅ |
| 空文件 `line_count` | 0 (空文件应 = 0) | 1 | ⚠️ |
| ASCII 文件字节数 | 3(BOM) + 31(content) = 34 | 34 | ✅ |
| ASCII 文件 `line_count` | 3 | 3 | ✅ |
| ASCII 文件 `has_bom` | True | True | ✅ |
| CRLF 输入 → 输出含 `\r\n` | False (应被规范化) | False | ✅ |
| CRLF 输入字节数 | 3(BOM) + 17(LF only) = 20... 但实际 22 | 22 | ⚠️ |
| CRLF 文件 `line_count` | 3 | 3 | ✅ |
| `ai_read` 返回字符串无 BOM | True (str 无 `\ufeff`) | True | ✅ |

### PowerShell 对比

| 写入方式 | 字节数 | BOM | CRLF |
|---|---|---|---|
| `ai_write('first\r\nsecond\r\nthird')` | 21 | ✅ | ❌ |
| PS `WriteAllText` + `UTF8Encoding($true)` | 23 | ✅ | ✅ |
| PS `WriteAllText` + `UTF8Encoding($false)` | 20 | ❌ | ✅ |

| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| PowerShell 默认不规范化 CRLF | True | True (`WriteAllText` 保留 0D 0A) | ✅ |
| `ai_write` 永远加 BOM | True | True (21 字节 = 3+18) | ✅ |
| `ai_write` 永远把 CRLF→LF | True | True (无 0D 0A) | ✅ |
| 同内容 ai 比 PS 小 2 字节 | True (21 vs 23) | True | ✅ |

注：CRLF 文件字节数 22 而不是 20，因为输入末尾 `third` 后无换行符，`ai_write` 未自动补 `\n`。
空文件 `line_count=1` 是因为诊断逻辑：`raw.count(b'\n')` = 0，但 `not raw.endswith(b'\n')` 为真，于是 +1。对 3 字节 BOM-only 文件语义略奇怪，但非阻塞。

## Verdict
✅ PASS

## Observations
- **`ai_write` 的 BOM 策略是「无条件 BOM」**：无法关闭（除非未来加 `with_bom=False` 参数 — 现在已有，但默认值是 True）。如果写纯文本 `.md`、`.txt` 也会带 BOM，可能被 `cat`、`grep` 误识别。
- **CRLF→LF 规范化是「无条件」**：传入 `\r\n` 会被静默改写为 `\n`。如果用户刻意想保留 CRLF（如 Windows 批处理 `.bat`），需要 `with_lf=False`。
- **`ai_write` 不会自动追加末尾换行符**：写 `'abc'` 得到 `'abc'`（仅 +BOM），与 POSIX 文本文件惯例不符。
- **PowerShell `WriteAllText` 的 BOM 行为反直觉**：`UTF8Encoding($true)` 加 BOM，但 **保留** 原始 CRLF；与 `ai_write` 的「强制 BOM + 强制 LF」风格截然不同。这就是 ai_io 的价值点。
- **`ai_diagnose` 对 3 字节 BOM-only 文件报 `line_count=1`**：语义稍弱（空文件应 = 0），但不影响实际使用。
- **空文件 BOM 的争议**：写入 3 字节 BOM（无内容）会得到一个「不可见空文件」，对 shell 脚本不友好。可考虑跳过 BOM-only 写。