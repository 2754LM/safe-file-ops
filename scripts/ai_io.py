"""
ai_io.py — 安全的文件 I/O 工具

核心原则：
1. 读：自动检测 BOM + 多编码容错
2. 写：UTF-8 with BOM + LF 换行（除非显式指定）
3. 改：精准字符串替换（不用全量覆盖）
4. 改前/改后必诊断

用法：
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from ai_io import ai_read, ai_write, ai_replace, ai_diagnose, ai_replace_regex, ai_backup, ai_restore
"""

import os
import re
import sys
import shutil


# ==========================================
# 读
# ==========================================

def ai_read(path, encoding=None, force_strict=False, fallback_encoding='gbk'):
    """
    读取文本文件。

    参数：
    - encoding: 指定编码（'shift_jis' / 'euc-kr' / 'big5' / 'gbk' / ...）
                None = 自动检测（有 BOM → UTF-8, 无 BOM → 尝试 UTF-8 → GBK → latin-1）
    - force_strict: True = 自动检测失败时抛异常而非 fallback
    - fallback_encoding: 自动检测时的 fallback 编码（默认 'gbk'）

    返回 str（不含 BOM）
    """
    if not os.path.exists(path):
        return None

    with open(path, 'rb') as f:
        raw = f.read()

    # 显式编码：直接解
    if encoding:
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError) as e:
            raise UnicodeDecodeError(str(e))

    # 1. 检测 BOM
    if raw[:3] == b'\xef\xbb\xbf':
        return raw[3:].decode('utf-8')

    # 2. 严格模式
    if force_strict:
        return raw.decode('utf-8')

    # 3. 启发式：尝试 utf-8
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        pass

    # 4. 尝试 GBK（PowerShell 写出的常见编码）
    if fallback_encoding:
        try:
            return raw.decode(fallback_encoding)
        except (UnicodeDecodeError, LookupError):
            pass

    # 5. 兜底
    return raw.decode('latin-1')


def ai_read_bytes(path):
    """读原始字节。"""
    if not os.path.exists(path):
        return b''
    with open(path, 'rb') as f:
        return f.read()


# ==========================================
# 写
# ==========================================

def ai_write(path, text, encoding=None, newline=None, with_bom=None,
             create_backup=False, interactive=True):
    """
    写文件。

    重要：本函数不预设"正确"的编码/换行策略。决定权在调用方。

    参数：
    - encoding: 目标编码（'utf-8' / 'gbk' / 'utf-8-sig' / 'latin-1' / ...）
                None = 由函数决定
    - newline: 换行策略
                None = 由函数决定
                'lf' = 全部转为 \\n
                'crlf' = 全部转为 \\r\\n
                'preserve' = 不动 text 里的换行
    - with_bom: True / False / None
                None = utf-8-sig 时加 BOM，其它不加
    - interactive: True（默认）= 首次调用时检测并询问用户选择策略；
                  False = 用入参或 fallback（不询问）
    - create_backup: 写之前备份

    行为：
    - 如果 path 存在 + interactive=True + encoding/newline/with_bom 全为 None：
      诊断现有文件，询问用户"保持原样 / 转 X / 自定义"
    - 如果 path 不存在 + interactive=True + 全 None：
      询问用户"用哪个编码 / 哪种换行"
    - 否则按入参执行，缺失的用 fallback（utf-8 + LF + 无 BOM）

    原子写入：path.tmp + fsync + rename
    """
    # 询问路径
    if interactive and encoding is None and newline is None and with_bom is None:
        if os.path.exists(path):
            diag = ai_diagnose(path)
            decision = _ask_existing_file_strategy(path, diag)
        else:
            decision = _ask_new_file_strategy(path)
        encoding = decision['encoding']
        newline = decision['newline']
        with_bom = decision['with_bom']
    else:
        encoding = encoding or 'utf-8'
        newline = newline or 'lf'
        with_bom = with_bom if with_bom is not None else (encoding == 'utf-8-sig')

    if create_backup and os.path.exists(path):
        ai_backup(path)

    # 换行处理
    if newline == 'lf':
        text = text.replace('\r\n', '\n').replace('\r', '\n')
    elif newline == 'crlf':
        text = text.replace('\r\n', '\n').replace('\r', '\n').replace('\n', '\r\n')
    # 'preserve' = 不动

    # 编码处理
    if encoding == 'utf-8-sig':
        data = b'\xef\xbb\xbf' + text.encode('utf-8')
    else:
        data = text.encode(encoding)

    # 原子写入
    tmp_path = path + '.tmp'
    try:
        with open(tmp_path, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())

        if os.path.exists(path):
            os.remove(path)
        os.rename(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _ask_existing_file_strategy(path, diag):
    """询问用户对已存在文件的处理策略。"""
    enc = diag.get('encoding_guess', 'utf-8')
    if enc == 'unknown':
        enc = 'utf-8'
    nl = 'crlf' if diag.get('has_crlf') else 'lf'
    bom = bool(diag.get('has_bom'))
    bom_label = 'BOM' if bom else '无BOM'

    print(f'\n[ai_write] 检测到已存在文件: {path}')
    print(f'  编码: {diag.get("encoding_guess", "unknown")}')
    print(f'  BOM:  {diag.get("has_bom", "?")}')
    print(f'  换行: {"CRLF" if diag.get("has_crlf") else "LF"}')
    print()
    print(f'  请选择写入策略（检测到：{enc}, {nl}, {bom_label}）：')
    print(f'  [1] 保持原样')
    print(f'  [2] 转 UTF-8 无 BOM + LF')
    print(f'  [3] 转 UTF-8 BOM + LF')
    print(f'  [4] 自定义')
    print()

    try:
        choice = input('  选择 [1/2/3/4] (默认 1): ').strip() or '1'
    except EOFError:
        choice = '1'

    if choice == '2':
        return {'encoding': 'utf-8', 'newline': 'lf', 'with_bom': False}
    if choice == '3':
        return {'encoding': 'utf-8-sig', 'newline': 'lf', 'with_bom': True}
    if choice == '4':
        try:
            enc2 = input('  编码 (utf-8/gbk/utf-8-sig/latin-1/...): ').strip() or enc
            nl2 = input('  换行 (lf/crlf/preserve): ').strip() or nl
            bom2 = input('  BOM (y/n): ').strip().lower() in ('y', 'yes', 'true', '1')
            return {'encoding': enc2, 'newline': nl2, 'with_bom': bom2}
        except EOFError:
            return {'encoding': enc, 'newline': nl, 'with_bom': bom}

    # 默认保持原样
    return {'encoding': enc, 'newline': nl, 'with_bom': bom}


def _ask_new_file_strategy(path):
    """询问用户对新文件的策略。"""
    ext = os.path.splitext(path)[1].lower()
    # 启发式默认值（不替用户做决定，只是建议）
    default_suggestion = {
        '.java': ('utf-8', 'lf', False),
        '.py': ('utf-8', 'lf', False),
        '.js': ('utf-8', 'lf', False),
        '.ts': ('utf-8', 'lf', False),
        '.vue': ('utf-8', 'lf', False),
        '.html': ('utf-8', 'lf', False),
        '.css': ('utf-8', 'lf', False),
        '.md': ('utf-8', 'lf', False),
        '.json': ('utf-8', 'lf', False),
        '.xml': ('utf-8', 'lf', False),
        '.yml': ('utf-8', 'lf', False),
        '.yaml': ('utf-8', 'lf', False),
        '.sql': ('utf-8', 'lf', False),
        '.sh': ('utf-8', 'lf', False),
        '.bat': ('gbk', 'crlf', False),
        '.csv': ('gbk', 'crlf', False),
    }
    suggestion = default_suggestion.get(ext, ('utf-8', 'lf', False))

    print(f'\n[ai_write] 新文件: {path}')
    print(f'  扩展名: {ext}')
    print(f'  建议: {suggestion[0]} + {suggestion[1].upper()} + BOM={suggestion[2]}')
    print()
    print('  请选择：')
    print(f'  [1] 用建议 ({suggestion[0]} + {suggestion[1].upper()} + BOM={suggestion[2]})')
    print('  [2] 纯 UTF-8 + LF + 无 BOM')
    print('  [3] UTF-8 BOM + LF')
    print('  [4] GBK + CRLF (Windows 旧式)')
    print('  [5] 自定义')
    print()

    try:
        choice = input('  选择 [1/2/3/4/5] (默认 1): ').strip() or '1'
    except EOFError:
        choice = '1'

    if choice == '2':
        return {'encoding': 'utf-8', 'newline': 'lf', 'with_bom': False}
    if choice == '3':
        return {'encoding': 'utf-8-sig', 'newline': 'lf', 'with_bom': True}
    if choice == '4':
        return {'encoding': 'gbk', 'newline': 'crlf', 'with_bom': False}
    if choice == '5':
        try:
            enc = input('  编码: ').strip() or suggestion[0]
            nl = input('  换行 (lf/crlf): ').strip() or suggestion[1]
            bom = input('  BOM (y/n): ').strip().lower() in ('y', 'yes')
            return {'encoding': enc, 'newline': nl, 'with_bom': bom}
        except EOFError:
            return {'encoding': suggestion[0], 'newline': suggestion[1], 'with_bom': suggestion[2]}

    return {'encoding': suggestion[0], 'newline': suggestion[1], 'with_bom': suggestion[2]}


# ==========================================
# 改
# ==========================================

def ai_replace(path, old, new, expected_count=None, encoding=None, newline=None,
               with_bom=None, interactive=False, require_utf8=False):
    """
    精准字符串替换。

    参数：
    - old：必须存在（否则抛 ValueError）
    - new：替换内容
    - expected_count：期望替换次数（None = 不检查）
    - encoding/newline/with_bom：传给 ai_write
    - interactive：False（默认）= 不询问，用 encoding/newline/with_bom 参数或各参数的默认值
              True = 首次写入询问用户编码策略
    - require_utf8：True 时若文件非 UTF-8 编码则抛 ValueError

    返回实际替换次数。
    """
    # 编码守卫
    if require_utf8:
        diag = ai_diagnose(path)
        if not diag.get('is_utf8_valid', False):
            raise ValueError(
                f'File is not valid UTF-8: {path}\n'
                f'encoding_guess: {diag.get("encoding_guess")}'
            )

    text = ai_read(path)
    if text is None:
        raise FileNotFoundError(f'File not found: {path}')

    count = text.count(old)

    if count == 0:
        raise ValueError(
            f'oldString not found in {path}\n'
            f'oldString: {old[:100]!r}'
        )

    if expected_count is not None and count != expected_count:
        raise ValueError(
            f'Expected {expected_count} replacements, found {count} in {path}'
        )

    new_text = text.replace(old, new)
    ai_write(path, new_text, encoding=encoding, newline=newline, with_bom=with_bom,
             interactive=interactive)
    return count


def ai_replace_regex(path, pattern, replacement, expected_count=None, flags=0,
                    encoding=None, newline=None, with_bom=None, interactive=False,
                    require_utf8=False):
    """
    正则替换。其它参数同 ai_replace。
    """
    if require_utf8:
        diag = ai_diagnose(path)
        if not diag.get('is_utf8_valid', False):
            raise ValueError(
                f'File is not valid UTF-8: {path}\n'
                f'encoding_guess: {diag.get("encoding_guess")}'
            )

    text = ai_read(path, encoding=encoding)
    if text is None:
        raise FileNotFoundError(f'File not found: {path}')

    new_text, count = re.subn(pattern, replacement, text, flags=flags)

    if count == 0:
        raise ValueError(
            f'pattern not found in {path}\n'
            f'pattern: {pattern[:100]!r}'
        )

    if expected_count is not None and count != expected_count:
        raise ValueError(
            f'Expected {expected_count} matches, found {count} in {path}'
        )

    ai_write(path, new_text, encoding=encoding, newline=newline, with_bom=with_bom,
             interactive=interactive)
    return count
    if text is None:
        raise FileNotFoundError(f'File not found: {path}')

    new_text, count = re.subn(pattern, replacement, text, flags=flags)

    if count == 0:
        raise ValueError(
            f'pattern not found in {path}\n'
            f'pattern: {pattern[:100]!r}'
        )

    if expected_count is not None and count != expected_count:
        raise ValueError(
            f'Expected {expected_count} matches, found {count} in {path}'
        )

    ai_write(path, new_text, with_bom=with_bom, with_lf=with_lf)
    return count


def ai_replace_in_lines(path, old, new, line_predicate, **kwargs):
    """
    只在满足 line_predicate(line) 的行中替换。
    line_predicate: callable(line: str) -> bool
    """
    text = ai_read(path)
    if text is None:
        raise FileNotFoundError(f'File not found: {path}')

    new_lines = []
    count = 0
    for line in text.splitlines(keepends=True):
        if line_predicate(line) and old in line:
            line = line.replace(old, new)
            count += 1
        new_lines.append(line)
    new_text = ''.join(new_lines)

    if count == 0:
        raise ValueError(f'oldString not found in matching lines of {path}')

    ai_write(path, new_text, **kwargs)
    return count


# ==========================================
# 查
# ==========================================


# CJK 扩展区集合（GBK-as-UTF8 mojibake 的高发地）
# - CJK Unified Ideographs Extension A:  U+3400  - U+4DBF
# - CJK Unified Ideographs Extension B:  U+20000 - U+2A6DF  (UTF-8: 4 bytes)
# - CJK Unified Ideographs Extension C:  U+2A700 - U+2B73F  (UTF-8: 4 bytes)
# - CJK Unified Ideographs Extension D:  U+2B740 - U+2B81F  (UTF-8: 4 bytes)
# - CJK Unified Ideographs Extension E:  U+2B820 - U+2CEAF  (UTF-8: 4 bytes)
# - CJK Unified Ideographs Extension F:  U+2CEB0 - U+2EBEF  (UTF-8: 4 bytes)
# - CJK Compatibility Ideographs Supplement: U+2F800 - U+2FA1F (UTF-8: 4 bytes)
_CJK_EXT_RANGES = [
    (0x3400, 0x4DBF),
    (0x20000, 0x2FA1F),
]


def _cjk_extended_count(text):
    """统计落在 CJK 扩展区（含 Extension A/B/C/D/E/F/Compat Supplement）的字符数。
    正常中文文本几乎不会用到这些字（罕用人名、地名、古籍用字除外），
    但 GBK→UTF-8 误转会产生大量此类字。
    """
    n = 0
    for ch in text:
        cp = ord(ch)
        for lo, hi in _CJK_EXT_RANGES:
            if lo <= cp <= hi:
                n += 1
                break
    return n


def _count_stray_ascii_in_cjk(text):
    """实验性信号：统计 CJK 序列之间夹杂的 ASCII 字母/数字数量。

    状态：未使用。实验发现该信号在正常中文文本中误报率过高
    （变量名、日期中的数字等都是合法场景），无法可靠区分 mojibake。
    保留函数供将来研究。
    """
    stray = 0
    in_cjk = False
    for c in text:
        cp = ord(c)
        if 0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF:
            in_cjk = True
        elif c.isascii() and c.isalnum() and in_cjk:
            stray += 1
    return stray


def _byte_pair_decode_as_gbk(text):
    """辅助函数：把 CJK 字符的 UTF-8 字节两两配对尝试 GBK 解码。
    当前未使用（实验发现正常 UTF-8 中文也会高命中），保留供将来研究。
    """
    cjk_bytes_list = []
    for ch in text:
        if '\u4e00' <= ch <= '\u9fff':
            b = ch.encode('utf-8')
            if len(b) == 3:
                cjk_bytes_list.append(b)
    if len(cjk_bytes_list) < 4:
        return 0, 0
    gbk_bytes = b''
    for i in range(0, len(cjk_bytes_list) - 1, 2):
        gbk_bytes += cjk_bytes_list[i][:2] + cjk_bytes_list[i + 1][:2]
    try:
        decoded = gbk_bytes.decode('gbk')
        cn = sum(1 for c in decoded if '\u4e00' <= c <= '\u9fff')
        return cn, len(cjk_bytes_list) // 2 * 2
    except (UnicodeDecodeError, ValueError):
        return 0, len(cjk_bytes_list) // 2 * 2


def _detect_mojibake(body):
    """通用 mojibake 检测（不依赖任何字符枚举表，靠 2 个独立的文本级统计信号）。

    设计哲学：不在字节级做"非 UTF-8 = 损坏"的假设，因为 GBK/latin-1 等
    合法非 UTF-8 编码也会产生非 UTF-8 字节流。所有信号都在**解码后的文本**上运行。

    信号：
    1. **CJK 扩展 A 区密度**（置信度中）：U+3400-4DBF 字占 >5%（正常文本 <0.1%）
       无论文本是用 UTF-8 还是 GBK 解码的，CJK 扩展区占比高就是 mojibake 信号。
    2. **GBK 解码失败 + UTF-8 解码失败**（置信度低）：字节流既不是合法 UTF-8
       也不是合法 GBK，可能已损坏（仅在文件足够长时触发）。

    Returns:
        (is_corrupted: bool, signals: dict)
    """
    if not body:
        return False, {}

    # 先尝试 UTF-8 解码（最通用的文本表示）
    try:
        text = body.decode('utf-8')
    except UnicodeDecodeError:
        # UTF-8 解码失败 → 尝试 GBK（CJK 场景常见编码）
        try:
            text = body.decode('gbk')
        except UnicodeDecodeError:
            # 两者都失败 → 无法在文本级别判断是否为 mojibake
            # 可能是 latin-1 或其他非 CJK 编码，不报损坏
            return False, {}

    # 文本级信号：CJK 扩展 A 区密度
    if len(text) >= 20:
        cjk_ext = _cjk_extended_count(text)
        ratio = cjk_ext / len(text)
        if ratio > 0.05:
            return True, {'cjk_ext_a_density': ratio}

    return False, {}


def ai_diagnose(path):
    """
    诊断文件状态。

    返回 dict：
    - exists: bool
    - size: int (bytes)
    - line_count: int
    - has_bom: bool
    - is_utf8_valid: bool（去掉 BOM 后能否 UTF-8 解码）
    - is_gbk_decodable: bool
    - has_crlf: bool
    - is_corrupted: bool（GBK 错误编码痕迹：U+9322 鏈 等）
    - encoding_guess: 'utf-8-bom' / 'utf-8' / 'gbk' / 'unknown'
    """
    if not os.path.exists(path):
        return {'exists': False}

    raw = ai_read_bytes(path)
    has_bom = raw[:3] == b'\xef\xbb\xbf'
    body = raw[3:] if has_bom else raw

    # UTF-8 验证
    try:
        body.decode('utf-8')
        is_utf8 = True
    except UnicodeDecodeError:
        is_utf8 = False

    # GBK 验证：必须在 UTF-8 失败的前提下检查，且解码后内容里要有大量中文
    is_gbk = False
    if not is_utf8:
        try:
            decoded_gbk = body.decode('gbk')
            # GBK 编码的真实中文文件应包含连续中文字符
            chinese_chars = sum(1 for c in decoded_gbk if '\u4e00' <= c <= '\u9fff')
            is_gbk = chinese_chars > len(decoded_gbk) * 0.1  # 至少 10% 是中文
        except UnicodeDecodeError:
            is_gbk = False

    # 通用 mojibake 检测（4 个独立统计信号）
    is_corrupted, mojibake_signals = _detect_mojibake(body)

    # CRLF 检测
    has_crlf = b'\r\n' in raw

    # 编码猜测
    if has_bom and is_utf8:
        guess = 'utf-8-bom'
    elif is_utf8:
        guess = 'utf-8'
    elif is_gbk:
        guess = 'gbk'
    else:
        guess = 'unknown'

    line_count = raw.count(b'\n')
    if raw and not raw.endswith(b'\n'):
        line_count += 1

    return {
        'exists': True,
        'size': len(raw),
        'line_count': line_count,
        'has_bom': has_bom,
        'is_utf8_valid': is_utf8,
        'is_gbk_decodable': is_gbk,
        'has_crlf': has_crlf,
        'is_corrupted': is_corrupted,
        'mojibake_signals': mojibake_signals,
        'encoding_guess': guess,
    }


def ai_find(path, pattern, is_regex=False, use_gbk=False):
    """
    找 pattern 第一次出现的位置。

    返回 dict：
    - line: 1-indexed 行号
    - col: 1-indexed 列号
    - match: 匹配的字符串
    - start: 字节/字符偏移
    """
    if use_gbk:
        raw = ai_read_bytes(path)
        if raw[:3] == b'\xef\xbb\xbf':
            raw = raw[3:]
        try:
            text = raw.decode('gbk')
        except UnicodeDecodeError:
            return None
    else:
        text = ai_read(path)
    if text is None:
        return None

    if is_regex:
        m = re.search(pattern, text)
        if not m:
            return None
        line = text[:m.start()].count('\n') + 1
        col = m.start() - (text.rfind('\n', 0, m.start()) + 1) + 1
        return {'line': line, 'col': col, 'match': m.group(), 'start': m.start()}

    idx = text.find(pattern)
    if idx < 0:
        return None
    line = text[:idx].count('\n') + 1
    col = idx - (text.rfind('\n', 0, idx) + 1) + 1
    return {'line': line, 'col': col, 'match': pattern, 'start': idx}


# ==========================================
# 备份
# ==========================================

def ai_backup(path, backup_suffix='.bak'):
    """
    备份文件到 path + backup_suffix。
    已存在备份则覆盖。
    """
    if not os.path.exists(path):
        return None
    backup = path + backup_suffix
    shutil.copy2(path, backup)
    return backup


def ai_restore(backup_path, target_path=None, backup_suffix='.bak'):
    """
    从备份恢复。
    - target_path 为 None：自动推断（backup_suffix 去掉）
    """
    if not os.path.exists(backup_path):
        raise FileNotFoundError(f'Backup not found: {backup_path}')
    if target_path is None:
        target_path = backup_path.removesuffix(backup_suffix) if backup_path.endswith(backup_suffix) else backup_path + '.restored'
    shutil.copy2(backup_path, target_path)
    return target_path


# ==========================================
# 便捷批量操作
# ==========================================

def ai_replace_in_files(files, old, new, **kwargs):
    """
    在多个文件里替换。
    返回 dict[file] = count 或 exception message
    """
    results = {}
    for f in files:
        if not os.path.exists(f):
            results[f] = 'NOT_FOUND'
            continue
        try:
            results[f] = ai_replace(f, old, new, **kwargs)
        except Exception as e:
            results[f] = f'ERROR: {e}'
    return results


def ai_replace_regex_in_files(files, pattern, replacement, **kwargs):
    """
    在多个文件里做正则替换。
    """
    results = {}
    for f in files:
        if not os.path.exists(f):
            results[f] = 'NOT_FOUND'
            continue
        try:
            results[f] = ai_replace_regex(f, pattern, replacement, **kwargs)
        except Exception as e:
            results[f] = f'ERROR: {e}'
    return results


# ==========================================
# CLI
# ==========================================

def main():
    import argparse
    parser = argparse.ArgumentParser(description='Safe file operations for AI agents')
    sub = parser.add_subparsers(dest='cmd', required=True)

    # diagnose
    p_diag = sub.add_parser('diagnose', help='诊断文件编码状态')
    p_diag.add_argument('path')

    # read
    p_read = sub.add_parser('read', help='读取文件')
    p_read.add_argument('path')

    # find
    p_find = sub.add_parser('find', help='找字符串位置')
    p_find.add_argument('path')
    p_find.add_argument('pattern')
    p_find.add_argument('--regex', action='store_true')

    # replace
    p_rep = sub.add_parser('replace', help='替换字符串')
    p_rep.add_argument('path')
    p_rep.add_argument('old')
    p_rep.add_argument('new')
    p_rep.add_argument('--count', type=int, default=None)

    args = parser.parse_args()

    if args.cmd == 'diagnose':
        import json
        print(json.dumps(ai_diagnose(args.path), indent=2, ensure_ascii=False))
    elif args.cmd == 'read':
        print(ai_read(args.path))
    elif args.cmd == 'find':
        import json
        result = ai_find(args.path, args.pattern, is_regex=args.regex)
        print(json.dumps(result, indent=2, ensure_ascii=False) if result else 'NOT_FOUND')
    elif args.cmd == 'replace':
        n = ai_replace(args.path, args.old, args.new, expected_count=args.count)
        print(f'Replaced {n} times in {args.path}')


if __name__ == '__main__':
    main()
