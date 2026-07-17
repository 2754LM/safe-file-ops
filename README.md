# safe-file-ops

AI Agent 文件读写工具，零依赖单文件 Python 模块，解决 AI Agent 改源码时的**编码损坏**问题。

## 这是什么

`scripts/ai_io.py`（~12KB，0 依赖），5 个核心 API：

| API | 作用 |
|---|---|
| `ai_read(path)` | 读，自动 BOM + GBK fallback |
| `ai_write(path, text)` | 写，原子写入 |
| `ai_replace(path, old, new)` | 精准替换 |
| `ai_diagnose(path)` | 诊断：编码/BOM/CRLF/mojibake |
| `ai_replace_in_files(...)` | 批量 |

## 设计原则

本工具**不做任何预设**。编码、换行、BOM 的选择权在用户手中。

- 首次调用 `ai_write` 修改已存在文件时 → 检测当前编码 → 询问用户"保持原样 / 转 UTF-8 / 自定义"
- 首次调用 `ai_write` 创建新文件时 → 根据扩展名提出建议 → 询问用户确认
- 用户选择后同一会话内不再重复询问
- 非交互模式（`interactive=False`）跳过所有提问，按入参执行

支持任意编码：`utf-8` / `gbk` / `latin-1` / `shift-jis` / `big5` / `utf-8-sig(BOM)` / 任何 Python codecs 支持的编码。

## mojibake 检测

3 个独立统计信号（不依赖字符枚举表）：

1. **UTF-8 解码失败** — GBK 字节流常含非法 UTF-8 字节
2. **GBK 字节密度** — 0x81-0xFE > 30% + UTF-8 解码失败
3. **CJK 扩展 A 区密度** — U+3400~U+4DBF 字符 > 5%

任意命中判损坏。

## 安装

```bash
# 作为 Claude/OpenCode skill
cp -r . ~/.claude/skills/safe-file-ops/

# 或单文件
cp scripts/ai_io.py your-project/
```

## License

MIT
