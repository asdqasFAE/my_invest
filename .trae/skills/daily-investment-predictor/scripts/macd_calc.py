# -*- coding: utf-8 -*-
# MACD 实算脚本模板 —— 每日预测更新时拷贝到 Temp 运行后删除
# 依赖：仅标准库（json, urllib.request, datetime, collections）
# 用法：python thisfile.py → 自动拉四线+两ETF+实时快照 → 打印 MACD 简报

import json, urllib.request, datetime
from collections import OrderedDict

# ============ 数据抓取 ============

def fetch(url, referer=None, encoding='utf-8'):
    req = urllib.request.Request(url)
    req.add_header('User-Agent', 'Mozilla/5.0')
    if referer:
        req.add_header('Referer', referer)
    return urllib.request.urlopen(req, timeout=30).read().decode(encoding, 'ignore')

def fetch_futures(symbol, host):
    """新浪期货/全球期货日K。
    host: InnerFuturesNewService（国内期货，方法 getDailyKLine）
          GlobalFuturesService（全球期货，方法 2026-10-30 起用 getGlobalFuturesDailyKLine；
          旧 getDailyKLine 已被新浪下线（Service not found），保留作回退。"""
    if host == 'InnerFuturesNewService':
        urls = [f'https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20t=/{host}.getDailyKLine?symbol={symbol}']
    else:
        urls = [f'https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20t=/{host}.{m}?symbol={symbol}'
                for m in ('getGlobalFuturesDailyKLine', 'getDailyKLine')]
    last_err = None
    for url in urls:
        try:
            raw = fetch(url)
            j = raw[raw.index('['):raw.rindex(']')+1]
            data = json.loads(j)
            if symbol == 'SC2612':
                return [(x['d'], float(x['o']), float(x['h']), float(x['l']), float(x['c']), float(x['v'] or 0)) for x in data]
            else:
                return [(x['date'], float(x['open']), float(x['high']), float(x['low']), float(x['close']), float(x.get('volume') or 0)) for x in data]
        except Exception as e:
            last_err = e
    raise last_err

def fetch_a_share(symbol):
    """新浪A股/ETF日K。symbol: sz002594 / sh518880 / sz161129 等"""
    raw = fetch(f'https://quotes.sina.cn/cn/api/jsonp_v2.php/var%20t=/CN_MarketDataService.getKLineData?symbol={symbol}&scale=240&ma=no&datalen=250')
    j = raw[raw.index('['):raw.rindex(']')+1]
    return [(x['day'], float(x['open']), float(x['high']), float(x['low']), float(x['close']), float(x['volume'])) for x in json.loads(j)]

def fetch_realtime(codes):
    """hq 实时快照。codes: 逗号分隔，如 'hf_OIL,hf_XAU,sz161129'。GBK 编码！"""
    raw = fetch(f'https://hq.sinajs.cn/list={codes}', referer='https://finance.sina.com.cn', encoding='gbk')
    out = {}
    for line in raw.strip().split('\n'):
        if '="' not in line: continue
        key = line.split('=')[0].replace('var hq_str_', '')
        f = line.split('="')[1].rstrip('";').split(',')
        try:
            if key.startswith('sz') or key.startswith('sh'):
                out[key] = {'name': f[0], 'open': float(f[1]), 'prev': float(f[2]),
                            'cur': float(f[3]), 'high': float(f[4]), 'low': float(f[5]),
                            'vol': float(f[8]), 'time': f[-2] if len(f) > 1 else ''}
            elif key.startswith('nf_'):
                # 国内商品期货：f[0]名 f[2]开 f[3]高 f[4]低 f[6]现 f[7]昨结
                out[key] = {'name': f[0], 'open': float(f[2]) if f[2] else 0,
                            'high': float(f[3]) if f[3] else 0, 'low': float(f[4]) if f[4] else 0,
                            'cur': float(f[6]) if f[6] else 0,
                            'prev_settle': float(f[7]) if len(f) > 7 and f[7] else 0}
            elif key.startswith('hf_'):
                # 全球期货/外汇
                out[key] = {'cur': float(f[0]) if f[0] else 0, 'name': f[6] if len(f) > 6 else key}
        except (ValueError, IndexError) as e:
            out[key] = {'raw': line, 'err': str(e)}
    return out

# ============ MACD 计算 ============

def ema(s, n):
    k = 2/(n+1); out = []; e = s[0]
    for i, x in enumerate(s):
        e = x if i == 0 else x*k + e*(1-k)
        out.append(e)
    return out

def macd(closes):
    dif = [a-b for a, b in zip(ema(closes, 12), ema(closes, 26))]
    dea = ema(dif, 9)
    hist = [2*(a-b) for a, b in zip(dif, dea)]
    return dif, dea, hist

def last_cross(dif, dea, n=60):
    """最近 n 根内最后一次金叉/死叉。返回 ('金叉'/死叉, 索引) 或 (None, None)"""
    for i in range(len(dif)-1, max(len(dif)-1-n, 0), -1):
        if dif[i-1] <= dea[i-1] and dif[i] > dea[i]: return ('金叉', i)
        if dif[i-1] >= dea[i-1] and dif[i] < dea[i]: return ('死叉', i)
    return (None, None)

def vol_ratio(volumes):
    """近5日均量 ÷ 前20日均量"""
    if len(volumes) < 25 or not any(volumes[-5:]): return None
    base = sum(volumes[-25:-5])/20
    return round((sum(volumes[-5:])/5)/base, 2) if base else None

def weekly_bars(bars):
    """日K → 周K 聚合（按 isocalendar 周分组，OHLCV 合成）"""
    wk = OrderedDict()
    for d, o, h, l, c, v in bars:
        dt = datetime.date.fromisoformat(d.replace('/', '-')[:10])
        key = dt.isocalendar()[:2]
        if key not in wk:
            wk[key] = [d, o, h, l, c, v]
        else:
            r = wk[key]
            r[2] = max(r[2], h); r[3] = min(r[3], l); r[4] = c; r[5] += v
    return list(wk.values())

# ============ 简报输出 ============

def report(name, bars, note=''):
    closes = [b[4] for b in bars]; vols = [b[5] for b in bars]
    dif, dea, hist = macd(closes)
    print(f'\n===== {name} {note} =====')
    for b in bars[-3:]:
        print(f'  {b[0]} O{b[1]:g} H{b[2]:g} L{b[3]:g} C{b[4]:g} V{b[5]:g}')
    print(f'日K: DIF {dif[-1]:.2f} DEA {dea[-1]:.2f} 柱 {hist[-1]:.2f}（前 {hist[-2]:.2f}, 前2 {hist[-3]:.2f}）')
    cross, idx = last_cross(dif, dea)
    if cross:
        print(f'  最后交叉: {cross} @ {bars[idx][0]}')
    else:
        print('  60根内无交叉')
    hi = max(b[2] for b in bars[-120:]); lo = min(b[3] for b in bars[-120:])
    pos = (closes[-1]-lo)/(hi-lo)*100 if hi != lo else 0
    print(f'  120日区间 {lo:g}–{hi:g} | 位置 {pos:.0f}%')
    vr = vol_ratio(vols)
    if vr: print(f'  日放量倍数 {vr}')
    if len(bars) >= 130:
        wb = weekly_bars(bars); wc = [b[4] for b in wb]; wv = [b[5] for b in wb]
        wd, we, wh = macd(wc)
        wcr, widx = last_cross(wd, we, 30)
        cs = f' | 最后交叉 {wcr} @ {wb[widx][0]}' if wcr else ''
        print(f'周K({len(wb)}根): 柱 {wh[-1]:.2f}（前 {wh[-2]:.2f}）{cs}')
        if sum(wv[-5:]) > 0 and sum(wv[-25:-5]) > 0:
            wr = (sum(wv[-5:])/5)/(sum(wv[-25:-5])/20)
            print(f'  周放量倍数 {round(wr, 2)}')

# ============ 主程序 ============

if __name__ == '__main__':
    now = datetime.datetime.now()
    print(f'=== 采集 {now:%Y-%m-%d %H:%M:%S} ===')

    # 1. SC2612
    try:
        sc = fetch_futures('SC2612', 'InnerFuturesNewService')
        report('SC2612', sc, '（今日K进行中）' if sc[-1][0][:10] == now.strftime('%Y-%m-%d') else '')
    except Exception as e:
        print(f'\n===== SC2612 FAIL: {type(e).__name__} {e}')

    # 2. 布伦特 + GC（GlobalFuturesService 偶发 ValueError，重试一次）
    for sym, nm in [('OIL', '布伦特 OIL'), ('GC', 'COMEX金 GC')]:
        try:
            bars = fetch_futures(sym, 'GlobalFuturesService')
            report(nm, bars, '（今日K进行中）' if bars[-1][0][:10] == now.strftime('%Y-%m-%d') else '')
        except Exception as e1:
            print(f'\n===== {nm} FAIL 1: {type(e1).__name__} {e1} → 重试')
            try:
                bars = fetch_futures(sym, 'GlobalFuturesService')
                report(nm, bars)
            except Exception as e2:
                print(f'===== {nm} FAIL 2: {type(e2).__name__} {e2}（降级：仅实时快照）')

    # 3. A股 + ETF
    for sym, nm in [('sz161129', '161129原油ETF'), ('sh518880', '518880黄金ETF'),
                    ('sz002594', '比亚迪'), ('sz159915', '159915'), ('sz399006', '创业板指')]:
        try:
            bars = fetch_a_share(sym)
            report(nm, bars, '（今日K进行中）' if bars[-1][0][:10] == now.strftime('%Y-%m-%d') else '')
        except Exception as e:
            print(f'\n===== {nm} FAIL: {type(e).__name__} {e}')

    # 4. 实时快照
    print('\n=== 实时快照（GBK解析）===')
    try:
        rt = fetch_realtime('hf_OIL,hf_XAU,hf_GC,nf_SC2612,sz161129,sh518880,sz002594,sz159915,sz399006')
        for key, d in rt.items():
            if 'err' in d:
                print(f'{key} 解析失败: {d}')
                continue
            if key.startswith(('sz', 'sh')):
                chg = (d['cur']-d['prev'])/d['prev']*100 if d['prev'] else 0
                print(f'{key} {d["name"]}: {d["cur"]} ({chg:+.2f}%) 昨收 {d["prev"]} 高 {d["high"]} 低 {d["low"]}')
            elif key.startswith('nf_'):
                print(f'{key} {d["name"]}: {d["cur"]} 高 {d["high"]} 低 {d["low"]} 昨结 {d["prev_settle"]}')
            elif key.startswith('hf_'):
                print(f'{key}: {d["cur"]}')
    except Exception as e:
        print(f'实时快照 FAIL: {type(e).__name__} {e}')
