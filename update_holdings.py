# -*- coding: utf-8 -*-
"""抓取最新行情，重算长远持仓的盈亏/收益率/仓位，生成 holdings.json。

用法：
  python update_holdings.py            # 仅更新本地 holdings.json
  python update_holdings.py --push     # 更新后 git commit + push 到 GitHub

行情源：东方财富公开接口 push2.eastmoney.com（服务端抓取，无跨域问题）。
数量由原截图盈亏反推；成本价固定；现金金额固定。价格变动时盈亏/仓位自动重算。
"""
import json
import os
import sys
import datetime
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL_ADMIN = os.path.join(os.path.dirname(HERE), 'changyuan-admin')
OUT = os.path.join(HERE, 'holdings.json')

# 成本价与数量固定（来自截图，数量按盈亏反推）
BASE = [
    ('白酒II',   '贵州茅台',    '600519', 1350.116, 300,   2, '1.600519'),
    ('白酒II',   '山西汾酒',    '600809', 188.012,  600,   2, '1.600809'),
    ('其他',     '标普500ETF',  '513500', 1.334,    111724, 3, '1.513500'),
    ('其他',     '中概互联ETF', '513050', 1.267,    155037, 3, '1.513050'),
    ('广告营销', '分众传媒',    '002027', 6.478,    3100,  2, '0.002027'),
]
CASH_AMOUNT = 13512.82
ORDER = ['白酒II', '其他', '广告营销', '现金']
COLORS = {'白酒II': '#E8CE96', '其他': '#3A6EA5', '广告营销': '#D98C3F', '现金': '#6B8E7F'}


def fetch_prices():
    codes = ','.join(x[6] for x in BASE)
    url = ('https://push2.eastmoney.com/api/qt/ulist.np/get'
           '?secids=' + codes +
           '&fields=f12,f2,f3,f14&ut=fa5fd1943c7b386f172d6893dbfba10b')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    data = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode('utf-8'))
            break
        except Exception as e:
            if attempt == 2:
                raise
            import time
            time.sleep(3 * (attempt + 1))
    diff = data.get('data', {}).get('diff') or []
    if not diff:
        raise RuntimeError('行情接口未返回数据')
    out = {}
    for d in diff:
        code = str(d.get('f12', ''))
        raw = d.get('f2')
        if not code or raw in (None, '-', 0):
            raise RuntimeError('行情数据异常: ' + repr(d))
        out[code] = int(raw)
    for x in BASE:
        if x[2] not in out:
            raise RuntimeError('缺少标的行情: ' + x[2])
    return out


def build(payload, stamp):
    items = []
    for group, name, code, cost, qty, dec, _ in payload:
        price = int(BASE_PRICES[code]) / (10 ** dec)
        market = price * qty
        cb = cost * qty
        pl = market - cb
        rate = (pl / cb * 100) if cb else 0
        items.append({
            'group': group, 'name': name, 'code': code,
            'cost': cost, 'price': round(price, dec), 'qty': qty,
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
        'source': '东方财富公开行情',
        'note': '成本价与数量固定；现价、盈亏、收益率、仓位按最新行情自动重算',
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


BASE_PRICES = {}


def main():
    global BASE_PRICES
    try:
        BASE_PRICES = fetch_prices()
    except Exception as e:
        print('行情抓取失败，保留原数据不覆盖:', e)
        return 1
    tz = datetime.timezone(datetime.timedelta(hours=8))
    stamp = datetime.datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')
    result = build(BASE, stamp)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(text)
    mirror = os.path.join(LOCAL_ADMIN, 'holdings.json')
    if os.path.isdir(LOCAL_ADMIN):
        with open(mirror, 'w', encoding='utf-8') as f:
            f.write(text)
    s = result['summary']
    print('更新成功', stamp, '总盈亏', s['total_pl'], '总收益率', str(s['total_rate']) + '%', '总市值', s['total_market'])
    for x in result['items']:
        print(' ', x['name'], '现价', x['price'], '盈亏', x['pl'], '仓位', str(x['weight']) + '%')
    if '--push' in sys.argv:
        import subprocess
        def run(cmd):
            p = subprocess.run(cmd, cwd=HERE, shell=True, capture_output=True, text=True)
            if p.returncode:
                print('命令失败:', cmd, p.stderr.strip())
            return p.returncode == 0
        if run('git add holdings.json') and run('git commit -m "更新持仓行情数据 ' + stamp + '"'):
            run('git push origin main')
    return 0


if __name__ == '__main__':
    sys.exit(main())
