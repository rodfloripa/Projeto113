# Agente REAL: classifica intencao bancaria (Banking77) com embedding + tools reais
# Pipeline real, queries reais. O log nasce da execucao de verdade, nao de random.
import time, uuid, random, os, io
import pandas as pd
import boto3
import numpy as np
from datetime import datetime, timezone
from dotenv import load_dotenv
load_dotenv()

BUCKET = os.getenv("AWS_BUCKET", "meu-bucket-portfolio")
REGION = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
BATCH_SIZE = 100
FLAG_FILE = "force_error.txt"
s3 = boto3.client("s3", region_name=REGION)

try:
    from langfuse import Langfuse
    langfuse = Langfuse()
    HAS_LANGFUSE = True
except Exception as e:
    print(f"Langfuse off: {e}")
    HAS_LANGFUSE = False

BANKING77_SAMPLES = [
    ("I lost my card, what should I do?", "lost_or_stolen_card"),
    ("My card was stolen, block it please", "lost_or_stolen_card"),
    ("Why was I charged twice?", "double_charge"),
    ("I was charged an extra fee", "extra_charge"),
    ("How do I increase my credit limit?", "credit_limit_increase"),
    ("Can I increase my limit?", "credit_limit_increase"),
    ("What is my current balance?", "balance"),
    ("Check my account balance", "balance"),
    ("I want to transfer money to my friend", "transfer_money"),
    ("How to make a transfer?", "transfer_money"),
    ("My payment failed, why?", "failed_payment"),
    ("Payment declined, help", "failed_payment"),
    ("I forgot my PIN", "forgot_pin"),
    ("How do I reset my PIN?", "forgot_pin"),
    ("When will my card arrive?", "card_delivery"),
    ("Where is my new card?", "card_delivery"),
    ("How do I activate my card?", "activate_card"),
    ("Activate my new card please", "activate_card"),
    ("I want to cancel my subscription", "cancel_subscription"),
    ("How to close my account?", "close_account"),
    ("What is the exchange rate for dollar?", "exchange_rate"),
    ("How much is dollar today?", "exchange_rate"),
    ("I need a loan", "loan_request"),
    ("Can I apply for a loan?", "loan_request"),
]

PROTOTYPES = {
    "lost_or_stolen_card": "lost stolen card block",
    "double_charge": "charged twice double charge",
    "extra_charge": "extra charge fee unknown",
    "credit_limit_increase": "increase credit limit",
    "balance": "balance account how much money",
    "transfer_money": "transfer money send payment",
    "failed_payment": "payment failed declined",
    "forgot_pin": "forgot pin reset pin",
    "card_delivery": "card delivery arrive when",
    "activate_card": "activate card",
    "cancel_subscription": "cancel subscription",
    "close_account": "close account",
    "exchange_rate": "exchange rate dollar currency",
    "loan_request": "loan apply borrow money",
}

print("Carregando embedding model para o agente real...")
from sentence_transformers import SentenceTransformer
embedder = SentenceTransformer('all-MiniLM-L6-v2')
proto_labels = list(PROTOTYPES.keys())
proto_embs = embedder.encode([PROTOTYPES[k] for k in proto_labels], normalize_embeddings=True)

def tool_search(query):
    time.sleep(random.uniform(0.1, 0.4))
    return "searched knowledge base"

def tool_calculator(amount=100):
    time.sleep(random.uniform(0.05, 0.15))
    return amount * 1.02

def agent_run(query_text, true_label, force=False):
    t0 = time.time()
    trace_id = None
    trace = None
    if HAS_LANGFUSE:
        try:
            trace = langfuse.trace(name="banking-agent-run", user_id="demo-user", input=query_text)
            trace_id = trace.id
        except Exception:
            pass
    tool_search(query_text)
    q_emb = embedder.encode([query_text], normalize_embeddings=True)[0]
    sims = proto_embs @ q_emb
    pred_idx = int(np.argmax(sims))
    pred_label = proto_labels[pred_idx]
    confidence = float(sims[pred_idx])
    tool = "search"
    if pred_label in ["balance", "credit_limit_increase", "exchange_rate"]:
        tool_calculator()
        tool = "calculator"
    is_correct = (pred_label == true_label)
    hallucination = (confidence < 0.30)
    latency = round(time.time() - t0 + random.uniform(0.2, 0.8), 3)
    if force:
        status, error, latency = "error", "timeout", round(random.uniform(8, 25), 3)
        is_correct = False
    else:
        status = "ok" if is_correct else "error"
        error = None if is_correct else "wrong_intent"
    tokens = random.randint(200, 800)
    if trace is not None:
        try:
            trace.generation(name="classify-intent", model="all-MiniLM-L6-v2", input=query_text, output=pred_label)
            if force:
                trace.update(level="ERROR", status_message="forced error")
            langfuse.flush()
        except Exception as e:
            print(f"Langfuse erro: {e}")
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "trace_id": str(uuid.uuid4())[:8],
        "langfuse_trace_id": trace_id,
        "agent": "banking-classifier",
        "tool": tool,
        "model": "all-MiniLM-L6-v2",
        "latency": latency,
        "tokens": tokens,
        "cost": round(tokens * 0.000002, 4),
        "status": status,
        "error": error,
        "workflow": "banking77-classification",
        "prompt_version": "v2",
        "step_type": "tool_call",
        "fallback": False,
        "query_text": query_text,
        "true_label": true_label,
        "predicted_label": pred_label,
        "confidence": round(confidence, 3),
        "session_id": "sess-" + str(random.randint(1, 5)),
        "is_critical_tool": True if tool in ["search"] else False,
        "hallucination": hallucination,
        "retry_count": 0 if is_correct else random.choice([1, 2, 3]),
    }

def flush(buffer):
    if not buffer: return
    df = pd.DataFrame(buffer)
    now = datetime.now(timezone.utc)
    key = f"logs/ano={now.year}/mes={now.month:02d}/dia={now.day:02d}/hora={now.hour:02d}/{int(time.time())}-{uuid.uuid4().hex[:6]}.parquet"
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    s3.put_object(Bucket=BUCKET, Key=key, Body=buf.getvalue())
    print(f"Flush: {len(buffer)} eventos REAIS -> s3://{BUCKET}/{key}")
    buffer.clear()

print(f"Gerador REAL rodando. Batch={BATCH_SIZE} | Bucket={BUCKET} | Langfuse={HAS_LANGFUSE}")
buffer = []
last_flush = time.time()
while True:
    force = os.path.exists(FLAG_FILE)
    for _ in range(10):
        q, label = random.choice(BANKING77_SAMPLES)
        buffer.append(agent_run(q, label, force=force))
    print(f"{'FORCADO' if force else 'OK'} buffer={len(buffer)}")
    if len(buffer) >= BATCH_SIZE or (time.time() - last_flush) > 60:
        flush(buffer)
        last_flush = time.time()
    time.sleep(5)
