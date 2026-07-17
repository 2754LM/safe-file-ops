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

作为 Claude / OpenCode skill 安装后，AI Agent 在改源码时会自动用它——不再需要 agent 自己去想"这文件是不是 GBK"、"要不要加 BOM"、"LF 还是 CRLF"。

## 设计原则

| 默认 | 值 | 原因 |
|---|---|---|
| 编码 | **纯 UTF-8（无 BOM）** | UTF-8 BOM 是 Windows 生态遗留的产物，在大多数现代开发场景中应当避免使用它，用纯 UTF-8（无 BOM）更可靠。BOM 会让 `cat` `grep` `awk` 等 Linux 工具产生噪声，让 Python shebang 失效，让一些编译器报警告。 |
| 换行符 | **LF** | CRLF 在 Vue/Shell/Python 工具链里触发解析 bug |
| 读 | **自动 fallback** | UTF-8 失败 → GBK → latin-1 |
| 替换 | **严格匹配** | `old` 必须存在、`expected_count` 不符抛错——防误改 |
| 写入 | **原子** | `path.tmp` + `os.fsync` + `os.rename`，失败不污染原文件 |

## mojibake 检测

3 个独立统计信号（不依赖任何字符枚举表）：

1. UTF-8 解码失败（GBK 字节流常含非合法 UTF-8 起始字节）
2. GBK 字节密度（0x81-0xFE）> 30% + UTF-8 失败
3. CJK 扩展 A 区（U+3400-U+4DBF）字符占 > 5%

任意一个命中即判定损坏。

## 效果

在 16 个真实场景（GBK / CRLF / mojibake / 批量 / 大文件 / 网络下载 / JSON / YAML / XML / SQL / Python / Vue / 中文路径 / 追加行 / ...）的 A/B 对比中：

- Token 消耗降低 66%
- 命令数减少 43%
- 成功率从 15/16 提升到 16/16（GBK mojibake 场景无 skill 完全失败）
- 自动把 GBK 文件"治愈"为 UTF-8

详细数据：[`test-results/bench.json`](test-results/bench.json)

## 快速开始

作为 skill 安装（推荐）：

```bash
cp -r . ~/.claude/skills/safe-file-ops/
```

或者单文件复制：

```bash
cp scripts/ai_io.py your-project/
```

调用示例：

```python
import sys
sys.path.insert(0, 'scripts')
from ai_io import ai_diagnose, ai_replace

print(ai_diagnose('file.java'))
# {'has_bom': False, 'is_utf8_valid': True, 'is_corrupted': False, ...}

ai_replace('file.java', 'old_str', 'new_str', expected_count=1)
```

## License

MIT
