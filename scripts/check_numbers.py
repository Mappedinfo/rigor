#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查草稿里的数字能不能溯源到真实结果。

用法：
    python check_numbers.py 草稿.md --source results/ --source config.yaml --allow 3 5

草稿里的每个数字必须满足其一，否则记为"未溯源"：
    1. 在某个 --source / --allow-file 文件里能找到——按草稿显示的小数位取整后相等；
    2. 在 --allow 里——用户给的、常识性的数；
    3. 在【】里——占位符，明确标为待补。
有未溯源数字时退出码为 1，并逐个列出位置和上下文。

它只能证明"这个数可能来自某个文件"，证明不了"确实来自那个文件"。
小整数几乎总能匹配到什么，所以它防的是凭空写出的数，防不了有意挑选——那要靠预先写好的成功标准和实验记录。
派生数字（差值、均值、加速比）要先用脚本算出来写进文件，再从文件里抄；这个脚本不替你算。
"""
import argparse
import json
import re
import sys
from pathlib import Path

# 数：可选符号、千分位、小数、科学计数、k/M/B 后缀。前面紧挨着字母或点的（v2、seed0、x1.5）不算数。
NUMBER = re.compile(r'(?<![A-Za-z_.])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?[kMB]?')
TOKEN = re.compile(r'([-+]?)(\d+)(?:\.(\d+))?(?:[eE]([-+]?\d+))?([kMB]?)$')
SUFFIX_EXP = {'k': 3, 'M': 6, 'B': 9}

SOURCE_EXTENSIONS = {'.json', '.csv', '.tsv', '.txt', '.log', '.yaml', '.yml', '.md', '.tex',
                     '.py', '.ini', '.toml', '.out'}
MAX_FILE_BYTES = 200 * 1024 * 1024

# 默认不检查：占位符、交叉引用、年份日期、引用编号、链接、LaTeX 的非正文命令。
IGNORE = [re.compile(p) for p in [
    r'【[^】]*】',
    r'\\(?:cite\w*|ref|eqref|label|usepackage|documentclass|includegraphics|setlength|vspace|hspace|'
    r'input|include|bibliography|bibliographystyle|graphicspath|newcommand|renewcommand|begin|end)'
    r'\*?\s*(?:\[[^\]]*\])?\s*(?:\{[^{}]*\})?(?:\[[^\]]*\])?',
    r'https?://\S+|\S+@\S+',
    r'(?<![\d.,eE])\d{4}-\d{2}-\d{2}\b|(?<![\d.,eE])\d{4}/\d{1,2}/\d{1,2}\b',
    r'(?<![\d.,:eE])\d{1,2}:\d{2}(?::\d{2})?\b',
    r'(?<![\d.,eE])(?:19|20)\d{2}\b',
    r'\[\s*\d+(?:\s*[,，–\-]\s*\d+)*\s*\]',
    r'(?:图|表|式|节|章|附录|算法|实验|引理|定理|命题|定义)\s*\d+(?:\.\d+)*',
    r'第\s*\d+\s*(?:节|章|部分|组|轮|次|步|个|条|种|类|列|行|页)',
    r'\b(?:Figure|Fig\.?|Table|Tab\.?|Section|Sec\.?|Eq\.?|Equation|Appendix|Algorithm|Lemma|'
    r'Theorem|Proposition|Definition|Experiment|Exp\.?|Run|Seed)\s*#?\d+(?:\.\d+)*',
]]
# 行首：列表序号、标题编号。只盖住序号本身。
LINE_START = [re.compile(r'^(\s*(?:>\s*)?)(\d+[.)]|[-*+])(\s+)'),
              re.compile(r'^(\s*#{1,6}\s+)(\d+(?:\.\d+)*\.?)(\s+)')]


def parse(token):
    """'85.12' → (85.12, 0.005)；'3e-4' → (0.0003, 5e-5)。容差 = 草稿所显示精度的一半。"""
    m = TOKEN.match(token)
    if not m:
        return None
    sign, integer, frac, exponent, suffix = m.groups()
    value = float(integer + ('.' + frac if frac else ''))
    decimals = len(frac) if frac else 0
    exp = int(exponent) if exponent else 0
    exp += SUFFIX_EXP.get(suffix, 0)
    value *= 10.0 ** exp
    if sign == '-':
        value = -value
    return value, 0.5 * 10.0 ** (exp - decimals)


def mask(line, extra):
    out = line
    for pattern in IGNORE + extra:
        out = pattern.sub(lambda m: ' ' * len(m.group(0)), out)
    for pattern in LINE_START:
        out = pattern.sub(lambda m: m.group(1) + ' ' * len(m.group(2)) + m.group(3), out)
    return out


def iter_tokens(masked):
    for m in NUMBER.finditer(masked):
        token, pos = m.group(0), m.start()
        # 区间 "84.6-85.3" 里的负号不是符号
        if token[0] == '-' and pos > 0 and masked[pos - 1].isdigit():
            token, pos = token[1:], pos + 1
        pct = m.end() < len(masked) and masked[m.end()] in '%％'
        yield token, pos, pct


def found(value, tol, pool, pct):
    for s in pool:
        if abs(value - s) <= tol:
            return True
        # 带百分号的数可以对应源里的小数：85.3% ↔ 0.8532
        if pct and abs(value - 100.0 * s) <= tol:
            return True
    return False


def load_numbers(paths):
    """读取所有来源文件，返回 (数值列表, 每个文件的说明)。"""
    values, report = [], []
    for raw in paths:
        path = Path(raw)
        if not path.exists():
            report.append(f'找不到：{raw}')
            continue
        files = [path] if path.is_file() else sorted(q for q in path.rglob('*') if q.is_file())
        for f in files:
            if f.suffix.lower() not in SOURCE_EXTENSIONS:
                continue
            if f.stat().st_size > MAX_FILE_BYTES:
                report.append(f'跳过（超过 {MAX_FILE_BYTES // 1024 // 1024} MB）：{f}')
                continue
            text = f.read_text(encoding='utf-8', errors='ignore')
            count = 0
            for m in NUMBER.finditer(text):
                parsed = parse(m.group(0).replace(',', ''))
                if parsed:
                    values.append(parsed[0])
                    count += 1
            report.append(f'{f}（{count} 个数）')
    return values, report


def context(line, pos, length, width=24):
    left = line[max(0, pos - width):pos].strip()
    right = line[pos + length:pos + length + width].strip()
    return ('…' if pos - width > 0 else '') + left + '⟦' + line[pos:pos + length] + '⟧' + right + ('…' if pos + length + width < len(line) else '')


def main():
    ap = argparse.ArgumentParser(description='检查草稿里的数字能不能溯源到结果文件。')
    ap.add_argument('draft', help='要检查的草稿（md / tex / txt）')
    ap.add_argument('--source', action='append', default=[], help='结果文件或目录，可重复')
    ap.add_argument('--allow', action='append', default=[], help='允许的数字，可重复，可写多个：--allow "3 5"')
    ap.add_argument('--allow-file', action='append', default=[], help='其中的数字全部允许的文件（如配置）')
    ap.add_argument('--ignore', action='append', default=[], help='额外不检查的正则，可重复')
    ap.add_argument('--no-code', action='store_true', help='跳过 ``` 围起来的代码块')
    ap.add_argument('--json', action='store_true', help='以 JSON 输出')
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass

    extra = [re.compile(p) for p in args.ignore]
    allowed = []
    for item in args.allow:
        for tok in NUMBER.findall(item):
            parsed = parse(tok.replace(',', ''))
            if parsed:
                allowed.append(parsed[0])
    source_values, report = load_numbers(args.source + args.allow_file)
    if not source_values and not allowed:
        print('没有加载到任何来源数字。请用 --source 指向结果文件或目录，或用 --allow 给出允许的数字。', file=sys.stderr)
        return 2

    lines = Path(args.draft).read_text(encoding='utf-8', errors='ignore').splitlines()
    in_code, total, sourced, unsourced = False, 0, 0, []
    for number, line in enumerate(lines, 1):
        if args.no_code:
            if line.strip().startswith('```'):
                in_code = not in_code
                continue
            if in_code:
                continue
        for token, pos, pct in iter_tokens(mask(line, extra)):
            parsed = parse(token.replace(',', ''))
            if not parsed:
                continue
            total += 1
            if found(parsed[0], parsed[1], allowed, pct) or found(parsed[0], parsed[1], source_values, pct):
                sourced += 1
            else:
                unsourced.append({'line': number, 'token': token, 'context': context(line, pos, len(token))})

    if args.json:
        print(json.dumps({'draft': args.draft, 'total': total, 'sourced': sourced,
                          'unsourced': unsourced, 'sources': report}, ensure_ascii=False, indent=2))
    else:
        print(f'草稿：{args.draft}')
        print(f'来源：{len(report)} 个文件，{len(source_values)} 个数；--allow：{len(allowed)} 个')
        print(f'数字：共 {total} 个，已溯源 {sourced} 个，未溯源 {len(unsourced)} 个')
        for item in report:
            print(f'  来源 {item}')
        if unsourced:
            print('未溯源：')
            for item in unsourced:
                print(f'  第 {item["line"]} 行  {item["token"]}  {item["context"]}')
            print('把这些数改成从结果文件里抄来的，或改成【】；算出来的数先由脚本写进文件再抄。')
    return 1 if unsourced else 0


if __name__ == '__main__':
    sys.exit(main())
