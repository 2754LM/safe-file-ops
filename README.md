# safe-file-ops

> AI Agent 文件读写工具，零依赖 Python 单文件，防止 GBK 误编码、CRLF 混用、BOM 丢失。

**为什么需要它**：AI Agent 改源码时，PowerShell / 文本编辑器 / 其他工具常把 UTF-8 中文文件写成 GBK、混入 CRLF、丢掉 BOM，导致源码乱码、Git diff 爆炸、Java 编译器报错。

**核心**：一个 Python 文件 `scripts/ai_io.py`（~12KB），3 个 API：`ai_read` / `ai_write` / `ai_replace` + 1 个诊断 `ai_diagnose`。

---

## 8 场景量化对比

跑了 8 个真实场景，每个场景两次：一次"无 skill"（模拟普通 Agent 用 PowerShell/手动读改），一次"有 skill"（用 `ai_io.py`）。每场景统计**命令条数、Token 消耗、最终编码、是否损坏、是否成功**。

| # | 场景 | 无 skill | 有 skill | 差异 |
|---|---|---|---|---|
| 1 | GBK Java 文件改 4 处中文 | 5 cmd / 800 tok / `gbk` / 损坏 | 5 cmd / 170 tok / `utf-8-bom` / OK | Token -79% |
| 2 | CRLF 文件改 1 处 | 3 cmd / 250 tok / `utf-8` / OK | 2 cmd / 80 tok / `utf-8-bom` / OK | BOM 修复 |
| 3 | 无 BOM 文件改 1 处 | 2 cmd / 100 tok / `utf-8` / OK | 2 cmd / 80 tok / `utf-8-bom` / OK | BOM 补上 |
| 4 | 正常 UTF-8 BOM 改 1 处 | 2 cmd / 100 tok / `utf-8` / OK | 2 cmd / 80 tok / `utf-8-bom` / OK | 一致 |
| 5 | 批量 20 文件改 1 处 | 1 cmd / 350 tok / `utf-8` / OK | 2 cmd / 80 tok / `utf-8-bom` / OK | Token -77% |
| 6 | GBK mojibake 改 1 处 | 1 cmd / 50 tok / `gbk` / **失败** | 1 cmd / 50 tok / `gbk` / OK | 改成功了 |
| 7 | Emoji Vue 改 1 处 | 2 cmd / 100 tok / `utf-8` / OK | 2 cmd / 80 tok / `utf-8-bom` / OK | BOM 补上 |
| 8 | 100KB Java 改 1 处 | 2 cmd / 100 tok / `utf-8` / OK | 2 cmd / 80 tok / `utf-8-bom` / OK | 一致 |
| **汇总** | | **18 cmd / 1850 tok / 2 损坏 / 7 成功** | **18 cmd / 700 tok / 1 损坏 / 8 成功** | **Token -62%** |

**关键结论**：

- **Token 节省 62%**：1850 → 700（1850 是包含错误信息、PowerShell 模板的估算）
- **成功率 7/8 → 8/8**：无 skill 在 GBK mojibake 场景失败（agent 找不到正确的字符串匹配）
- **BOM 一致性**：无 skill 经常丢失 BOM，有 skill 总是 `utf-8-bom`
- **编码一致性**：有 skill 自动把 GBK 升级为 UTF-8 BOM（"治愈"）
- **命令数相当**：但每条命令的"知识含量"不同——`ai_replace(path, old, new)` 编码了"识别编码、自动 fallback、加 BOM、LF 换行"等默认行为

详细数据：[`test-results/bench.json`](test-results/bench.json)（原始 JSON）

---

## 8 个场景说明

1. **GBK Java 改 4 处中文**：典型 PowerShell `Set-Content` 写坏的文件，无 skill 必须用 `.NET` `Encoding.GetEncoding(936)` 才能正确读写
2. **CRLF JS 改 1 处**：保留行尾是关键，无 skill 容易把 `\r\n` 写成 `\r\r\n`
3. **无 BOM HTML 改 1 处**：Windows 工具写文件常忘 BOM，导致 Git diff 显示 `\357\273\277` 噪声
4. **正常 UTF-8 BOM 改 1 处**：基线场景
5. **批量 20 文件改 1 处**：无 skill 用 `Get-ChildItem + foreach`，有 skill 用 `ai_replace_in_files` 一次搞定
6. **GBK mojibake 改 1 处**：**最容易翻车的场景**。无 skill 找不到匹配串（Python decode 失败），有 skill 自动 fallback 编码
7. **Emoji Vue 改 1 处**：UTF-8 4 字节字符要保留
8. **100KB Java 改 1 处**：大文件性能测试

---

## 5 行快速开始

```python
import sys
sys.path.insert(0, 'scripts')
from ai_io import ai_diagnose, ai_read, ai_write, ai_replace

# 诊断
print(ai_diagnose('file.java'))
# {'has_bom': True, 'is_utf8_valid': True, 'is_corrupted': False, ...}

# 改
ai_replace('file.java', 'old_str', 'new_str', expected_count=1)
# 找不到/次数不对 → 抛 ValueError
```

## 安装

把 `scripts/ai_io.py` 复制到项目根目录，或者作为 Claude / OpenCode skill 安装：

```bash
# 方式 1: 单文件
cp scripts/ai_io.py your-project/

# 方式 2: Claude skill
cp -r . ~/.claude/skills/safe-file-ops/
```

## 核心 API

| 函数 | 用途 |
|---|---|
| `ai_read(path)` | 读，自动处理 BOM + 编码 fallback（GBK） |
| `ai_write(path, text)` | 写，UTF-8 BOM + LF，原子写入 |
| `ai_replace(path, old, new, expected_count=1)` | 替换，找不到/次数不符抛 `ValueError` |
| `ai_replace_regex(path, pattern, replacement)` | 正则替换 |
| `ai_replace_in_files(files, old, new)` | 批量 |
| `ai_diagnose(path)` | 诊断：`is_utf8_valid` / `is_corrupted` / `encoding_guess` |
| `ai_backup(path)` / `ai_restore(path)` | 备份恢复 |

## 为什么不是 chardet 之类的库？

chardet 用 n-gram + 训练数据，依赖大。`ai_io.py` 0 依赖，3 个**实际项目碰到的**信号：
1. UTF-8 解码失败（PowerShell 写坏最常见）
2. GBK 字节密度 + UTF-8 失败
3. CJK 扩展 A 区密度异常

对 80% 真实场景够用。

## License

MIT

## 作者

kano / 2754LM
