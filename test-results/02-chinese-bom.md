# Test Scenario 2: Chinese + BOM

## Objective
验证 `ai_write` / `ai_diagnose` 对中文、emoji、GBK 错编码文件的处理：
1. 中文 + emoji 写入后 BOM 与字符完整性
2. `ai_diagnose` 正确识别 GBK 编码文件
3. `ai_diagnose` 正确识别 mojibake（损坏）字符

## Setup
- 测试目录：`C:\Users\kano\AppData\Local\Temp\safe_file_ops_test\s2\`
- 测试脚本：`scripts/s2_chinese_bom.py`
- 测试输入：
  - `chinese.txt`：`你好世界\n这是中文测试\n包含 emoji 😀\n`
  - `gbk_bad.txt`：用 `chinese.encode('gbk')` 写「中文测试ABC这是损坏的文件」
  - `corrupt.txt`：字面写入「鏈接数据库配置错误」（含常见 mojibake 字「鏈」）
  - `pattern_test.txt`：字面写入 U+9322/U+9127 等 garbled-pattern 字符
  - `mojibake_test.txt`：「鏈接失敗」（经典 GBK-as-UTF8 损坏样例）

## Steps
1. `ai_write('chinese.txt', '你好世界\n...')`，验证文件头 3 字节 = `EF BB BF`
2. `ai_read` 读回，验证等于原串
3. `ai_diagnose('gbk_bad.txt')`，验证 `is_gbk_decodable=True`、`encoding_guess='gbk'`
4. 用 `ai_write` 修复 `gbk_bad.txt`，再诊断，验证 `is_corrupted=False`
5. 诊断 `corrupt.txt`（字面 mojibake），观察 `is_corrupted` 字段
6. 额外：写 `pattern_test.txt` 包含 garbled_pattern 字符集，验证 `is_corrupted=True`
7. 额外：写 `mojibake_test.txt` 含真实「鏈」(U+93C8)，验证检测范围

## Results

| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 中文写入后 BOM = EF BB BF | True | True (raw[:3].hex()='efbbbf') | ✅ |
| 中文文件字节数 | 53 | 53 | ✅ |
| 中文文件 `has_bom` | True | True | ✅ |
| `ai_read` 返回 = 原串 | True | True | ✅ |
| emoji 😀 保留 | True | True (UTF-8 4 字节完整) | ✅ |
| GBK 文件 `is_utf8_valid` | False | False | ✅ |
| GBK 文件 `is_gbk_decodable` | True | True | ✅ |
| GBK 文件 `encoding_guess` | 'gbk' | 'gbk' | ✅ |
| GBK 修复后 `is_utf8_valid` | True | True | ✅ |
| GBK 修复后 `has_bom` | True | True | ✅ |
| GBK 修复后 `is_corrupted` | False | False | ✅ |
| 字面 mojibake「鏈接数据库配置错误」被识别为 corrupted | True | **False** (未被识别) | ❌ |
| pattern 字符集 U+9322 等被识别为 corrupted | True | True | ✅ |
| 经典「鏈接失敗」mojibake 被识别 | True | **False** | ❌ |

## Verdict
⚠️ PARTIAL PASS（核心 BOM + GBK 检测通过；mojibake 检测器范围过窄）

## Observations
- **BOM 写入稳定**：`ai_write` 写中文 + emoji 后头 3 字节稳定为 `EF BB BF`，与设计一致。
- **`is_gbk_decodable` 检测逻辑很准**：纯 GBK 文件（无 BOM、UTF-8 解码失败、GBK 解码后含 >10% 中文字）正确识别为 `gbk`。
- **`is_corrupted` 检测器范围过窄**：
  - garbled_pattern 仅匹配 `[\u9322\u9127\u9335\u6a21\u9542\u6a2a\u9320\u9334\u9318]` 这 9 个码点
  - **漏掉**最常见的 GBK-as-UTF8 mojibake 字符「鏈」(U+93C8)、「繫」(U+7E6B) 等
  - 测试中 `corrupt.txt`（含「鏈接数据库配置错误」）和 `mojibake_test.txt`（含「鏈接失敗」）均未被标记为 corrupted
  - 建议扩展 garbled_pattern 至覆盖 U+93C8、U+7E6B、U+7E54、U+93CF 等高频 mojibake 字
- **GBK 修复流程可走通**：检测 → `ai_write` 重写 → 重新诊断 → `is_corrupted=False`、`is_utf8_valid=True`
- **`ai_read` 自动 fallback 编码**验证：GBK 文件 `ai_read` 能返回正确中文（虽然诊断只检查 gbk 解码可行性，但读取路径同样会 fallback 到 gbk）
- **`encoding_guess` 优先级合理**：`utf-8-bom` > `utf-8` > `gbk` > `unknown`
- **emoji 😀 4 字节 UTF-8 完整保留**：`ai_write` 用 `text.encode('utf-8')` 而非 `ascii`，对 surrogate-safe 字符无问题

## 修复建议（仅记录，不改代码）
将 `ai_io.py:262` 的 garbled_pattern 扩展：
```python
garbled_pattern = re.compile(
    r'[\u9322\u9127\u9335\u6a21\u9542\u6a2a\u9320\u9334\u9318'
    r'\u93c8\u7e6b\u7e54\u93cf\u9515\u932f\u90fd\u9519\u9326\u932b]'
)
```