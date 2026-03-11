# -*- coding: utf-8 -*-
"""
选股平台 - 稳定版
"""
import baostock as bs
import pandas as pd
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn
import re
import datetime

app = FastAPI(title="智能选股平台")
bs.login()


def get_all_stocks():
    """获取所有股票列表"""
    rs = bs.query_all_stock()
    stocks = []
    while rs.next():
        stocks.append({'code': rs.get_row_data()[0], 'name': rs.get_row_data()[1]})
    return pd.DataFrame(stocks)


def get_stock_data(codes):
    """获取股票数据"""
    result = []
    for code, name in codes:
        if code.startswith('sh.000') or code.startswith('sz.399'):
            continue
        try:
            rs = bs.query_history_k_data_plus(
                code, 'date,open,high,low,close,volume,amount,turn',
                start_date=(datetime.datetime.now() - datetime.timedelta(days=35)).strftime('%Y-%m-%d'),
                end_date=datetime.datetime.now().strftime('%Y-%m-%d'),
                frequency='d', adjustflag='2'
            )
            data = []
            while rs.next():
                data.append(rs.get_row_data())
            if len(data) >= 5:
                close_prices = [float(d[4]) for d in data if d[4]]
                if len(close_prices) < 5:
                    continue
                current = close_prices[-1]
                prev = close_prices[-2]
                if current <= 0 or prev <= 0:
                    continue
                change = (current - prev) / prev * 100
                turnover = float(data[-1][7]) if data[-1][7] else 0
                amount_val = float(data[-1][6]) if data[-1][6] else 0
                ma5 = sum(close_prices[-5:]) / 5
                bias_5d = (current - ma5) / ma5 * 100
                limit_up_30d = False
                for d in data:
                    if d[4] and d[3]:
                        high_p = float(d[3])
                        close_p = float(d[4])
                        if high_p > 0 and close_p / high_p > 0.99:
                            limit_up_30d = True
                            break
                prev_amount = float(data[-2][6]) if len(data) > 1 and data[-2][6] else 0
                amount_doubled = False
                if prev_amount > 0 and amount_val > prev_amount * 2:
                    amount_doubled = True
                result.append({
                    'code': code.replace('sh.', '').replace('sz.', ''),
                    'name': name,
                    'price': round(current, 2),
                    'change': round(change, 2),
                    'turnover': round(turnover, 2),
                    'bias_5d': round(bias_5d, 2),
                    'limit_up_30d': limit_up_30d,
                    'amount_doubled': amount_doubled
                })
        except Exception as e:
            continue
    return pd.DataFrame(result)


def parse_conditions(text):
    """解析选股条件"""
    c = {'filters': {}, 'limit': 100, 'exclude_st': True}
    text_lower = text.lower()
    desc = []
    if 'st' not in text or '剔除' in text or '排除' in text:
        c['exclude_st'] = True
        desc.append('剔除ST')
    m = re.search(r'市值.*?(\d+)', text)
    if m:
        c['filters']['min_market_cap'] = float(m.group(1)) * 1e8
        desc.append('市值>=' + m.group(1) + '亿')
    if '成交额翻倍' in text or ('成交额' in text and '倍' in text):
        c['filters']['amount_doubled'] = True
        desc.append('成交额翻倍')
    if '30天涨停' in text or '30日涨停' in text or '涨停' in text:
        c['filters']['limit_up_30d'] = True
        desc.append('30天涨停')
    m = re.search(r'5日乖离率.*?>?\s*(\d+)', text)
    if m:
        c['filters']['min_bias_5d'] = float(m.group(1))
        desc.append('5日乖离率>' + m.group(1) + '%')
    m = re.search(r'涨幅.*?>?\s*(\d+)', text)
    if m:
        c['filters']['min_change'] = float(m.group(1))
        desc.append('涨幅>' + m.group(1) + '%')
    if not desc:
        desc.append('默认条件')
    c['description'] = '，'.join(desc)
    return c


def select_stocks(conditions):
    """选股"""
    print('获取股票列表...')
    stocks_df = get_all_stocks()
    codes = list(zip(stocks_df['code'].tolist()[:200], stocks_df['name'].tolist()[:200]))
    print('获取数据...')
    df = get_stock_data(codes)
    print('处理' + str(len(df)) + '只')
    if df.empty:
        return []
    if conditions.get('exclude_st'):
        df = df[~df['name'].str.contains('ST', na=False)]
    f = conditions.get('filters', {})
    if f.get('min_market_cap'):
        df = df[df['price'] * 100000000 >= f['min_market_cap']]
    if f.get('min_change'):
        df = df[df['change'] >= f['min_change']]
    if f.get('amount_doubled'):
        df = df[df['amount_doubled'] == True]
    if f.get('limit_up_30d'):
        df = df[df['limit_up_30d'] == True]
    if f.get('min_bias_5d'):
        df = df[df['bias_5d'] >= f['min_bias_5d']]
    df = df.sort_values('change', ascending=False)
    return df.head(conditions.get('limit', 100)).to_dict('records')


HTML_TEMPLATE = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>智能量化选股系统 | AI Trading</title>
    <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
    <style>
        :root { --bg-primary: #0a0e17; --bg-secondary: #111827; --bg-card: #1a2332; --accent-cyan: #00f5d4; --accent-purple: #7b2cbf; --accent-blue: #4361ee; --accent-gold: #ffd700; --text-primary: #ffffff; --text-secondary: #94a3b8; --success: #10b981; --danger: #ef4444; --border: rgba(255,255,255,0.08); }
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Noto Sans SC', sans-serif; background: var(--bg-primary); color: var(--text-primary); min-height: 100vh; overflow-x: hidden; }
        .bg-animation { position: fixed; top: 0; left: 0; width: 100%; height: 100%; z-index: -1; background: radial-gradient(ellipse at 20% 20%, rgba(67, 97, 238, 0.15) 0%, transparent 50%), radial-gradient(ellipse at 80% 80%, rgba(123, 44, 191, 0.15) 0%, transparent 50%), radial-gradient(ellipse at 50% 50%, rgba(0, 245, 212, 0.05) 0%, transparent 70%); }
        .bg-animation::before { content: ''; position: absolute; top: 0; left: 0; right: 0; bottom: 0; background-image: linear-gradient(rgba(255,255,255,0.02) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.02) 1px, transparent 1px); background-size: 50px 50px; animation: gridMove 20s linear infinite; }
        @keyframes gridMove { 0% { transform: translate(0, 0); } 100% { transform: translate(50px, 50px); } }
        .container { max-width: 1200px; margin: 0 auto; padding: 40px 20px; }
        header { text-align: center; margin-bottom: 50px; animation: fadeInDown 0.8s ease; }
        @keyframes fadeInDown { from { opacity: 0; transform: translateY(-30px); } to { opacity: 1; transform: translateY(0); } }
        .logo { display: inline-flex; align-items: center; gap: 15px; margin-bottom: 15px; }
        .logo-icon { width: 60px; height: 60px; background: linear-gradient(135deg, var(--accent-cyan), var(--accent-purple)); border-radius: 16px; display: flex; align-items: center; justify-content: center; font-size: 28px; box-shadow: 0 10px 40px rgba(0, 245, 212, 0.3); }
        h1 { font-size: 2.5rem; font-weight: 700; background: linear-gradient(90deg, var(--accent-cyan), var(--accent-purple), var(--accent-blue)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; letter-spacing: 2px; }
        .subtitle { color: var(--text-secondary); font-size: 1rem; margin-top: 10px; letter-spacing: 3px; text-transform: uppercase; }
        .main-card { background: linear-gradient(145deg, var(--bg-card), var(--bg-secondary)); border: 1px solid var(--border); border-radius: 24px; padding: 40px; margin-bottom: 30px; box-shadow: 0 25px 80px rgba(0,0,0,0.4); animation: fadeInUp 0.8s ease 0.2s both; }
        @keyframes fadeInUp { from { opacity: 0; transform: translateY(30px); } to { opacity: 1; transform: translateY(0); } }
        .input-group { position: relative; margin-bottom: 20px; }
        .input-label { display: block; color: var(--text-secondary); font-size: 0.875rem; margin-bottom: 12px; font-weight: 500; }
        textarea { width: 100%; padding: 20px; background: var(--bg-primary); border: 2px solid var(--border); border-radius: 16px; color: var(--text-primary); font-size: 1.1rem; font-family: inherit; resize: none; transition: all 0.3s ease; }
        textarea:focus { outline: none; border-color: var(--accent-cyan); box-shadow: 0 0 30px rgba(0, 245, 212, 0.2); }
        textarea::placeholder { color: var(--text-secondary); opacity: 0.6; }
        .btn-group { display: flex; gap: 15px; flex-wrap: wrap; }
        .btn { padding: 16px 40px; border: none; border-radius: 12px; font-size: 1rem; font-weight: 600; cursor: pointer; transition: all 0.3s ease; display: inline-flex; align-items: center; gap: 10px; }
        .btn-primary { background: linear-gradient(135deg, var(--accent-cyan), var(--accent-blue)); color: var(--bg-primary); box-shadow: 0 10px 30px rgba(0, 245, 212, 0.3); }
        .btn-primary:hover { transform: translateY(-3px); box-shadow: 0 15px 40px rgba(0, 245, 212, 0.4); }
        .btn-secondary { background: var(--bg-card); color: var(--text-primary); border: 1px solid var(--border); }
        .btn-secondary:hover { background: var(--bg-secondary); border-color: var(--accent-cyan); }
        .quick-filters { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 20px; }
        .filter-tag { padding: 8px 16px; background: rgba(0, 245, 212, 0.1); border: 1px solid rgba(0, 245, 212, 0.3); border-radius: 20px; color: var(--accent-cyan); font-size: 0.85rem; cursor: pointer; transition: all 0.3s ease; }
        .filter-tag:hover { background: rgba(0, 245, 212, 0.2); transform: scale(1.05); }
        .results-section { display: none; animation: fadeInUp 0.5s ease; }
        .results-section.active { display: block; }
        .results-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 25px; }
        .results-count { font-size: 1.2rem; color: var(--text-secondary); }
        .results-count span { color: var(--accent-cyan); font-weight: 700; font-size: 1.5rem; }
        .data-table { width: 100%; border-collapse: separate; border-spacing: 0 10px; }
        .data-table th { text-align: left; padding: 15px 20px; color: var(--text-secondary); font-weight: 500; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 1px; border-bottom: 1px solid var(--border); }
        .data-table td { padding: 20px; background: var(--bg-card); border-top: 1px solid var(--border); border-bottom: 1px solid var(--border); }
        .data-table tr td:first-child { border-left: 1px solid var(--border); border-top-left-radius: 12px; border-bottom-left-radius: 12px; }
        .data-table tr td:last-child { border-right: 1px solid var(--border); border-top-right-radius: 12px; border-bottom-right-radius: 12px; }
        .data-table tr:hover td { background: rgba(0, 245, 212, 0.05); }
        .stock-code { font-family: 'JetBrains Mono', monospace; color: var(--accent-cyan); font-weight: 600; }
        .stock-name { font-weight: 500; }
        .price { font-family: 'JetBrains Mono', monospace; font-size: 1.1rem; }
        .change-positive { color: var(--success); font-weight: 600; }
        .change-negative { color: var(--danger); font-weight: 600; }
        .tag { display: inline-block; padding: 4px 10px; border-radius: 6px; font-size: 0.75rem; font-weight: 600; margin-right: 5px; }
        .tag-limitup { background: rgba(255, 215, 0, 0.2); color: var(--accent-gold); }
        .tag-volume { background: rgba(0, 245, 212, 0.2); color: var(--accent-cyan); }
        .status-bar { display: flex; justify-content: space-between; align-items: center; padding: 15px 25px; background: var(--bg-card); border-radius: 12px; margin-bottom: 20px; font-size: 0.9rem; }
        .status-item { display: flex; align-items: center; gap: 8px; color: var(--text-secondary); }
        .status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--success); animation: pulse 2s infinite; }
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.5; } }
        .loading { display: none; text-align: center; padding: 60px; }
        .loading.active { display: block; }
        .spinner { width: 60px; height: 60px; border: 4px solid var(--border); border-top-color: var(--accent-cyan); border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 20px; }
        @keyframes spin { to { transform: rotate(360deg); } }
        @media (max-width: 768px) { h1 { font-size: 1.8rem; } .main-card { padding: 25px; } .btn { padding: 12px 24px; } .data-table { display: block; overflow-x: auto; } }
        footer { text-align: center; padding: 40px 20px; color: var(--text-secondary); font-size: 0.85rem; }
    </style>
</head>
<body>
    <div class="bg-animation"></div>
    <div class="container">
        <header>
            <div class="logo">
                <div class="logo-icon">📈</div>
                <h1>智能量化选股系统</h1>
            </div>
            <p class="subtitle">AI Powered Stock Selection</p>
        </header>
        <div class="main-card">
            <div class="input-group">
                <label class="input-label">输入选股条件（自然语言）</label>
                <textarea id="queryInput" rows="3" placeholder="例如：剔除ST股、30天涨停、成交额翻倍、5日乖离率>1%"></textarea>
            </div>
            <div class="btn-group">
                <button class="btn btn-primary" onclick="runSelection()"><span>🚀</span> 开始选股</button>
                <button class="btn btn-secondary" onclick="clearInput()"><span>🔄</span> 清空</button>
            </div>
            <div class="quick-filters">
                <span class="filter-tag" onclick="addFilter('剔除ST股')">剔除ST股</span>
                <span class="filter-tag" onclick="addFilter('30天涨停')">30天涨停</span>
                <span class="filter-tag" onclick="addFilter('成交额翻倍')">成交额翻倍</span>
                <span class="filter-tag" onclick="addFilter('5日乖离率>1%')">5日乖离率>1%</span>
                <span class="filter-tag" onclick="addFilter('涨幅>5%')">涨幅>5%</span>
            </div>
        </div>
        <div class="status-bar">
            <div class="status-item"><div class="status-dot"></div><span>数据源: Baostock</span></div>
            <div class="status-item"><span>版本: v2.0</span></div>
            <div class="status-item"><span id="updateTime">最后更新: --:--:--</span></div>
        </div>
        <div class="loading" id="loading">
            <div class="spinner"></div>
            <p>正在智能分析中...</p>
        </div>
        <div class="results-section" id="results">
            <div class="results-header">
                <div class="results-count">选出 <span id="stockCount">0</span> 只股票</div>
            </div>
            <table class="data-table">
                <thead>
                    <tr><th>代码</th><th>名称</th><th>价格</th><th>涨幅</th><th>5日乖离率</th><th>标签</th></tr>
                </thead>
                <tbody id="resultsBody"></tbody>
            </table>
        </div>
        <footer><p>© 2026 智能选股系统 | Powered by AI</p></footer>
    </div>
    <script>
        let currentStocks = [];
        function addFilter(text) { const input = document.getElementById('queryInput'); if (input.value) { input.value += '、' + text; } else { input.value = text; } }
        function clearInput() { document.getElementById('queryInput').value = ''; }
        async function runSelection() {
            const query = document.getElementById('queryInput').value.trim();
            if (!query) { alert('请输入选股条件'); return; }
            document.getElementById('loading').classList.add('active');
            document.getElementById('results').classList.remove('active');
            try {
                const response = await fetch('/api?text=' + encodeURIComponent(query));
                const data = await response.json();
                if (data.code === 0 && data.data && data.data.stocks) { currentStocks = data.data.stocks; displayResults(currentStocks); } else { displayResults([]); }
            } catch (error) { console.error('Error:', error); alert('请求失败，请重试'); } finally { document.getElementById('loading').classList.remove('active'); }
        }
        function displayResults(stocks) {
            const count = stocks.length;
            document.getElementById('stockCount').textContent = count;
            document.getElementById('results').classList.add('active');
            document.getElementById('updateTime').textContent = '最后更新: ' + new Date().toLocaleTimeString();
            const tbody = document.getElementById('resultsBody');
            if (count === 0) { tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:40px;color:var(--text-secondary)">暂无符合条件的股票</td></tr>'; return; }
            tbody.innerHTML = stocks.map(stock => {
                const changeClass = stock.change >= 0 ? 'change-positive' : 'change-negative';
                const changePrefix = stock.change >= 0 ? '+' : '';
                let tags = '';
                if (stock.limit_up_30d) tags += '<span class="tag tag-limitup">涨停</span>';
                if (stock.amount_doubled) tags += '<span class="tag tag-volume">放量</span>';
                return '<tr><td class="stock-code">' + stock.code + '</td><td class="stock-name">' + stock.name + '</td><td class="price">' + stock.price.toFixed(2) + '</td><td class="' + changeClass + '">' + changePrefix + stock.change.toFixed(2) + '%</td><td>' + stock.bias_5d.toFixed(2) + '%</td><td>' + tags + '</td></tr>';
            }).join('');
        }
        document.getElementById('queryInput').addEventListener('keypress', function(e) { if (e.key === 'Enter' && e.ctrlKey) { runSelection(); } });
    </script>
</body>
</html>'''


@app.get("/")
async def home():
    return HTMLResponse(HTML_TEMPLATE)


@app.get("/index")
async def index():
    return HTMLResponse(HTML_TEMPLATE)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api")
async def api(text: str):
    try:
        c = parse_conditions(text)
        stocks = select_stocks(c)
        return {'code': 0, 'data': {'text': text, 'parsed_text': c['description'], 'stocks': stocks}}
    except Exception as e:
        return {'code': -1, 'message': str(e)}


import os

if __name__ == "__main__":
    print("=" * 40)
    print("智能选股平台")
    print("http://localhost:8001")
    print("=" * 40)
    port = int(os.environ.get("PORT", 8001))
    uvicorn.run(app, host="0.0.0.0", port=port)
