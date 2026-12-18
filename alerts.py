import os, smtplib, time
from email.mime.text import MIMEText
from dotenv import load_dotenv
load_dotenv()
_last_sent = {}
def _can_send(key, cooldown=300):
    now = time.time()
    if now - _last_sent.get(key, 0) < cooldown:
        return False
    _last_sent[key] = now
    return True
def send_alert(subject, body, key="default"):
    if not _can_send(key):
        return
    sender = os.getenv("ALERT_EMAIL")
    password = os.getenv("ALERT_PASSWORD")
    to = os.getenv("ALERT_TO", sender)
    if not sender or not password:
        print(f"[ALERTA] {subject} | {body}")
        return
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
            s.login(sender, password)
            s.send_message(msg)
        print(f"Alerta enviado: {subject}")
    except Exception as e:
        print(f"Falha ao enviar e-mail (use App Password do Gmail): {e}")
def check_and_alert(error_rate, p95, cost):
    if error_rate > 10:
        send_alert("Agente: taxa de erro alta", f"Taxa: {error_rate:.1f}%", key="error")
    if p95 > 10:
        send_alert("Agente: latencia p95 alta", f"p95: {p95:.2f}s", key="latency")
    if cost > 5.0:
        send_alert("Agente: custo estourou", f"Custo: ${cost:.2f}", key="cost")
def check_book_alerts(df):
    import pandas as pd
    if df is None or len(df) == 0:
        return
    if "is_critical_tool" in df.columns:
        crit = df[df.is_critical_tool == True]
        if len(crit) > 20:
            baseline = crit.latency.median()
            recent = crit.tail(20).latency.mean()
            if baseline > 0 and recent > baseline * 1.5:
                send_alert("Tool critica +50%", f"Media foi de {baseline:.2f}s pra {recent:.2f}s", key="critical_tool")
    if "hallucination" in df.columns:
        try:
            last30 = df[pd.to_datetime(df.timestamp) > (pd.Timestamp.now(tz='UTC') - pd.Timedelta(minutes=30))]
            if len(last30) > 0:
                h_rate = last30.hallucination.mean() * 100
                if h_rate > 5:
                    send_alert("Hallucinacao > 5%", f"Taxa: {h_rate:.1f}% nos ultimos 30min", key="hallucination")
        except Exception:
            pass
    if "session_id" in df.columns and "retry_count" in df.columns:
        grouped = df.groupby("session_id")["retry_count"].max()
        bad = grouped[grouped > 3]
        if len(bad) > 0:
            send_alert("Retry loop > 3", f"Sessoes: {bad.to_dict()}", key="retry")
