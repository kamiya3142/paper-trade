import json, pathlib, datetime as dt, html
import yfinance as yf
import pandas as pd
P=pathlib.Path('state.json'); strategies=['トレンド追従','急落反発','出来高急増','高値突破','RSI逆張り']; symbols=['7203.T','6758.T','8306.T','9432.T','9984.T','AAPL','MSFT','NVDA','AMD','TSLA']; state=json.loads(P.read_text()) if P.exists() else {'accounts':{s:{'cash':100000,'trades':[],'positions':{}} for s in strategies},'seen':{},'errors':[]}; state['errors']=[]
def fetch(s):
 d=yf.Ticker(s).history(period='5d',interval='5m',auto_adjust=False); return d.dropna(subset=['Close'])
try:
 fx=float(yf.Ticker('JPY=X').history(period='5d')['Close'].dropna().iloc[-1])
except Exception: fx=None
for sym in symbols:
 try:
  d=fetch(sym); jp=sym.endswith('.T'); rate=1 if jp else fx
  if not rate or len(d)<25: raise ValueError('データ不足または為替取得失敗')
  c=d.Close; v=d.Volume; delta=c.diff(); rsi=100-100/(1+delta.clip(lower=0).rolling(14).mean()/(-delta.clip(upper=0)).rolling(14).mean().replace(0,1e-10)); signals=[(c.rolling(5).mean()>c.rolling(20).mean()) & (c>c.shift()),(c.shift()/c.shift(4)<.98)&(c>c.shift()),(v>2*v.shift().rolling(20).mean())&(c>c.shift()),c>d.High.shift().rolling(20).max(),(rsi.shift()<30)&(rsi>30)]
  # First run starts at latest completed bar, never backfills earlier trades.
  now=pd.Timestamp.now(tz='UTC'); valid=[i for i,t in enumerate(d.index) if t.tz_convert('UTC')+pd.Timedelta(minutes=5)<=now]; last=state['seen'].get(sym); idx=[i for i in valid if i>=24 and (d.index[i].isoformat()>last if last else i==valid[-1])]
  for i in idx:
   t=d.index[i]; local=t.tz_convert('Asia/Tokyo' if jp else 'America/New_York'); close=local.hour*60+local.minute; cutoff=925 if jp else 955; price=float(c.iloc[i])*rate
   for s,signal in zip(strategies,signals):
    a=state['accounts'][s]; pos=a['positions'].get(sym); fee=.001
    if pos:
     pos['mark']=price
     if price>=pos['price']*1.02 or price<=pos['price']*.99 or close>=cutoff or local.date().isoformat()!=pos['day']:
      proceeds=price*pos['qty']*(1-fee); a['cash']+=proceeds; a['trades'].append({'symbol':sym,'time':t.isoformat(),'pnl':round(proceeds-pos['cost'],2)}); del a['positions'][sym]
    elif close<cutoff-15 and bool(signal.iloc[i-1]) and d.index[i-1].date()==t.date():
     # prior bar signal, current bar close fill; whole shares, JP board lots
     lot=100 if jp else 1; qty=int(min(a['cash'],50000)/(price*(1+fee))/lot)*lot
     if qty:
      cost=price*qty*(1+fee); a['cash']-=cost; a['positions'][sym]={'price':price,'qty':qty,'cost':cost,'mark':price,'day':local.date().isoformat()}
   state['seen'][sym]=t.isoformat()
 except Exception as e: state['errors'].append(f'{sym}: {e}')
P.write_text(json.dumps(state,ensure_ascii=False,indent=2)); pathlib.Path('docs').mkdir(exist_ok=True)
rows=''; history=''
for s,a in state['accounts'].items():
 equity=a['cash']+sum(p['mark']*p['qty'] for p in a['positions'].values()); tr=a['trades']; win=sum(x['pnl']>0 for x in tr); rows+=f'<tr><td>{s}</td><td>{equity:,.0f}円</td><td>{equity-100000:+,.0f}円</td><td>{len(tr)}</td><td>{win/len(tr):.0%}</td></tr>' if tr else f'<tr><td>{s}</td><td>{equity:,.0f}円</td><td>{equity-100000:+,.0f}円</td><td>0</td><td>—</td></tr>'
 for x in tr[-20:][::-1]: history+=f'<li>{s} {html.escape(x["symbol"])} {html.escape(x["time"])} {x["pnl"]:+,.0f}円</li>'
pathlib.Path('docs/index.html').write_text(f'''<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{{font:15px system-ui;margin:18px;background:#f5f7fa;color:#17243a}}table{{width:100%;border-collapse:collapse;background:white}}td,th{{padding:9px 4px;border-bottom:1px solid #ddd;text-align:right}}td:first-child,th:first-child{{text-align:left}}small{{color:#526174}}</style><h1>ペーパートレード</h1><p>更新 UTC {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M}</p><small>各戦略10万円・仮想取引のみ・未実現損益込み</small><table><tr><th>戦略</th><th>資産</th><th>損益</th><th>回数</th><th>勝率</th></tr>{rows}</table><h2>決済履歴</h2><ul>{history or 'まだ取引なし'}</ul><h2>取得エラー</h2><p>{html.escape(' / '.join(state['errors']) or 'なし')}</p></html>''',encoding='utf-8')
