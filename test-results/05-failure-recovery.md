# Test Scenario 5: Failure Recovery

## Objective
验证 ai_io 在 5 类失败场景下的行为：
- **A**: 找不到字符串 → 抛错 + 文件不变
- **B**: 备份 → 损坏 → 还原
- **C**: 多匹配但 expected_count 不匹配 → 防误改
- **D**: 权限拒绝 → 抛 PermissionError + .tmp 清理
- **E**: corrupted 文件诊断 + 替换行为

## Setup
- 测试目录：`C:\Users\kano\AppData\Local\Temp\safe_file_ops_test\s5\`
- 测试脚本：`scripts/s5_failure.py`
- 子目录：A（not-found）、B（backup/restore）、C（multi-match）、D（ACL deny）、E（GBK 错编码）

## Steps
1. **A**: 写入 `hello world\nthis is a test\n`，调用 `ai_replace(path, 'NONEXISTENT_PATTERN_XYZ_999', 'X')`
2. **B**: 写入 JSON config，`ai_backup` → 改写 → `ai_restore`
3. **C**: 写入 3 个 `apple`，调用 `ai_replace(path, 'apple', 'X', expected_count=1)`
4. **D**: PowerShell `Set-Acl` 对目录添加 Deny-Write ACL，调 `ai_write`
5. **E**: 用 GBK 编码写「这是正常的中文配置数据」（22 字节），先 `ai_diagnose`，再 `ai_replace` 「正常」→「正确」

## Results

### A) Not-found
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 抛 ValueError | True | True | ✅ |
| 错误信息含「oldString not found」 | True | True | ✅ |
| 文件 sha256 不变（前 = 后） | True | True (efbbbf68656c6c6f2077) | ✅ |

### B) Backup / Restore
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| `ai_backup` 返回 `.bak` 路径 | True | `config.json.bak` | ✅ |
| 备份文件存在 | True | True | ✅ |
| 改坏文件后 readback 含 `"hacked": true` | True | True | ✅ |
| `ai_restore` 返回原路径 | True | `config.json` | ✅ |
| 还原后内容 = 原内容 | True | True (`{"version": 1, "debug": false}`) | ✅ |

### C) Multi-match + expected_count=1
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 抛 ValueError | True | True | ✅ |
| 错误信息含「Expected 1, found 3」 | True | True | ✅ |
| 文件未被修改 | True | True | ✅ |
| `apple` 计数仍 = 3 | True | 3 | ✅ |

### D) Permission denied (Deny-Write ACL)
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| PowerShell ACL 设置成功 | True | True (returncode=0) | ✅ |
| `ai_write` 抛 PermissionError | True | True (Errno 13) | ✅ |
| 错误路径指向 `.tmp` 文件 | True | True (`.readonly.txt.tmp`) | ✅ |
| `.tmp` 文件被清理 | True | True (not exists) | ✅ |
| 原文件保持 `initial content` | True | True | ✅ |

### E) Corrupted file (GBK encoded)
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| `ai_diagnose` 识别 `is_gbk_decodable=True` | True | True | ✅ |
| `ai_diagnose` 识别 `encoding_guess='gbk'` | True | True | ✅ |
| `is_corrupted` = True | True（要求：诊断后人工处理） | **False** | ❌ |
| `ai_replace` 应拒绝操作 | True（要求：拒绝） | **未拒绝：自动 fallback 后成功替换** | ❌ |
| 替换结果语义正确 | — | `"这是正确的中文配置数据"` ✅ | ✅ |
| 替换后文件变 UTF-8 BOM | — | True (36 字节, utf-8-bom) | ✅ |

## Verdict
⚠️ PARTIAL PASS（A/B/C/D 全通过；E 行为与设计期望不符）

## Observations
- **A/B/C/D 4 个核心安全机制全部到位**：防误改、备份还原、计数校验、权限错误下的 .tmp 清理 — 这是 ai_io 最有价值的部分。
- **`.tmp` 清理可靠**：D 测试中即使 `open(tmp, 'wb')` 阶段抛 PermissionError，`except` 块仍执行 `os.remove(tmp_path)`，原文件未被污染。
- **`ai_replace` 不强制「先诊断后修改」**：E 测试揭示了一个设计哲学问题。`ai_read` 自动 fallback 到 GBK，让 `ai_replace` 也能在 GBK 文件上工作（自动转成 UTF-8）。这在某些场景是优点（PowerShell 写坏的旧文件能被「治愈」），在另一些场景是隐患（agent 可能没意识到文件是 GBK，盲改后丢失原始编码）。
- **`is_corrupted` 仍未覆盖「整文件 GBK 编码」这种典型情况**：E 测试中 `is_corrupted=False`，但文件明显不是 UTF-8。建议在 `ai_diagnose` 增加 `is_non_utf8` 或 `needs_reencoding` 字段：
  ```python
  if not is_utf8 and is_gbk:
      return {..., 'needs_reencoding': True}
  ```
- **是否应在 ai_replace 前自动诊断？**：可考虑加 `require_utf8=True` 参数，默认 False 保持兼容；True 时若 `is_utf8_valid=False` 抛 UnicodeError。
- **`ai_restore` 自动推断 target_path**：当传 `backup_path` 不带 `.bak` 后缀时会落到 `<bak>.restored`，这个 fallback 路径命名奇怪，建议要求显式传 `target_path`。
- **`shutil.copy2` 保留 mtime**：备份用 `copy2` 而非 `copy`，mtime/atime 都保留，对 git diff 友好。
- **C 测试的 expected_count 校验在 count 校验之前？** 实际是 `count != expected_count` 才抛错。如果 `count == 0`，先抛「not found」错，再做 expected_count 校验 — 顺序合理。