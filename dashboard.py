from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from quant_engine.pricing import svi
R=ROOT/'results'; L=R/'live'
st.set_page_config(page_title='Crypto Research Lab',page_icon='📊',layout='wide')
st.title('Crypto derivatives research')
st.caption('Read-only research • historical bar proxies and simulated forward scans • no real money orders')
def js(p): return json.loads(p.read_text()) if p.exists() else {}
def csv(p): return pd.read_csv(p) if p.exists() else pd.DataFrame()
summary=js(R/'summary.json'); live=js(L/'latest.json'); paper=js(L/'paper_state.json')
tab1,tab2,tab3,tab4=st.tabs(['Carry backtest','Binary pricing','Paper monitoring','Data & audit'])
with tab1:
    if summary:
        m=summary['holdout']; cols=st.columns(4)
        cols[0].metric('2025 net return',f"{m['total_return']:.2%}")
        cols[1].metric('Raw Sharpe (zero hurdle)',f"{m['sharpe']:.2f}")
        cols[2].metric('Max drawdown',f"{m['max_drawdown']:.2%}")
        cols[3].metric('Round trips',m['trades'])
        st.warning('Bar-open fill proxy; raw Sharpe excludes financing, opportunity cost and exchange tail risk. Not evidence of an executable arbitrage.')
    d=csv(R/'holdout_daily.csv')
    if not d.empty:
        a,b=st.columns(2)
        a.plotly_chart(px.line(d,x='timestamp',y=['equity','spot_benchmark'],title='2025 portfolio equity & passive spot'),use_container_width=True)
        b.plotly_chart(px.area(d,x='timestamp',y='drawdown',title='Historical drawdown'),use_container_width=True)
        st.plotly_chart(px.line(d,x='timestamp',y='rolling_30d_sharpe',title='30-day rolling annualized raw Sharpe'),use_container_width=True)
    s=csv(R/'stress.csv')
    if not s.empty:
        st.plotly_chart(px.bar(s,x='case',y='total_return',title='Frozen-rule cost stress'),use_container_width=True)
    extra=js(R/'second_holdout.json')
    if extra: st.subheader('2026 second holdout'); st.json(extra['metrics'])
    for title,file in [('Strategy trials','strategy_comparison.csv'),('Regimes','regimes.csv'),('Trade ledger','holdout_trades.csv')]:
        st.subheader(title); st.dataframe(csv(R/file),use_container_width=True)
with tab2:
    st.caption('Only diagnostics: risk-neutral and physical probabilities differ; settlement reference and expiry are not equivalent.')
    st.write('Last snapshot:',live.get('finished_at','Not collected'))
    st.json(live.get('counts',{}))
    if live.get('errors'): st.warning(str(live['errors']))
    d=pd.DataFrame(live.get('model_discrepancies',[]))
    if not d.empty:
        asset=st.selectbox('Asset',sorted(d.asset.unique()))
        x=d[d.asset==asset]
        st.plotly_chart(px.scatter(x,x='ask',y='fair_rn',color='side',hover_data=['ticker','expiry_gap_hours','strike'],title='Market ask vs risk-neutral probability'),use_container_width=True)
        st.plotly_chart(px.scatter(x,x='strike',y='net_model_discrepancy',color='side',hover_data=['ticker','uncertainty'],title='Conservative model discrepancy, not realized edge'),use_container_width=True)
        st.dataframe(x.sort_values('net_model_discrepancy',ascending=False),use_container_width=True)
    diags=[x for x in live.get('smile_diagnostics',[]) if x.get('status')=='fit']
    if diags:
        fig=go.Figure()
        for m in diags:
            k=np.linspace(m['strike_min'],m['strike_max'],60)
            vol=np.sqrt(svi(np.log(k/m['forward']),m['svi'])/m['T'])
            fig.add_trace(go.Scatter(x=np.log(k/m['forward']),y=vol,mode='lines',name=f"{m['asset']} {m['expiry'][:10]}"))
        fig.update_layout(title='SVI expiry slices (checked on strike range)',xaxis_title='Log moneyness',yaxis_title='Implied volatility')
        st.plotly_chart(fig,use_container_width=True)
    st.subheader('Depth-qualified nested threshold pairs')
    pairs=pd.DataFrame(live.get('verified_pairs',[]))
    if pairs.empty: st.info('No depth-qualified candidate in this scan.')
    else: st.dataframe(pairs,use_container_width=True)
    st.subheader('Historical quote diagnostic'); st.json(js(R/'binary_history_summary.json'))
with tab3:
    st.caption('Simulated paper portfolio; no execution guarantees. Refresh via rerun while collector runs separately.')
    st.button('Refresh view')
    if paper:
        c=st.columns(3); c[0].metric('Cash',f"${paper['cash']:,.2f}"); c[1].metric('Open pairs',len(paper['positions'])); c[2].metric('Completed pairs',len(paper['closed']))
        st.write('Start:',paper['started_at'],'Last:',paper.get('updated_at'),'Scans:',paper['scans'])
        st.dataframe(pd.DataFrame(paper['positions'])); st.dataframe(pd.DataFrame(paper['closed']))
    else: st.info('Run paper collector to create state.')
    st.subheader('Carry quote paper ledger')
    st.json(js(L/'carry_state.json'))
with tab4:
    st.write('Actual archive data and ledger quality flags')
    st.json(js(R/'margin_audit.json'))
    st.json(summary.get('bootstrap',{}))
    st.json(summary.get('limitations',[]))
    manifest=ROOT/'data'/'normalized'/'manifest.json'
    if manifest.exists(): st.dataframe(pd.DataFrame(json.loads(manifest.read_text())),use_container_width=True)
    st.caption('No full historical L2 book data; historical binary quote candle outputs are not simulated fills.')
