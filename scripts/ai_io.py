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

def ai_read(path, force_strict=False, fallback_encoding='gbk'):
    """
    读取文本文件，自动处理 BOM 和编码。

    策略：
    1. 有 BOM (EF BB BF) → UTF-8，去 BOM
    2. 无 BOM：
       - 尝试 utf-8
       - 失败 → 尝试 fallback_encoding（默认 gbk）
       - 还失败 → 兜底 latin-1
    3. force_strict=True：utf-8 失败就抛异常

    返回 str（不含 BOM）
    """
    if not os.path.exists(path):
        return None

    with open(path, 'rb') as f:
        raw = f.read()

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

def ai_write(path, text, with_bom=True, with_lf=True, create_backup=False):
    """
    写文件，统一编码风格。

    参数：
    - with_bom：True = UTF-8 with BOM（适合 .vue / .java / .xml）
    - with_lf：True = 换行符统一为 LF（避免 CRLF 触发 vue parser bug）
    - create_backup：写之前备份原文件

    原子写入：先写 .tmp，成功后 rename 替换
    """
    if create_backup and os.path.exists(path):
        ai_backup(path)

    # 统一换行符
    if with_lf:
        text = text.replace('\r\n', '\n').replace('\r', '\n')

    # 转 bytes
    if with_bom:
        data = b'\xef\xbb\xbf' + text.encode('utf-8')
    else:
        data = text.encode('utf-8')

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


# ==========================================
# 改
# ==========================================

def ai_replace(path, old, new, expected_count=None, with_bom=True, with_lf=True):
    """
    精准字符串替换。

    参数：
    - old：必须存在（否则抛 ValueError）
    - new：替换内容
    - expected_count：期望替换次数（None = 不检查）

    返回实际替换次数。

    抛异常：
    - FileNotFoundError
    - ValueError: oldString 没找到
    """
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
    ai_write(path, new_text, with_bom=with_bom, with_lf=with_lf)
    return count


def ai_replace_regex(path, pattern, replacement, expected_count=None, flags=0,
                    with_bom=True, with_lf=True):
    """
    正则替换。其它参数同 ai_replace。
    """
    text = ai_read(path)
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

    # 乱码字符检测
    garbled_pattern = re.compile(
        r'[\u9322\u9127\u9335\u6a21\u9542\u6a2a\u9320\u9334\u9318]'
    )
    try:
        decoded = body.decode('utf-8', errors='replace')
    except Exception:
        decoded = ''
    is_corrupted = bool(garbled_pattern.search(decoded))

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
