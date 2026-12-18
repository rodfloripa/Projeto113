import json
import os
from typing import Any

import duckdb
from fastapi import FastAPI, Request
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.trace import Status, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

# Configuração do OpenTelemetry
resource = Resource(attributes={"service.name": "projeto113-mcp-server"})
provider = TracerProvider(resource=resource)
provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)
propagator = TraceContextTextMapPropagator()

app = FastAPI(title="Projeto113 MCP Server (OTel + traceparent)")

AWS_BUCKET = os.getenv("AWS_BUCKET", "agent-monitor-634510061385-us-east-1")
AWS_REGION = os.getenv("AWS_DEFAULT_REGION", "us-east-1")


def _query_recent_errors(limit: int = 5) -> list[dict[str, Any]]:
    """Consulta real no DuckDB lendo os logs Parquet do S3."""
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute(f"SET s3_region='{AWS_REGION}';")
    if os.getenv("AWS_ACCESS_KEY_ID"):
        con.execute(f"SET s3_access_key_id='{os.getenv('AWS_ACCESS_KEY_ID')}';")
        con.execute(f"SET s3_secret_access_key='{os.getenv('AWS_SECRET_ACCESS_KEY')}';")

    query = f"""
        SELECT timestamp, agent, tool, status, latency
        FROM read_parquet('s3://{AWS_BUCKET}/logs/**/*.parquet')
        WHERE status != 'ok'
        ORDER BY COALESCE(TRY_CAST(timestamp AS TIMESTAMPTZ), TRY_CAST(timestamp AS TIMESTAMP)) DESC
        LIMIT {int(limit)}
    """
    df = con.execute(query).df()
    return json.loads(df.to_json(orient="records", date_format="iso"))


@app.post("/mcp")
async def mcp_endpoint(request: Request):
    body = await request.json()
    method = body.get("method")
    req_id = body.get("id", 1)
    params = body.get("params", {})

    # 1. Extrai o `traceparent` do header HTTP (W3C Trace Context)
    headers = dict(request.headers)
    parent_ctx = propagator.extract(carrier=headers)

    # 2. Abre o span raiz do servidor conectado ao trace_id de quem chamou
    with tracer.start_as_current_span("mcp.request", context=parent_ctx) as req_span:
        req_span.set_attribute("mcp.method", str(method))
        req_span.set_attribute("mcp.traceparent.received", headers.get("traceparent", "none"))

        if method == "tools/call" and params.get("name") == "query_recent_errors":
            limit = params.get("arguments", {}).get("limit", 5)

            # 3. Span filho representando a execução da tool + consulta ao DuckDB
            with tracer.start_as_current_span("mcp.tool.query_recent_errors") as tool_span:
                tool_span.set_attribute("tool.name", "query_recent_errors")
                tool_span.set_attribute("db.system", "duckdb")
                tool_span.set_attribute("query.limit", limit)

                try:
                    rows = _query_recent_errors(limit=limit)
                    tool_span.set_attribute("result.count", len(rows))
                    tool_span.set_status(Status(StatusCode.OK))
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"content": [{"type": "text", "text": json.dumps(rows)}]},
                    }
                except Exception as exc:
                    tool_span.record_exception(exc)
                    tool_span.set_status(Status(StatusCode.ERROR, str(exc)))
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32000, "message": str(exc)},
                    }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Método ou tool não suportado: {method}"},
        }
