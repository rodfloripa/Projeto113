import time, os, json
import duckdb, numpy as np
import boto3
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv
load_dotenv()
BUCKET = os.getenv("AWS_BUCKET", "meu-bucket-portfolio")
REGION = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
s3 = boto3.client("s3", region_name=REGION)
model = SentenceTransformer('all-MiniLM-L6-v2')
print("Worker drift rodando - 384 dims, batch, 1x por hora")
baseline = None
def cosine(a,b):
    return float(np.dot(a,b)/(np.linalg.norm(a)*np.linalg.norm(b)))
def duckdb_s3():
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute(f"SET s3_region='{REGION}';")
    key_id = os.getenv("AWS_ACCESS_KEY_ID")
    secret = os.getenv("AWS_SECRET_ACCESS_KEY")
    if key_id and secret:
        con.execute(f"SET s3_access_key_id='{key_id}'; SET s3_secret_access_key='{secret}';")
    return con
while True:
    try:
        con = duckdb_s3()
        df = con.execute(f"SELECT query_text, timestamp FROM read_parquet('s3://{BUCKET}/logs/*/*/*/*/*.parquet') ORDER BY timestamp DESC LIMIT 500").df()
        if len(df) > 20:
            embs = model.encode(df["query_text"].tolist(), batch_size=32, show_progress_bar=False)
            media_atual = np.mean(embs, axis=0)
            if baseline is None:
                baseline = media_atual
                sim = 1.0
            else:
                sim = cosine(media_atual, baseline)
            result = {"timestamp": str(df["timestamp"].max()), "drift_similarity": round(sim, 4), "n_samples": len(df), "dim": 384, "alert": bool(sim < 0.85)}
            print(f"Drift: {sim:.3f} | {'DRIFT!' if sim < 0.85 else 'ok'}")
            s3.put_object(Bucket=BUCKET, Key=f"drift/{int(time.time())}.json", Body=json.dumps(result).encode())
    except Exception as e:
        print(f"Drift erro: {e}")
    time.sleep(3600)
