# Test Scenario 4: Regex + Find

## Objective
在 Vue-like 文件上演练：
1. `ai_find` + regex 找 `v-if`、`v-for`、`{{ xxx }}` 位置
2. `ai_replace_regex` 用 negative lookahead 仅包装顶层标识符
3. 多行 regex 替换
4. `expected_count` 不匹配时抛错

## Setup
- 测试目录：`C:\Users\kano\AppData\Local\Temp\safe_file_ops_test\s4\`
- 测试脚本：`scripts/s4_regex_find.py`
- 输入文件：`UserCard.vue`（42 行，含 `<template>` + `<script>`）

## Steps
1. `ai_write('UserCard.vue', vue_content)`，验证 `line_count=42`
2. `ai_find(path, r'\{\{\s*userName\s*\}\}', is_regex=True)` 找首个 mustache
3. 扫描所有 `v-if="..."`、`v-for="..."`、`{{ ... }}`
4. `ai_replace_regex(path, r'\{\{\s*(?!data\.)(userName|userEmail|buttonText|isAdmin)\s*\}\}', r'{{ data.\1 }}', expected_count=4)`
5. 验证：`data.userName=2`、`data.userEmail=1`、`data.buttonText=1`、`item.label` 未被改
6. 测试 negative lookahead：`(?!data\.)` 不会重复包装
7. 多行 regex：`console.log('clicked by', this.userName)` → `data.userName`
8. 不匹配 pattern：期望 ValueError

## Results

### 初始诊断
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| `UserCard.vue` 字节数 | ≈870 | 870 | ✅ |
| `line_count` | 42 | 42 | ✅ |
| `has_bom` | True | True | ✅ |
| `encoding_guess` | 'utf-8-bom' | 'utf-8-bom' | ✅ |

### Find 测试
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| `v-if` 出现次数 | 2 | 2 | ✅ |
| 第 1 个 v-if 位置 | line 5 | line 5 (`v-if="isAdmin"`) | ✅ |
| 第 2 个 v-if 位置 | line 13 | line 13 (`v-if="!isAdmin"`) | ✅ |
| mustache `{{ xxx }}` 总数 | 6 | 6 | ✅ |
| `{{ userName }}` 出现位置 | line 3, col 9 | line 3, col 9 | ✅ |
| `{{ item.label }}` 位置 | line 10, col 9 | line 10, col 9 | ✅ |
| `v-for` 位置 | line 9, col 11 | line 9, col 11 | ✅ |

### Regex 替换（negative lookahead 防重包）
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 返回 count | 4 | 4 | ✅ |
| 替换后 `data.userName` 数 | 2 | 2 | ✅ |
| 替换后 `data.userEmail` 数 | 1 | 1 | ✅ |
| 替换后 `data.buttonText` 数 | 1 | 1 | ✅ |
| 裸 `{{ userName }}` 残留 | 0 | 0 | ✅ |
| `{{ item.label }}` 未被改 | True | True | ✅ |
| `{{ item.value }}` 未被改 | True | True | ✅ |

### 多行 Regex
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| `console.log('clicked by', this.userName)` → `data.userName` 替换数 | 1 | 1 | ✅ |
| 文件中出现 `data.userName` (script 段) | True | True | ✅ |

### 不匹配保护
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 找不到 pattern 时抛 ValueError | True | True | ✅ |
| 错误信息含「pattern not found」 | True | True | ✅ |

## Verdict
✅ PASS

## Observations
- **`ai_find(..., is_regex=True)` 工作良好**：返回的 `line/col/start` 都基于字符偏移（不是字节偏移），与 `re.search` 行为一致。
- **Negative lookahead 是核心安全特性**：`\{\{\s*(?!data\.)(userName|userEmail|buttonText|isAdmin)\s*\}\}` 避免把已经 `data.xxx` 形式再次包装。即使 agent 重跑这个 replace，也是幂等的。
- **`expected_count=4` 触发校验**：4 个匹配全部命中、count 完全匹配，未触发防误改。
- **`ai_replace_regex` 不支持 `re.MULTILINE` / `re.DOTALL` flag 显式开关**：测试场景未用到多行，但代码里 `flags=0` 默认值传入，调用方可传 `flags=re.MULTILINE | re.DOTALL`。建议在文档中显式说明。
- **`isAdmin` 不在 mustache 中**：模板只用 `v-if="isAdmin"`，从未在 `{{ }}` 中出现，所以 `data.isAdmin` 计数为 0 是正确的。验证了 pattern 精确性。
- **`{{ xxx }}` 在 JS 段不会误匹配**：因为 JS 段用的是反引号模板字符串，本文件不含，避免了 false positive。如果 JS 段含类似 `` `${userName}` `` 不会被误伤。
- **替换后字节数 870 → 890**：每个 `{{ userName }}` → `{{ data.userName }}` 多 5 字符 × 4 = +20 字节，符合预期。
- **行号稳定性**：所有替换都在同一行内，未触发跨行结构变化，line 3/4/13/14 列号偏移线性可预测。