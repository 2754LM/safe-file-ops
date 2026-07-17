# Test Scenario 3: Batch Replace

## Objective
验证 `ai_replace_in_files` 在 10 个文件上批量替换的：
1. 正确性：每个文件都改成功
2. 完整性：无遗漏、无多余改动
3. 性能：耗时与文件大小
4. 失败原子性：`expected_count` 不匹配时是否所有文件保持原状

## Setup
- 测试目录：`C:\Users\kano\AppData\Local\Temp\safe_file_ops_test\s3\`
- 测试脚本：`scripts/s3_batch_replace.py`
- 初始数据：10 个 `doc_00.txt` ~ `doc_09.txt`，每个含 2 处 `TODO_OLD` + 上下文

## Steps
1. 用 `ai_write` 创建 10 个测试文件，每个含 2 处 `TODO_OLD`
2. 调用 `ai_replace_in_files(files, 'TODO_OLD', 'TODO_NEW')`
3. 用 `ai_find` 验证 `TODO_OLD` 消失、`TODO_NEW` 在 line 3 col 1
4. 第二轮 `expected_count=2` 强制约束，验证可工作
5. 第三轮 `expected_count=3` 故意不匹配，验证所有文件保持原状（不部分写入）

## Results

### 创建阶段
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 文件数 | 10 | 10 | ✅ |
| 总大小 | ≈1310 B | 1310 B | ✅ |
| 每个文件含 TODO_OLD | 2 处 | 2 处 | ✅ |

### 第一轮：TODO_OLD → TODO_NEW（无 expected_count）
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 耗时 | < 1s | 0.0626 s | ✅ |
| 每个文件替换数 | 2 | 2 | ✅ |
| 替换后 TODO_OLD 残留 | 0 | 0 | ✅ |
| 每个文件 TODO_NEW 数量 | 2 | 2 | ✅ |
| `ai_find('TODO_NEW')` 位置 | line 3, col 1 | line 3, col 1 | ✅ |
| `ai_find('TODO_OLD')` | None | None | ✅ |
| 文件总大小不变 | True (字符串长度等价) | 1310 B 不变 | ✅ |

### 第二轮：TODO_NEW → TODO_FINAL，expected_count=2
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 耗时 | < 1s | 0.0675 s | ✅ |
| 每个文件返回 | 2 | 2 | ✅ |
| 每个文件最终 TODO_FINAL | 2 | 2 | ✅ |

### 第三轮：TODO_FINAL → TODO_X，expected_count=3（故意不匹配）
| 检查项 | 期望 | 实际 | 通过 |
|---|---|---|---|
| 每个文件返回 ERROR | True | True (10/10 ERROR) | ✅ |
| 错误信息含「Expected 3 ... found 2」 | True | True | ✅ |
| **文件未被修改**（TODO_FINAL 仍 = 2） | True | True | ✅ |
| TODO_X 未被写入 | 0 | 0 | ✅ |

## Verdict
✅ PASS

## Observations
- **性能极佳**：10 文件 × 2 处替换 = 20 处编辑，耗时 0.063s（≈ 3ms/次），含两次完整 round-trip 读 + 写 + rename + fsync。
- **`expected_count` 提供强安全网**：第三轮所有 10 个文件「Expected 3, found 2」错误 → 全部未写入。这正是 ai_io 防误改的核心价值。
- **`ai_replace_in_files` 的错误处理策略**：单文件失败不中断，返回 `ERROR: ...` 字符串，调用方可选择性回滚。如果想「all-or-nothing」语义，目前需要调用方自己做。
- **`ai_find` 位置一致**：因为 10 个文件结构相同，`TODO_NEW` 都在 line 3 col 1（offset=32），证明替换未破坏文件结构。
- **`ai_write` 是原子的**：每次写都是 .tmp + rename，不存在中间损坏态（即使断电也是）。
- **未验证场景**：跨目录批量（如子目录递归）、混合编码文件批量、空文件批量。下一轮可加。
- **大小不变 1310 B**：TODO_OLD(8字符) → TODO_NEW(8字符) 长度相等；如果长度不等则总大小会变。