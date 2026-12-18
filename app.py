import time
import os, duckdb
import streamlit as st
import plotly.express as px
from dotenv import load_dotenv
from alerts import check_and_alert, check_book_alerts
load_dotenv()
BUCKET = os.getenv("AWS_BUCKET", "meu-bucket-portfolio")
REGION = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
FLAG_FILE = "force_error.txt"
st.set_page_config(page_title="Monitor de Agentes Scalable", layout="wide")
st.title("Monitor de Agentes - Escalonável")

col_a, col_b, col_c = st.columns([1.2, 1.2, 4])
with col_a:
    if st.button("Atualizar agora", width="stretch"):
        st.cache_data.clear()
        st.rerun()
with col_b:
    auto_sec = st.selectbox("Auto-refresh", [0, 30, 60, 120], index=2, format_func=lambda s: "Manual" if s == 0 else f"{s}s")
if auto_sec > 0:
    st.markdown(f"<script>setTimeout(()=>{{if(!document.querySelector(':hover'))window.location.reload();}},{auto_sec*1000});</script>", unsafe_allow_html=True)
st.caption("Agente REAL Banking77 + Parquet no S3 + DuckDB + Langfuse + Alerta + Drift 384 | Dados do agente reais, pipeline real")
c1, c2, _ = st.columns([1, 1, 3])
with c1:
    if st.button("FORCAR ERRO", type="primary"):
        open(FLAG_FILE, "w").write("1")
        st.rerun()
with c2:
    if st.button("VOLTAR AO NORMAL"):
        if os.path.exists(FLAG_FILE):
            os.remove(FLAG_FILE)
        st.rerun()
if os.path.exists(FLAG_FILE):
    st.error("MODO DEMO ATIVO: gerador forcando erros")
def get_con():
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute(f"SET s3_region='{REGION}';")
    key_id = os.getenv("AWS_ACCESS_KEY_ID")
    secret = os.getenv("AWS_SECRET_ACCESS_KEY")
    if key_id and secret:
        con.execute(f"SET s3_access_key_id='{key_id}'; SET s3_secret_access_key='{secret}';")
    return con
@st.cache_data(ttl=8)
def load_metrics():
    con = get_con()
    try:
        base = f"read_parquet('s3://{BUCKET}/logs/*/*/*/*/*.parquet')"
        q = f"SELECT COUNT(*) as total, AVG(latency) as avg_latency, QUANTILE_CONT(latency, 0.95) as p95, SUM(cost) as total_cost, SUM(CASE WHEN status='error' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as error_rate FROM {base}"
        kpi = con.execute(q).df().iloc[0]
        by_tool = con.execute(f"SELECT tool, COUNT(*) as total, AVG(latency) as avg_latency, SUM(CASE WHEN status='error' THEN 1 ELSE 0 END)*100.0/COUNT(*) as error_rate FROM {base} GROUP BY tool ORDER BY total DESC").df()
        by_agent = con.execute(f"SELECT agent, SUM(cost) as cost, COUNT(*) as total FROM {base} GROUP BY agent").df()
        recent = con.execute(f"SELECT timestamp, trace_id, langfuse_trace_id, agent, tool, latency, status, error, query_text, true_label, predicted_label, confidence, session_id, is_critical_tool, hallucination, retry_count FROM {base} ORDER BY COALESCE(TRY_CAST(timestamp AS TIMESTAMPTZ), TRY_CAST(timestamp AS TIMESTAMP)) DESC LIMIT 100").df()
        return kpi, by_tool, by_agent, recent
    except Exception as e:
        st.warning(f"Sem dados ainda. Erro: {e}")
        return None, None, None, None

def _fmt_bar(df_sub, x_col, y_col, title, unit, prefix="", color="#38bdf8", width=0.32, hline=None, hline_label=None):
    import plotly.graph_objects as go
    if df_sub is None or len(df_sub) == 0:
        return go.Figure()
    x_vals = df_sub[x_col].astype(str).tolist()
    y_vals = df_sub[y_col].astype(float).tolist()
    max_y = max(y_vals + ([hline] if hline is not None else []))
    fig = go.Figure(
        go.Bar(
            x=x_vals,
            y=y_vals,
            width=width,
            marker=dict(color=color, line=dict(color="#bae6fd", width=1)),
            text=[f"{prefix}{v:.2f}{unit}" if unit == "%" else f"{prefix}{v:.2f} {unit}".strip() for v in y_vals],
            textposition="outside",
            hovertemplate=f"<b>%{{x}}</b><br>{title}: {prefix}%{{y:.2f}}{unit if unit == '%' else (' ' + unit if unit else '')}<extra></extra>",
        )
    )
    if hline is not None:
        fig.add_hline(y=hline, line_dash="dash", line_color="red", annotation_text=hline_label or f"Limite {hline}")
    fig.update_layout(
        template="plotly_dark",
        height=340,
        margin=dict(l=64, r=24, t=48, b=48),
        paper_bgcolor="#11141a",
        plot_bgcolor="#161b22",
        bargap=0.65,
        xaxis=dict(
            title=x_col,
            type="category",
            showgrid=False,
            range=[-0.8, len(x_vals) - 0.2] if len(x_vals) == 1 else None,
        ),
        yaxis=dict(
            title=f"{title} ({unit})" if unit else title,
            range=[0, max_y * 1.25 if max_y > 0 else 1],
            tickprefix=prefix,
            ticksuffix=unit if unit == "%" else (f" {unit}" if (unit and not prefix) else ""),
            gridcolor="rgba(255,255,255,0.08)",
        ),
        font=dict(size=12, color="#e6edf3"),
    )
    return fig


def _pt_df(df):
    if df is None or getattr(df, "empty", True):
        return df
    mapa = {
        "agent": "agente", "tool": "ferramenta", "latency": "latencia_s",
        "avg_latency": "latencia_media_s", "latencia_media": "latencia_media_s",
        "cost": "custo_usd", "total_cost": "custo_total_usd", "tokens": "tokens",
        "status": "status", "workflow": "fluxo", "prompt_version": "versao_prompt",
        "step_type": "tipo_etapa", "fallback": "contingencia",
        "fallback_pct": "contingencia_pct", "success_rate": "taxa_sucesso_pct",
        "hallucination": "alucinacao", "hall_pct": "alucinacao_pct",
        "retry_count": "tentativas", "max_retry": "max_tentativas",
        "session_id": "id_sessao", "true_label": "rotulo_real",
        "predicted_label": "rotulo_previsto", "confidence": "confianca",
        "avg_conf": "confianca_media", "drift_similarity": "similaridade_desvio",
        "timestamp": "data_hora",
    }
    return df.rename(columns={k: v for k, v in mapa.items() if k in df.columns})

kpi, by_tool, by_agent, recent = load_metrics()
if kpi is not None:
    error_rate = float(kpi["error_rate"] or 0)
    p95 = float(kpi["p95"] or 0)
    total_cost = float(kpi["total_cost"] or 0)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Eventos", int(kpi["total"]))
    m2.metric("Taxa de erro", f"{error_rate:.1f}%")
    m3.metric("Latencia p95", f"{p95:.2f}s")
    m4.metric("Custo total", f"${total_cost:.2f}")
    if error_rate > 10:
        st.error(f"Taxa de erro alta: {error_rate:.1f}%")
        check_and_alert(error_rate, p95, total_cost)
    if p95 > 10:
        st.warning(f"p95 alto: {p95:.2f}s")
    if recent is not None:
        check_book_alerts(recent)
    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(_fmt_bar(by_tool, "tool", "avg_latency", "Latência média", "s", color="#38bdf8", width=0.28), width="stretch", config={"displayModeBar": False})
    with col2:
        st.plotly_chart(_fmt_bar(by_agent, "agent", "cost", "Custo", "USD", prefix="$", color="#34d399", width=0.14), width="stretch", config={"displayModeBar": False})
    st.subheader("Erro por ferramenta")
    st.dataframe(_pt_df(by_tool), width="stretch")
    st.subheader("5 Métricas — Construindo Aplicações com Agentes de IA: Projeto e Implementação de Sistemas Multiagentes, de Michael Albada")
    try:
        con2 = get_con()
        base = f"read_parquet('s3://{BUCKET}/logs/*/*/*/*/*.parquet')"
        st.write("**1. Uso de tokens por agente por hora**")
        st.dataframe(_pt_df(con2.execute(f"SELECT date_trunc('hour', COALESCE(TRY_CAST(timestamp AS TIMESTAMPTZ), TRY_CAST(timestamp AS TIMESTAMP))) as hora, agent, SUM(tokens) as tokens FROM {base} GROUP BY 1,2 ORDER BY 1 DESC LIMIT 20").df()), width="stretch")
        st.write("**2. Latência p95 por ferramenta + planejamento**")
        st.dataframe(_pt_df(con2.execute(f"SELECT tool, step_type, QUANTILE_CONT(latency, 0.95) as p95 FROM {base} GROUP BY 1,2").df()), width="stretch")
        st.write("**3. Taxa de sucesso por fluxo / versão de prompt**")
        st.dataframe(_pt_df(con2.execute(f"SELECT workflow, prompt_version, SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END)*100.0/COUNT(*) as success_rate FROM {base} GROUP BY 1,2").df()), width="stretch")
        st.write("**4. Fallback frequency por tool**")
        st.dataframe(_pt_df(con2.execute(f"SELECT tool, AVG(CASE WHEN fallback THEN 1 ELSE 0 END)*100 as fallback_pct FROM {base} GROUP BY 1").df()), width="stretch")
        st.write("**5. Acurácia REAL - previsto vs real (Banking77)**")
        st.dataframe(_pt_df(con2.execute(f"SELECT true_label, predicted_label, COUNT(*) as n, AVG(confidence) as avg_conf FROM {base} GROUP BY 1,2 ORDER BY n DESC LIMIT 20").df()), width="stretch")
    except Exception as e:
        st.warning(f"Sem dados novos ainda: {e}")
    st.subheader("Alertas — Construindo Aplicações com Agentes de IA: Projeto e Implementação de Sistemas Multiagentes, de Michael Albada (em gráfico)")
    try:
        con3 = get_con()
        base3 = f"read_parquet('s3://{BUCKET}/logs/*/*/*/*/*.parquet')"
        df_crit = con3.execute(f"SELECT date_trunc('hour', COALESCE(TRY_CAST(timestamp AS TIMESTAMPTZ), TRY_CAST(timestamp AS TIMESTAMP))) as hora, AVG(latency) as lat_media FROM {base3} WHERE is_critical_tool = true GROUP BY 1 ORDER BY 1").df()
        if len(df_crit) > 0:
            st.write("**1. Ferramenta crítica - latência média por hora**")
            fig_c = px.line(df_crit, x="hora", y="lat_media", markers=True, title="Latência da ferramenta crítica (s)")
            fig_c.update_layout(template="plotly_dark", yaxis_title="lat_media (s)", yaxis_ticksuffix=" s")
            st.plotly_chart(fig_c, width="stretch", config={"displayModeBar": False})
        df_hall = con3.execute(f"SELECT date_trunc('hour', COALESCE(TRY_CAST(timestamp AS TIMESTAMPTZ), TRY_CAST(timestamp AS TIMESTAMP))) as hora, AVG(CASE WHEN hallucination THEN 1 ELSE 0 END)*100 as hall_pct FROM {base3} GROUP BY 1 ORDER BY 1").df()
        if len(df_hall) > 0:
            st.write("**2. Hallucination % - limite 5%**")
            fig_h = _fmt_bar(df_hall, "hora", "hall_pct", "Hallucination", "%", color="#f59e0b", width=0.28, hline=5, hline_label="Limite 5%")
            st.plotly_chart(fig_h, width="stretch", config={"displayModeBar": False})
        df_retry = con3.execute(f"SELECT session_id, MAX(retry_count) as max_retry FROM {base3} GROUP BY 1 ORDER BY max_retry DESC LIMIT 10").df()
        if len(df_retry) > 0:
            st.write("**3. Retry loop por sessao - limite 3**")
            fig_r = _fmt_bar(df_retry, "session_id", "max_retry", "Max retry", "retries", color="#a78bfa", width=0.35, hline=3, hline_label="Limite 3")
            st.plotly_chart(fig_r, width="stretch", config={"displayModeBar": False})
    except Exception as e:
        st.warning(f"Sem dados novos ainda para os gráficos: {e}")
    st.subheader("Drift real - 384 dims (SentenceTransformers local)")
    try:
        con_d = get_con()
        df_drift = con_d.execute(f"SELECT * FROM read_json_auto('s3://{BUCKET}/drift/*.json') ORDER BY COALESCE(TRY_CAST(timestamp AS TIMESTAMPTZ), TRY_CAST(timestamp AS TIMESTAMP))").df()
        if len(df_drift) > 0:
            fig_d = px.line(df_drift, x="timestamp", y="drift_similarity", markers=True, title="Similaridade vs referência (1.0 = igual, <0.85 = desvio)")
            fig_d.update_layout(template="plotly_dark", yaxis_title="similaridade (0-1)", yaxis_range=[0, 1.05])
            st.plotly_chart(fig_d, width="stretch", config={"displayModeBar": False})
            if df_drift.iloc[-1]["drift_similarity"] < 0.85:
                st.error(f"DESVIO DETECTADO: similaridade {df_drift.iloc[-1]['drift_similarity']:.3f}")
            else:
                st.success(f"Sem drift: {df_drift.iloc[-1]['drift_similarity']:.3f}")
            st.dataframe(_pt_df(df_drift.tail(10)), width="stretch")
    except Exception as e:
        st.info(f"Sem drift ainda - worker calcula 1x por hora: {e}")
    st.subheader("Ultimos 100 eventos - com predicao REAL")
    st.dataframe(_pt_df(recent), width="stretch")