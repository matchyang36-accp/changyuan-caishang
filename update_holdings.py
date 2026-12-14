# -*- coding: utf-8 -*-
"""抓取最新行情，重算长远持仓的盈亏/收益率/仓位，生成 holdings.json，
并同步 index.html 内的离线快照。

用法：
  python update_holdings.py            # 仅更新本地数据
  python update_holdings.py --push     # 更新后 git commit + push 到 GitHub

行情源（按顺序自动切换，任一成功即可）：
  1. 东方财富 push2.eastmoney.com
  2. 腾讯财经 qt.gtimg.cn
  3. 新浪财经 hq.sinajs.cn

数量与成本按模拟交易持仓截图固定；现金金额固定。价格变动时盈亏/仓位自动重算。
"""
import json
import os
import re
import sys
import time
import datetime
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL_ADMIN = os.path.join(os.path.dirname(HERE), 'changyuan-admin')
OUT = os.path.join(HERE, 'holdings.json')
INDEX = os.path.join(HERE, 'index.html')

# 分组, 名称, 代码, 成本价, 数量, 小数位, 东方财富 secid
# 数量与成本按模拟交易持仓截图设置（2026-12-14）；现价随行情自动更新。
BASE = [
    ('白酒II',   '贵州茅台',    '600519', 1350.116, 300,    2, '1.600519'),
    ('白酒II',   '山西汾酒',    '600809', 188.012,  600,    2, '1.600809'),
    ('其他',     '标普500ETF',  '513500', 1.334,    111700, 3, '1.513500'),
    ('其他',     '中概互联ETF', '513050', 1.266,    155500, 3, '1.513050'),
    ('广告营销', '分众传媒',    '002027', 6.153,    5400,   2, '0.002027'),
]
DECMAP = {x[2]: x[5] for x in BASE}
CASH_AMOUNT = 44.83
ORDER = ['白酒II', '其他', '广告营销', '现金']
COLORS = {'白酒II': '#E8CE96', '其他': '#3A6EA5', '广告营销': '#D98C3F', '现金': '#6B8E7F'}
UA = {'User-Agent': 'Mozilla/5.0'}


def _request(url, headers=None, encoding='utf-8', retries=2):
    req = urllib.request.Request(url, headers=headers or UA)
    last = None
    for i in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read().decode(encoding, 'ignore')
        except Exception as e:
            last = e
            if i < retries - 1:
                time.sleep(2 * (i + 1))
    raise last


def to_symbol(code):
    """A 股代码转腾讯/新浪 symbol：6/5/9 开头为沪市，其余为深市。"""
    return ('sh' if code[0] in '569' else 'sz') + code


def fetch_eastmoney():
    codes = ','.join(x[6] for x in BASE)
    url = ('https://push2.eastmoney.com/api/qt/ulist.np/get'
           '?secids=' + codes +
           '&fields=f12,f2&ut=fa5fd1943c7b386f172d6893dbfba10b')
    data = json.loads(_request(url))
    diff = (data.get('data') or {}).get('diff') or []
    if not diff:
        raise RuntimeError('东方财富未返回数据')
    out = {}
    for d in diff:
        code = str(d.get('f12', ''))
        raw = d.get('f2')
        if code in DECMAP and raw not in (None, '-', 0):
            out[code] = int(raw) / (10 ** DECMAP[code])
    return out


def fetch_tencent():
    symbols = ','.join(to_symbol(x[2]) for x in BASE)
    text = _request('https://qt.gtimg.cn/q=' + symbols, encoding='gbk')
    out = {}
    for line in text.split(';'):
        line = line.strip()
        if not line.startswith('v_'):
            continue
        head, _, val = line.partition('=')
        code = head[2:][2:]  # v_sh600519 -> 600519
        parts = val.strip('"').split('~')
        if code in DECMAP and len(parts) > 3 and parts[3]:
            out[code] = float(parts[3])
    return out


def fetch_sina():
    symbols = ','.join(to_symbol(x[2]) for x in BASE)
    headers = dict(UA)
    headers['Referer'] = 'https://finance.sina.com.cn'
    text = _request('https://hq.sinajs.cn/list=' + symbols, headers=headers, encoding='gbk')
    out = {}
    for line in text.split(';'):
        line = line.strip()
        if not line.startswith('var hq_str_'):
            continue
        head, _, val = line.partition('=')
        code = head[len('var hq_str_'):][2:]
        parts = val.strip('"').split(',')
        if code in DECMAP and len(parts) > 3 and parts[3]:
            out[code] = float(parts[3])
    return out


SOURCES = [('东方财富', fetch_eastmoney), ('腾讯财经', fetch_tencent), ('新浪财经', fetch_sina)]


def fetch_prices():
    errors = []
    for name, fn in SOURCES:
        try:
            prices = fn()
            missing = [x[2] for x in BASE if x[2] not in prices]
            if missing:
                raise RuntimeError('缺少标的: ' + ','.join(missing))
            print('行情源：%s（成功）' % name)
            return prices, name
        except Exception as e:
            msg = '%s：%s' % (name, e)
            errors.append(msg)
            print('行情源：%s（失败：%s）' % (name, e))
    raise RuntimeError('所有行情源均失败 -> ' + ' | '.join(errors))


def build(prices, stamp, source):
    items = []
    for group, name, code, cost, qty, dec, _ in BASE:
        price = round(float(prices[code]), dec)
        market = price * qty
        cb = cost * qty
        pl = market - cb
        rate = (pl / cb * 100) if cb else 0
        items.append({
            'group': group, 'name': name, 'code': code,
            'cost': cost, 'price': price, 'qty': qty,
            'market': round(market, 2), 'pl': round(pl, 2),
            'rate': round(rate, 2), 'weight': 0,
        })
    total = sum(x['market'] for x in items) + CASH_AMOUNT
    for x in items:
        x['weight'] = round(x['market'] / total * 100, 2)
    items.append({
        'group': '现金', 'name': '现金', 'code': '',
        'cost': None, 'price': None, 'qty': None,
        'market': CASH_AMOUNT, 'pl': None, 'rate': None,
        'weight': round(CASH_AMOUNT / total * 100, 2),
    })
    total_pl = round(sum(x['pl'] or 0 for x in items), 2)
    total_cost = round(sum(x['cost'] * x['qty'] for x in items if x['qty']), 2)
    total_rate = round(total_pl / total_cost * 100, 2) if total_cost else 0
    win = sum(1 for x in items if (x['pl'] or 0) > 0)
    loss = sum(1 for x in items if (x['pl'] or 0) < 0)
    groups = {}
    for g in ORDER:
        groups[g] = round(sum(x['weight'] for x in items if x['group'] == g), 2)
    top = max(((v, g) for g, v in groups.items() if g != '现金'), default=(0, '—'))
    return {
        'updated_at': stamp,
        'source': source + '公开行情',
        'note': '演示数据，不构成任何投资建议；成本价与数量固定，现价、盈亏、收益率、仓位按最新行情自动重算',
        'colors': COLORS,
        'order': ORDER,
        'items': items,
        'summary': {
            'total_pl': total_pl, 'win': win, 'loss': loss,
            'top_group': top[1], 'top_weight': top[0],
            'cash': groups['现金'], 'total_market': round(total, 2),
            'total_cost': total_cost, 'total_rate': total_rate,
        },
    }


def sync_index_fallback(text):
    """把 index.html 内的 var FALLBACK={...} 离线快照替换为最新 text。"""
    with open(INDEX, 'r', encoding='utf-8') as f:
        html = f.read()
    pattern = re.compile(r'(  var FALLBACK=)\{.*?\n\};', re.S)
    updated, n = pattern.subn(lambda m: m.group(1) + text.rstrip() + ';', html, count=1)
    if n != 1:
        raise RuntimeError('index.html 中未找到 FALLBACK 数据块，离线快照未同步')
    with open(INDEX, 'w', encoding='utf-8') as f:
        f.write(updated)
    return n


def main():
    try:
        prices, source = fetch_prices()
    except Exception as e:
        print('行情抓取失败，保留原数据不覆盖:', e)
        return 1
    tz = datetime.timezone(datetime.timedelta(hours=8))
    stamp = datetime.datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')
    result = build(prices, stamp, source)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(text)
    mirror = os.path.join(LOCAL_ADMIN, 'holdings.json')
    if os.path.isdir(LOCAL_ADMIN):
        with open(mirror, 'w', encoding='utf-8') as f:
            f.write(text)
    try:
        sync_index_fallback(text)
        print('index.html 离线快照已同步')
    except Exception as e:
        print('警告：离线快照同步失败（主数据已更新）:', e)
    s = result['summary']
    print('更新成功', stamp, '来源', source, '总盈亏', s['total_pl'], '总收益率', str(s['total_rate']) + '%', '总市值', s['total_market'])
    for x in result['items']:
        print(' ', x['name'], '现价', x['price'], '盈亏', x['pl'], '仓位', str(x['weight']) + '%')
    if '--push' in sys.argv:
        import subprocess
        def run(cmd):
            p = subprocess.run(cmd, cwd=HERE, shell=True, capture_output=True, text=True)
            if p.returncode:
                print('命令失败:', cmd, p.stderr.strip())
            return p.returncode == 0
        if run('git add holdings.json index.html') and \
           run('git commit -m "自动更新持仓行情 ' + stamp + '"'):
            run('git push origin main')
    return 0


if __name__ == '__main__':
    sys.exit(main())
