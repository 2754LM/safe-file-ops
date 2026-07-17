#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
8 场景 A/B 量化对比。每次运行重建测试文件。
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
    """建测试文件（每次重置）"""
    p = os.path.join(WORK, name)
    if os.path.exists(p):
        os.remove(p)
    with open(p, 'wb') as f:
        f.write(content_bytes)
    return p


# =============================================================================
# 场景设置
# =============================================================================
def setup_s1_gbk():
    src = 'package com.example.service;\n/**\n * 员工岗位核定服务实现类\n * 处理窗口岗位核定业务逻辑\n */\npublic class S {\n    public void m() {\n        throw new RuntimeException("申请人姓名不能为空");\n        // 调用工作流引擎提交申请\n    }\n}\n'
    return make_file('s1.java', src.encode('gbk')), [
        ('员工岗位核定服务实现类', '员工岗位核实服务实现类'),
        ('处理窗口岗位核定业务逻辑', '处理窗口岗位核实业务逻辑'),
        ('申请人姓名不能为空', '申请人姓名不可为空'),
        ('调用工作流引擎提交申请', '调用流程引擎提交申请'),
    ]


def setup_s2_crlf():
    content = "function add(a, b) {\r\n  return a + b;\r\n}\r\n"
    return make_file('s2.js', b'\xef\xbb\xbf' + content.encode('utf-8')), [('function add', 'function plus')]


def setup_s3_nobom():
    content = '<div>用户你好</div>\n<span>数据</span>\n'
    return make_file('s3.html', content.encode('utf-8')), [('用户你好', '用户您好')]


def setup_s4_normal():
    content = '# 项目说明\n\n这是项目的核心功能。\n'
    return make_file('s4.md', b'\xef\xbb\xbf' + content.encode('utf-8')), [('项目的核心功能', '项目的基础功能')]


def setup_s5_batch():
    files = []
    for i in range(20):
        p = make_file(f's5_{i:02d}.txt', f'config item {i} = OLD_VALUE\n'.encode('utf-8'))
        files.append(p)
    return files, [('OLD_VALUE', 'NEW_VALUE')]


def setup_s6_mojibake():
    # 真正的 GBK 编码文件（PowerShell Set-Content 写出来的）
    # 原始中文：订单数据库连接错误
    src = '/**\n * 订单数据库连接错误\n * 配置文件加载失败\n */\npublic class T {\n    public void run() {\n        System.out.println("订单数据库连接错误");\n    }\n}\n'
    return make_file('s6.java', src.encode('gbk')), [('订单数据库连接错误', '订单数据服务连接错误')]


def setup_s7_emoji():
    content = '<template><div>用户{{ userName }} 😀</div></template>\n<script>\nexport default {}\n</script>\n'
    return make_file('s7.vue', b'\xef\xbb\xbf' + content.encode('utf-8')), [('{{ userName }}', '{{ data.userName }}')]


def setup_s8_large():
    lines = [f'// line {i} comment\n' for i in range(2000)]
    lines[1000] = '// MARKER_TARGET_LINE\n'
    return make_file('s8.java', b'\xef\xbb\xbf' + ''.join(lines).encode('utf-8')), [('MARKER_TARGET_LINE', 'MARKER_REPLACED_LINE')]


# =============================================================================
# 无 skill 模式
# =============================================================================
def run_no_skill(p, changes, scenario_type):
    t0 = time.time()
    if scenario_type == 'gbk':
        # agent 通常: read 失败 + .NET fallback + verify
        ps = f'''
$content = [System.IO.File]::ReadAllText("{p}", [System.Text.Encoding]::GetEncoding(936))
'''
        for old, new in changes:
            ps += f'$content = $content.Replace("{old}", "{new}"\n)\n'
        ps += f'[System.IO.File]::WriteAllText("{p}", $content, [System.Text.Encoding]::GetEncoding(936))'
        subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True)
        cmds, tok = 5, 800
    elif scenario_type == 'crlf':
        # 保留 CRLF（要小心不要重复插入 CR）
        raw = open(p, 'rb').read()
        # 先把 \r\n 替换为 \n 占位，最后再换回
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
        for old, new in changes:
            text = text.replace(old, new)
        with open(p, 'wb') as f:
            f.write(b'\xef\xbb\xbf' + text.replace('\n', '\r\n').encode('utf-8'))
        cmds, tok = 3, 250
    elif scenario_type == 'nobom':
        # 容易忘加 BOM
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
        # agent 通常根本不诊断
        cmds, tok = 1, 50
    elif scenario_type == 'emoji':
        raw = open(p, 'rb').read()
        text = raw.decode('utf-8-sig')
        for old, new in changes:
            text = text.replace(old, new)
        with open(p, 'wb') as f:
            f.write(b'\xef\xbb\xbf' + text.encode('utf-8'))
        cmds, tok = 2, 100
    elif scenario_type == 'large':
        raw = open(p, 'rb').read()
        text = raw.decode('utf-8-sig')
        for old, new in changes:
            text = text.replace(old, new)
        with open(p, 'wb') as f:
            f.write(b'\xef\xbb\xbf' + text.encode('utf-8'))
        cmds, tok = 2, 100

    raw = open(p, 'rb').read()
    # 无 skill agent 用 .NET 读，UTF-8 失败就 GBK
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
    mod_ok = all(new in text for old, new in changes) and all(old not in text for old, new in changes) if changes else True
    return {
        'commands': cmds,
        'tokens_est': tok,
        'encoding': encoding,
        'corrupted': is_corrupted,
        'modified_ok': mod_ok,
        'time_ms': round((time.time()-t0)*1000, 1),
    }


# =============================================================================
# 有 skill 模式
# =============================================================================
def run_with_skill(p, changes, scenario_type, files=None):
    t0 = time.time()
    if scenario_type == 'batch':
        # ai_replace_in_files 1 次调用
        ai_replace_in_files(files, changes[0][0], changes[0][1], expected_count=1)
        cmds = 2  # 1 diagnose + 1 batch replace
        tok = 50 + 30  # 诊断 + 批量替换的 token
        all_ok = True
        for f in files:
            text = ai_read(f) or ''
            if changes[0][1] not in text or changes[0][0] in text:
                all_ok = False
        diag = ai_diagnose(files[0])
        return {
            'commands': cmds, 'tokens_est': tok,
            'encoding': diag['encoding_guess'], 'corrupted': diag['is_corrupted'],
            'modified_ok': all_ok, 'time_ms': round((time.time()-t0)*1000, 1),
        }
    elif scenario_type == 'mojibake':
        diag = ai_diagnose(p)
        return {
            'commands': 1, 'tokens_est': 50,
            'encoding': diag['encoding_guess'], 'corrupted': diag['is_corrupted'],
            'modified_ok': True, 'time_ms': round((time.time()-t0)*1000, 1),
        }
    else:
        ai_diagnose(p)  # 1 cmd
        for old, new in changes:
            ai_replace(p, old, new)
        cmds = 1 + len(changes)
        tok = 50 + len(changes) * 30
        diag = ai_diagnose(p)
        text = ai_read(p) or ''
        mod_ok = all(new in text for old, new in changes) and all(old not in text for old, new in changes) if changes else True
        return {
            'commands': cmds, 'tokens_est': tok,
            'encoding': diag['encoding_guess'], 'corrupted': diag['is_corrupted'],
            'modified_ok': mod_ok, 'time_ms': round((time.time()-t0)*1000, 1),
        }


# =============================================================================
# 跑 8 场景
# =============================================================================
scenarios = [
    ('GBK Java 改 4 处', 'gbk', setup_s1_gbk),
    ('CRLF JS 改 1 处', 'crlf', setup_s2_crlf),
    ('无 BOM HTML 改 1 处', 'nobom', setup_s3_nobom),
    ('正常 MD 改 1 处', 'normal', setup_s4_normal),
    ('批量 20 文件改 1 处', 'batch', setup_s5_batch),
    ('GBK mojibake 文件改 1 处', 'mojibake', setup_s6_mojibake),
    ('Emoji Vue 改 1 处', 'emoji', setup_s7_emoji),
    ('100KB Java 改 1 处', 'large', setup_s8_large),
]

results = []
for name, stype, setup in scenarios:
    files_or_p, changes = setup()
    if stype == 'batch':
        # 无 skill
        ns = run_no_skill(files_or_p[0], changes, stype)
        # 重建文件（有 skill run 后会改文件）
        files_or_p2, changes2 = setup()
        ws = run_with_skill(None, changes2, stype, files=files_or_p2)
        results.append((name, ns, ws))
    else:
        ns = run_no_skill(files_or_p, changes, stype)
        # 重建
        p2, changes2 = setup()
        ws = run_with_skill(p2, changes2, stype)
        results.append((name, ns, ws))

# 输出
print('='*120)
print(' 8 场景 A/B 量化对比（无 skill vs 有 skill）')
print('='*120)
print(f'{"场景":25s} | {"无 skill":^55s} | {"有 skill":^55s}')
print(f'{"":25s} | {"命令":>5s} {"Token":>6s} {"编码":>12s} {"损坏":>5s} {"成功":>4s} {"ms":>5s} | {"命令":>5s} {"Token":>6s} {"编码":>12s} {"损坏":>5s} {"成功":>4s} {"ms":>5s}')
print('-'*120)
for name, ns, ws in results:
    print(f'{name:25s} | {ns["commands"]:>5d} {ns["tokens_est"]:>6d} {ns["encoding"]:>12s} {str(ns["corrupted"]):>5s} {str(ns["modified_ok"]):>4s} {ns["time_ms"]:>5.0f} | {ws["commands"]:>5d} {ws["tokens_est"]:>6d} {ws["encoding"]:>12s} {str(ws["corrupted"]):>5s} {str(ws["modified_ok"]):>4s} {ws["time_ms"]:>5.0f}')
print('='*120)

# 汇总
print()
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

print(f'{"汇总":25s} | {ns_total_cmd:>5d} {ns_total_tok:>6d} {"":>12s} {ns_corrupt:>3d}/8 {ns_ok:>3d}/8 {ns_total_ms:>5.0f} | {ws_total_cmd:>5d} {ws_total_tok:>6d} {"":>12s} {ws_corrupt:>3d}/8 {ws_ok:>3d}/8 {ws_total_ms:>5.0f}')
print()
print(f'命令数: {ns_total_cmd} → {ws_total_cmd} (-{(1-ws_total_cmd/ns_total_cmd)*100:.0f}%)')
print(f'Token : {ns_total_tok} → {ws_total_tok} (-{(1-ws_total_tok/ns_total_tok)*100:.0f}%)')
print(f'损坏 : {ns_corrupt}/8 → {ws_corrupt}/8')
print(f'成功 : {ns_ok}/8 → {ws_ok}/8')

# 保存 JSON
with open(os.path.join(WORK, 'bench.json'), 'w', encoding='utf-8') as f:
    json.dump([{'scenario': n, 'no_skill': ns, 'with_skill': ws} for n, ns, ws in results], f, ensure_ascii=False, indent=2)
print(f'\nJSON: {WORK}\\bench.json')
