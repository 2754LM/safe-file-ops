import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, r'D:\develop\safe-file-ops\scripts')
import importlib, ai_io
importlib.reload(ai_io)
from ai_io import ai_diagnose, ai_read, ai_write, ai_replace, ai_replace_in_files, ai_backup, ai_restore
import os

errors = []
test_dir = r'C:\Users\kano\AppData\Local\Temp\regression_test'
os.makedirs(test_dir, exist_ok=True)

def t(name, fn):
    try:
        fn()
        print(f'  PASS: {name}')
    except AssertionError as e:
        errors.append(f'FAIL {name}: {e}')
        print(f'  FAIL: {name}: {e}')
    except Exception as e:
        errors.append(f'ERROR {name}: {e}')
        print(f'  ERROR: {name}: {e}')

# Test A: 默认无 BOM
def test_a():
    f = os.path.join(test_dir, 'a.txt')
    ai_write(f, 'hello\nworld\n')
    assert ai_read(f) == 'hello\nworld\n'
    raw = open(f, 'rb').read()
    # 关键变更：默认无 BOM
    assert raw[:3] != b'\xef\xbb\xbf', f'should NOT have BOM, got {raw[:3].hex()}'
    assert b'\r\n' not in raw, 'has CRLF'
t('A_default_no_bom', test_a)

# Test B: 中文无 BOM
def test_b():
    f = os.path.join(test_dir, 'b.txt')
    ai_write(f, '你好世界\n')
    assert ai_read(f) == '你好世界\n'
    diag = ai_diagnose(f)
    assert diag['has_bom'] is False, f'should NOT have BOM: {diag}'
    assert diag['is_utf8_valid'] is True
t('B_chinese_no_bom', test_b)

# Test C: with_bom=True opt-in
def test_c():
    f = os.path.join(test_dir, 'c.txt')
    ai_write(f, '强制 BOM\n', with_bom=True)
    raw = open(f, 'rb').read()
    assert raw[:3] == b'\xef\xbb\xbf', f'should have BOM: {raw[:3].hex()}'
t('C_with_bom_opt_in', test_c)

# Test D: GBK 守卫
def test_d():
    f = os.path.join(test_dir, 'd.txt')
    with open(f, 'wb') as fh:
        fh.write('连接数据库'.encode('gbk'))
    # 默认不要求 UTF-8，应能 fallback 编码
    ai_replace(f, '数据库', 'database')
    # 要求 UTF-8 应拒绝
    f2 = os.path.join(test_dir, 'd2.txt')
    with open(f2, 'wb') as fh:
        fh.write('连接数据库'.encode('gbk'))
    try:
        ai_replace(f2, '数据库', 'database', require_utf8=True)
        assert False, 'should raise'
    except ValueError:
        pass
t('D_require_utf8_guard', test_d)

# Test E: 批量
def test_e():
    files = []
    for i in range(5):
        f = os.path.join(test_dir, f'e{i}.txt')
        ai_write(f, f'file {i} OLD\n')
        files.append(f)
    n = ai_replace_in_files(files, 'OLD', 'NEW', expected_count=1)
    assert len(n) == 5
    for f in files:
        assert 'NEW' in ai_read(f) and 'OLD' not in ai_read(f)
t('E_batch', test_e)

# Test F: 找不到
def test_f():
    f = os.path.join(test_dir, 'f.txt')
    ai_write(f, 'hello\n')
    try:
        ai_replace(f, 'NOTEXIST', 'X')
        assert False
    except ValueError:
        pass
t('F_not_found', test_f)

# Test G: 备份
def test_g():
    f = os.path.join(test_dir, 'g.txt')
    ai_write(f, 'original\n')
    bak = ai_backup(f)
    ai_write(f, 'modified\n')
    ai_restore(bak)
    assert ai_read(f) == 'original\n'
t('G_backup_restore', test_g)

# Test H: LF 统一
def test_h():
    f = os.path.join(test_dir, 'h.txt')
    ai_write(f, 'line1\r\nline2\rline3\nline4')
    text = ai_read(f)
    assert '\r' not in text
    assert text == 'line1\nline2\nline3\nline4'
t('H_lf_normalize', test_h)

# Test I: 诊断
def test_i():
    f = os.path.join(test_dir, 'i.txt')
    with open(f, 'wb') as fh:
        fh.write('连接数据库'.encode('gbk'))
    diag = ai_diagnose(f)
    assert diag['is_corrupted'] is True
    assert diag['encoding_guess'] == 'gbk'
t('I_diagnose_gbk', test_i)

# Test J: 原子写（无 .tmp 残留）
def test_j():
    f = os.path.join(test_dir, 'j.txt')
    ai_write(f, 'content\n')
    assert not os.path.exists(f + '.tmp')
t('J_atomic_write', test_j)

print()
if errors:
    print(f'!!! {len(errors)} failures:')
    for e in errors: print(f'  {e}')
else:
    print('ALL 10 TESTS PASS')
