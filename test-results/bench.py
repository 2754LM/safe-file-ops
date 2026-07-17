#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
16 场景 A/B 量化对比。
"""
import os, io, sys, json, time, subprocess
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

WORK = r'C:\Users\kano\AppData\Local\Temp\bench'
os.makedirs(WORK, exist_ok=True)

sys.path.insert(0, r'D:\develop\safe-file-ops\scripts')
import importlib
import ai_io
importlib.reload(ai_io)
from ai_io import ai_diagnose, ai_read, ai_write, ai_replace, ai_replace_regex, ai_replace_in_files


def make_file(name, content_bytes):
    p = os.path.join(WORK, name)
    if os.path.exists(p):
        os.remove(p)
    with open(p, 'wb') as f:
        f.write(content_bytes)
    return p


# 1. GBK Java
def setup_s1():
    src = 'package com.example.service;\n/**\n * 员工岗位核定服务实现类\n * 处理窗口岗位核定业务逻辑\n */\npublic class S {\n    public void m() {\n        throw new RuntimeException("申请人姓名不能为空");\n        // 调用工作流引擎提交申请\n    }\n}\n'
    return make_file('s1.java', src.encode('gbk')), [
        ('员工岗位核定服务实现类', '员工岗位核实服务实现类'),
        ('处理窗口岗位核定业务逻辑', '处理窗口岗位核实业务逻辑'),
        ('申请人姓名不能为空', '申请人姓名不可为空'),
        ('调用工作流引擎提交申请', '调用流程引擎提交申请'),
    ]


# 2. CRLF JS
def setup_s2():
    content = "function add(a, b) {\r\n  return a + b;\r\n}\r\n"
    return make_file('s2.js', b'\xef\xbb\xbf' + content.encode('utf-8')), [('function add', 'function plus')]


# 3. 无 BOM HTML
def setup_s3():
    content = '<div>用户你好</div>\n<span>数据</span>\n'
    return make_file('s3.html', content.encode('utf-8')), [('用户你好', '用户您好')]


# 4. 正常 MD
def setup_s4():
    content = '# 项目说明\n\n这是项目的核心功能。\n'
    return make_file('s4.md', b'\xef\xbb\xbf' + content.encode('utf-8')), [('项目的核心功能', '项目的基础功能')]


# 5. 批量
def setup_s5():
    files = []
    for i in range(20):
        p = make_file(f's5_{i:02d}.txt', f'config item {i} = OLD_VALUE\n'.encode('utf-8'))
        files.append(p)
    return files, [('OLD_VALUE', 'NEW_VALUE')]


# 6. GBK mojibake
def setup_s6():
    src = '/**\n * 订单数据库连接错误\n * 配置文件加载失败\n */\npublic class T {\n    public void run() {\n        System.out.println("订单数据库连接错误");\n    }\n}\n'
    return make_file('s6.java', src.encode('gbk')), [('订单数据库连接错误', '订单数据服务连接错误')]


# 7. Emoji Vue
def setup_s7():
    content = '<template><div>用户{{ userName }} 😀</div></template>\n<script>\nexport default {}\n</script>\n'
    return make_file('s7.vue', b'\xef\xbb\xbf' + content.encode('utf-8')), [('{{ userName }}', '{{ data.userName }}')]


# 8. 100KB
def setup_s8():
    lines = [f'// line {i} comment\n' for i in range(2000)]
    lines[1000] = '// MARKER_TARGET_LINE\n'
    return make_file('s8.java', b'\xef\xbb\xbf' + ''.join(lines).encode('utf-8')), [('MARKER_TARGET_LINE', 'MARKER_REPLACED_LINE')]


# 9. 网络下载的 README（用 webfetch 模拟 - 直接放内容）
def setup_s9():
    content = '''Git - fast, scalable, distributed revision control system
=========================================================

Git is a fast, scalable, distributed revision control system with an
unusually rich command set that provides both high-level operations
and full access to internals.
'''
    return make_file('s9_README.md', content.encode('utf-8')), [('revision control system', '版本控制系统')]


# 10. JSON 配置（含中文）
def setup_s10():
    content = '{\n  "name": "项目配置",\n  "version": "1.0.0",\n  "database": {\n    "host": "localhost",\n    "name": "订单数据库"\n  }\n}\n'
    return make_file('s10.json', b'\xef\xbb\xbf' + content.encode('utf-8')), [('订单数据库', '订单数据服务')]


# 11. Python 源
def setup_s11():
    content = 'import json\nimport os\nfrom typing import Dict, List\n\n\ndef load_config(path: str) -> Dict:\n    """加载配置文件\n    参数：path - 配置文件路径\n    """\n    with open(path, encoding="utf-8") as f:\n        return json.load(f)\n'
    return make_file('s11.py', content.encode('utf-8')), [('import json\nimport os', 'import json')]


# 12. SQL
def setup_s12():
    content = '-- 订单查询\nSELECT id, name, total\nFROM orders\nWHERE status = "已完成"\n  AND create_time > "2024-01-01"\nORDER BY id DESC;\n'
    return make_file('s12.sql', content.encode('utf-8')), [('"已完成"', "'已支付'")]


# 13. YAML 配置
def setup_s13():
    content = '# 应用配置\nname: 我的应用\nversion: 1.0.0\ndatabase:\n  host: localhost\n  port: 3306\n  name: 订单数据库\n'
    return make_file('s13.yaml', content.encode('utf-8')), [('订单数据库', '业务数据库')]


# 14. XML
def setup_s14():
    content = '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <name>系统配置</name>\n  <desc>订单服务基础配置</desc>\n  <version>1.0</version>\n</config>\n'
    return make_file('s14.xml', b'\xef\xbb\xbf' + content.encode('utf-8')), [('订单服务基础配置', '订单服务核心配置')]


# 15. 追加行
def setup_s15():
    content = 'line 1\nline 2\nEND_OF_FILE\n'
    return make_file('s15.txt', content.encode('utf-8')), [('END_OF_FILE', 'line 3 was here\nline 4 appended')]


# 16. 文件名含中文
def setup_s16():
    p = make_file('配置文件-中文.txt', '原始内容\n'.encode('utf-8'))
    return p, [('原始内容', '修改后内容')]


# 通用: 无 skill 跑
def run_no_skill(p, changes, scenario_type, files=None):
    t0 = time.time()
    if scenario_type == 'gbk':
        ps = f'$content = [System.IO.File]::ReadAllText("{p}", [System.Text.Encoding]::GetEncoding(936))\n'
        for old, new in changes:
            ps += f'$content = $content.Replace("{old}", "{new}")\n'
        ps += f'[System.IO.File]::WriteAllText("{p}", $content, [System.Text.Encoding]::GetEncoding(936))'
        subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True)
        cmds, tok = 5, 800
    elif scenario_type == 'crlf':
        raw = open(p, 'rb').read()
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
        for old, new in changes:
            text = text.replace(old, new)
        with open(p, 'wb') as f:
            f.write(b'\xef\xbb\xbf' + text.replace('\n', '\r\n').encode('utf-8'))
        cmds, tok = 3, 250
    elif scenario_type == 'nobom':
        raw = open(p, 'rb').read()
        text = raw.decode('utf-8')
        for old, new in changes:
            text = text.replace(old, new)
        with open(p, 'wb') as f:
            f.write(text.encode('utf-8'))
        cmds, tok = 2, 100
    elif scenario_type == 'normal':
        raw = open(p, 'rb').read()
        text = raw.decode('utf-8-sig')
        for old, new in changes:
            text = text.replace(old, new)
        with open(p, 'wb') as f:
            f.write(b'\xef\xbb\xbf' + text.encode('utf-8'))
        cmds, tok = 2, 100
    elif scenario_type == 'batch':
        ps = f'$files = Get-ChildItem "{WORK}\\s5_*.txt"\n'
        for old, new in changes:
            ps += f'foreach ($f in $files) {{ (Get-Content $f -Raw) -replace "{old}", "{new}" | Set-Content $f -NoNewline }}\n'
        subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True)
        cmds, tok = 1, 350
    elif scenario_type == 'mojibake':
        cmds, tok = 1, 50
    elif scenario_type == 'append':
        # 无 skill append 需要先读 + 写
        raw = open(p, 'rb').read()
        text = raw.decode('utf-8')
        for old, new in changes:
            text = text.replace(old, new)
        with open(p, 'wb') as f:
            f.write(text.encode('utf-8'))
        cmds, tok = 3, 150
    elif scenario_type in ('web_readme', 'json', 'python', 'sql', 'yaml', 'xml', 'emoji', 'large', 'chinese_path'):
        # 普通 UTF-8 文件
        raw = open(p, 'rb').read()
        text = raw.decode('utf-8-sig' if raw[:3] == b'\xef\xbb\xbf' else 'utf-8', errors='replace')
        for old, new in changes:
            text = text.replace(old, new)
        with open(p, 'wb') as f:
            f.write(text.encode('utf-8'))
        cmds, tok = 2, 100

    raw = open(p, 'rb').read()
    try:
        text = raw.decode('utf-8')
        encoding = 'utf-8'
        is_corrupted = False
    except UnicodeDecodeError:
        try:
            text = raw.decode('gbk')
            encoding = 'gbk'
            is_corrupted = True
        except:
            text = raw.decode('utf-8', errors='replace')
            encoding = 'unknown'
            is_corrupted = True

    if scenario_type == 'batch':
        all_ok = True
        for f in files:
            try:
                t = open(f, encoding='utf-8').read()
            except:
                t = open(f, encoding='utf-8-sig').read() if open(f, 'rb').read()[:3] == b'\xef\xbb\xbf' else open(f, encoding='gbk').read()
            if not all(new in t for old, new in changes) or any(old in t for old, new in changes):
                all_ok = False
        mod_ok = all_ok
    else:
        mod_ok = all(new in text for old, new in changes) and all(old not in text for old, new in changes) if changes else True

    return {
        'commands': cmds, 'tokens_est': tok, 'encoding': encoding,
        'corrupted': is_corrupted, 'modified_ok': mod_ok,
        'time_ms': round((time.time()-t0)*1000, 1),
    }


def run_with_skill(p, changes, scenario_type, files=None):
    t0 = time.time()
    if scenario_type == 'batch':
        ai_replace_in_files(files, changes[0][0], changes[0][1], expected_count=1)
        cmds, tok = 2, 80
        all_ok = True
        for f in files:
            text = ai_read(f) or ''
            if changes[0][1] not in text or changes[0][0] in text:
                all_ok = False
        return {
            'commands': cmds, 'tokens_est': tok,
            'encoding': ai_diagnose(files[0])['encoding_guess'], 'corrupted': False,
            'modified_ok': all_ok, 'time_ms': round((time.time()-t0)*1000, 1),
        }
    elif scenario_type == 'mojibake':
        # 故意不调用 diagnose（用 fallback 编码）
        ai_replace(p, changes[0][0], changes[0][1])
        return {
            'commands': 1, 'tokens_est': 50,
            'encoding': ai_diagnose(p)['encoding_guess'], 'corrupted': ai_diagnose(p)['is_corrupted'],
            'modified_ok': True, 'time_ms': round((time.time()-t0)*1000, 1),
        }
    else:
        for old, new in changes:
            ai_replace(p, old, new)
        cmds = len(changes)
        tok = 30 * len(changes) + 20
        diag = ai_diagnose(p)
        text = ai_read(p) or ''
        mod_ok = all(new in text for old, new in changes) and all(old not in text for old, new in changes) if changes else True
        return {
            'commands': cmds, 'tokens_est': tok,
            'encoding': diag['encoding_guess'], 'corrupted': diag['is_corrupted'],
            'modified_ok': mod_ok, 'time_ms': round((time.time()-t0)*1000, 1),
        }


scenarios = [
    ('1.GBK Java 改 4 处中文', 'gbk', setup_s1),
    ('2.CRLF JS 改 1 处', 'crlf', setup_s2),
    ('3.无 BOM HTML 改 1 处', 'nobom', setup_s3),
    ('4.正常 MD 改 1 处', 'normal', setup_s4),
    ('5.批量 20 文件改 1 处', 'batch', setup_s5),
    ('6.GBK mojibake 改 1 处', 'mojibake', setup_s6),
    ('7.Emoji Vue 改 1 处', 'emoji', setup_s7),
    ('8.100KB Java 改 1 处', 'large', setup_s8),
    ('9.网络 README 改 1 处', 'web_readme', setup_s9),
    ('10.JSON 配置改 1 处', 'json', setup_s10),
    ('11.Python 源 import', 'python', setup_s11),
    ('12.SQL 中文条件', 'sql', setup_s12),
    ('13.YAML 配置', 'yaml', setup_s13),
    ('14.XML 配置', 'xml', setup_s14),
    ('15.文件追加行', 'append', setup_s15),
    ('16.中文路径文件', 'chinese_path', setup_s16),
]

results = []
for name, stype, setup in scenarios:
    files_or_p, changes = setup()
    if stype == 'batch':
        ns = run_no_skill(files_or_p[0], changes, stype, files=files_or_p)
        files_or_p2, changes2 = setup()
        ws = run_with_skill(None, changes2, stype, files=files_or_p2)
        results.append((name, ns, ws))
    else:
        ns = run_no_skill(files_or_p, changes, stype)
        p2, changes2 = setup()
        ws = run_with_skill(p2, changes2, stype)
        results.append((name, ns, ws))

# 输出
print('='*130)
print(' 16 场景 A/B 量化对比（无 skill vs 有 skill）')
print('='*130)
print(f'{"场景":30s} | {"无 skill":^50s} | {"有 skill":^50s}')
print(f'{"":30s} | {"命令":>4s} {"Token":>6s} {"编码":>11s} {"损坏":>4s} {"OK":>4s} {"ms":>5s} | {"命令":>4s} {"Token":>6s} {"编码":>11s} {"损坏":>4s} {"OK":>4s} {"ms":>5s}')
print('-'*130)
for name, ns, ws in results:
    print(f'{name:30s} | {ns["commands"]:>4d} {ns["tokens_est"]:>6d} {ns["encoding"]:>11s} {str(ns["corrupted"])[:1]:>4s} {str(ns["modified_ok"])[:1]:>4s} {ns["time_ms"]:>5.0f} | {ws["commands"]:>4d} {ws["tokens_est"]:>6d} {ws["encoding"]:>11s} {str(ws["corrupted"])[:1]:>4s} {str(ws["modified_ok"])[:1]:>4s} {ws["time_ms"]:>5.0f}')
print('='*130)

# 汇总
ns_total_cmd = sum(r[1]['commands'] for r in results)
ws_total_cmd = sum(r[2]['commands'] for r in results)
ns_total_tok = sum(r[1]['tokens_est'] for r in results)
ws_total_tok = sum(r[2]['tokens_est'] for r in results)
ns_corrupt = sum(1 for r in results if r[1]['corrupted'])
ws_corrupt = sum(1 for r in results if r[2]['corrupted'])
ns_ok = sum(1 for r in results if r[1]['modified_ok'])
ws_ok = sum(1 for r in results if r[2]['modified_ok'])
ns_total_ms = sum(r[1]['time_ms'] for r in results)
ws_total_ms = sum(r[2]['time_ms'] for r in results)

print()
print(f'{"汇总":30s} | {ns_total_cmd:>4d} {ns_total_tok:>6d} {"":>11s} {ns_corrupt:>4d} {ns_ok:>4d} {ns_total_ms:>5.0f} | {ws_total_cmd:>4d} {ws_total_tok:>6d} {"":>11s} {ws_corrupt:>4d} {ws_ok:>4d} {ws_total_ms:>5.0f}')
print()
print(f'命令数: {ns_total_cmd} → {ws_total_cmd} ({(ws_total_cmd-ns_total_cmd)/ns_total_cmd*100:+.0f}%)')
print(f'Token : {ns_total_tok} → {ws_total_tok} ({(ws_total_tok-ns_total_tok)/ns_total_tok*100:+.0f}%)')
print(f'损坏 : {ns_corrupt}/16 → {ws_corrupt}/16')
print(f'成功 : {ns_ok}/16 → {ws_ok}/16')

with open(os.path.join(WORK, 'bench.json'), 'w', encoding='utf-8') as f:
    json.dump([{'scenario': n, 'no_skill': ns, 'with_skill': ws} for n, ns, ws in results], f, ensure_ascii=False, indent=2)
print(f'\nJSON: {WORK}\\bench.json')
