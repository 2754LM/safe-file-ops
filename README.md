# safe-file-ops

AI Agent 文件读写工具，零依赖单文件 Python 模块，解决 AI Agent 改源码时的**编码损坏**问题。

## 这是什么

`scripts/ai_io.py`（~12KB，0 依赖），5 个核心 API：

| API | 作用 |
|---|---|
| `ai_read(path)` | 读，自动处理 BOM + GBK fallback |
| `ai_write(path, text)` | 写，原子写入 |
| `ai_replace(path, old, new)` | 精准替换，找不到/次数不符抛 `ValueError` |
| `ai_diagnose(path)` | 诊断：编码/BOM/CRLF/mojibake |
| `ai_replace_in_files(...)` | 批量 |

## 工作原理

### 默认值的选择

| 默认 | 值 | 原因 |
|---|---|---|
| 编码 | **纯 UTF-8（无 BOM）** | UTF-8 BOM 是 Windows 生态遗留的产物，在大多数现代开发场景中应当避免使用它，用纯 UTF-8（无 BOM）更可靠。BOM 会让 `cat` `grep` `awk` 等 Linux 工具产生噪声，让 Python shebang 失效，让一些编译器报警告。 |
| 换行符 | **LF** | CRLF 在 Vue/Shell/Python 工具链里触发解析 bug。`ai_write` 写之前会把 `\r\n` 和 `\r` 统一成 `\n`。 |
| 读 | **自动 fallback** | UTF-8 失败 → GBK → latin-1 |
| 替换 | **严格匹配** | `old` 必须存在、`expected_count` 不符也抛错——防误改 |
| 写入 | **原子** | `path.tmp` + `os.fsync` + `os.rename`，失败不污染原文件 |

### mojibake 检测（3 个独立统计信号）

不依赖任何字符枚举表：

1. **UTF-8 解码失败**（最强）：GBK 字节流常含非合法 UTF-8 起始字节
2. **GBK 字节密度 + UTF-8 失败**：0x81-0xFE 范围字节占比 > 30% 且 UTF-8 解码失败
3. **CJK 扩展 A 区密度异常**：U+3400-U+4DBF 字符占 > 5%（正常中文 < 0.1%）

任意一个命中即判定损坏。

## 16 场景量化对比

| # | 场景 | 无 skill | 有 skill |
|---|---|---|---|
| 1 | GBK Java 改 4 处中文 | 5 cmd / 800 tok / `gbk` / 损坏 | 4 cmd / 140 tok / `utf-8` / OK |
| 2 | CRLF JS 改 1 处 | 3 / 250 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 3 | 无 BOM HTML 改 1 处 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 4 | 正常 MD 改 1 处 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 5 | 批量 20 文件改 1 处 | 1 / 350 / `utf-8` / OK | 2 / 80 / `utf-8` / OK |
| 6 | GBK mojibake 改 1 处 | 1 / 50 / `gbk` / **失败** | 1 / 50 / `utf-8` / OK |
| 7 | Emoji Vue 改 1 处 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 8 | 100KB Java 改 1 处 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 9 | 网络下载 README | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 10 | JSON 配置 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 11 | Python 源 import | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 12 | SQL 中文条件 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 13 | YAML 配置 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 14 | XML 配置 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 15 | 文件追加行 | 3 / 150 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| 16 | 中文路径文件 | 2 / 100 / `utf-8` / OK | 1 / 50 / `utf-8` / OK |
| **汇总** | | **35 cmd / 2700 tok / 2 损坏 / 15 成功** | **20 cmd / 920 tok / 0 损坏 / 16 成功** |

- **Token -66%**（2700 → 920）
- **命令数 -43%**（35 → 20）
- **成功率 15/16 → 16/16**

详细数据：[`test-results/bench.json`](test-results/bench.json)

## 快速开始

```python
import sys
sys.path.insert(0, 'scripts')
from ai_io import ai_diagnose, ai_read, ai_write, ai_replace

print(ai_diagnose('file.java'))
# {'has_bom': False, 'is_utf8_valid': True, 'is_corrupted': False, ...}

ai_replace('file.java', 'old_str', 'new_str', expected_count=1)
```

## 安装

```bash
# 单文件
cp scripts/ai_io.py your-project/

# Claude/OpenCode skill
cp -r . ~/.claude/skills/safe-file-ops/
```

## 跑测试

```bash
python test-results/bench.py          # 16 场景 A/B
python test-results/regression_test.py  # 10 用例回归
```

## License

MIT
