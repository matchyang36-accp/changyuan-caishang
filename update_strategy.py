# -*- coding: utf-8 -*-
"""抓取蛋卷基金指数估值，生成 strategy.json，并同步 index.html 内策略页离线快照。

自动字段：数据日期、PE-TTM、PE 十年分位、PB（来源：蛋卷基金指数估值）
手填字段：参考高点跌幅、剩余储备及已触发档位（每次更新保留原值，不覆盖）

用法：
  python update_strategy.py            # 仅更新本地数据
  python update_strategy.py --push     # 更新后 git commit + push
"""
import json
import os
import re
import sys
import time
import datetime
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'strategy.json')
INDEX = os.path.join(HERE, 'index.html')
URL = 'https://danjuanfunds.com/djapi/index_eva/dj'
UA = {'User-Agent': 'Mozilla/5.0'}

TARGETS = {'SP500': '标普500', 'SH000300': '沪深300'}
# 首次生成时的手填初始值（来自策略文档填写示例）
DEFAULT_MANUAL = {
    'SP500': {'high_drop': '93.21%', 'reserve': '100% - 0'},
    'SH000300': {'high_drop': '53.14%', 'reserve': '100% - 0'},
}


def _request(url, retries=2):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read().decode('utf-8', 'ignore')
        except Exception as e:
            last = e
            if i < retries - 1:
                time.sleep(2 * (i + 1))
    raise last


def fetch():
    items = json.loads(_request(URL))['data']['items']
    fetched = {}
    for code, name in TARGETS.items():
        item = next((x for x in items if x.get('index_code') == code), None)
        if not item:
            raise RuntimeError('估值接口缺少标的: ' + name)
        fetched[code] = {
            'name': name,
            'date': item.get('date') or '',
            'pe': round(float(item['pe']), 2),
            'pe_pct': round(float(item['pe_percentile']) * 100, 2),
            'pb': round(float(item['pb']), 2),
        }
    return fetched


def build(fetched, stamp):
    manual = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, 'r', encoding='utf-8') as f:
                old = json.load(f)
            for code in TARGETS:
                oi = old.get('indices', {}).get(code, {})
                manual[code] = {
                    'high_drop': oi.get('high_drop', DEFAULT_MANUAL[code]['high_drop']),
                    'reserve': oi.get('reserve', DEFAULT_MANUAL[code]['reserve']),
                }
        except Exception:
            manual = dict(DEFAULT_MANUAL)
    else:
        manual = dict(DEFAULT_MANUAL)
    indices = {}
    for code in TARGETS:
        merged = dict(fetched[code])
        merged.update(manual[code])
        indices[code] = merged
    return {
        'updated_at': stamp,
        'source': '蛋卷基金指数估值',
        'note': '日期/PE-TTM/PE十年分位/PB 自动更新；参考高点跌幅、剩余储备及档位为手动填写（更新时保留）',
        'indices': indices,
    }


def sync_index_fallback(text):
    with open(INDEX, 'r', encoding='utf-8') as f:
        html = f.read()
    pattern = re.compile(r'(  var STRATEGY_FALLBACK=)\{.*?\n\};', re.S)
    updated, n = pattern.subn(lambda m: m.group(1) + text.rstrip() + ';', html, count=1)
    if n != 1:
        raise RuntimeError('index.html 中未找到 STRATEGY_FALLBACK 数据块')
    with open(INDEX, 'w', encoding='utf-8') as f:
        f.write(updated)


def main():
    try:
        fetched = fetch()
    except Exception as e:
        print('估值抓取失败，保留原数据不覆盖:', e)
        return 1
    tz = datetime.timezone(datetime.timedelta(hours=8))
    stamp = datetime.datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')
    result = build(fetched, stamp)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(text)
    try:
        sync_index_fallback(text)
        print('index.html 策略离线快照已同步')
    except Exception as e:
        print('警告：策略离线快照同步失败（主数据已更新）:', e)
    print('更新成功', stamp, '来源', result['source'])
    for code, x in result['indices'].items():
        print(' ', x['name'], '日期', x['date'], 'PE', x['pe'],
              'PE分位', str(x['pe_pct']) + '%', 'PB', x['pb'],
              '| 手填: 高点跌幅', x['high_drop'], '储备', x['reserve'])
    if '--push' in sys.argv:
        import subprocess
        def run(cmd):
            p = subprocess.run(cmd, cwd=HERE, shell=True, capture_output=True, text=True)
            if p.returncode:
                print('命令失败:', cmd, p.stderr.strip())
            return p.returncode == 0
        if run('git add strategy.json index.html') and \
           run('git commit -m "自动更新策略估值 ' + stamp + '"'):
            run('git push origin main')
    return 0


if __name__ == '__main__':
    sys.exit(main())
