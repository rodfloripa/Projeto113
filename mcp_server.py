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
from mcp_tools_handlers import dispatch_banking_tool

# Configuração do OpenTelemetry
def _configure_exporters(provider):
    otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    jsonl_path = os.getenv("OTEL_JSONL_PATH")
    if otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint)))
    if jsonl_path:
        provider.add_span_processor(BatchSpanProcessor(JsonlFileSpanExporter(jsonl_path)))
    if not otlp_endpoint and not jsonl_path:
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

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

        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments", {}) or {}
            with tracer.start_as_current_span(f"mcp.tool.{tool_name}") as tool_span:
                tool_span.set_attribute("mcp.tool.name", str(tool_name))
                try:
                    res = dispatch_banking_tool(tool_name, arguments)
                    tool_span.set_attribute("mcp.tool.ok", bool(res.get("ok", False)))
                    tool_span.set_status(Status(StatusCode.OK))
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"content": [{"type": "text", "text": json.dumps(res)}]},
                    }
                except Exception as exc:
                    tool_span.record_exception(exc)
                    tool_span.set_status(Status(StatusCode.ERROR, str(exc)))
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"Tool não suportada ou erro: {tool_name} ({exc})"},
                    }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Método ou tool não suportado: {method}"},
        }


import json
import os
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SpanExporter, SpanExportResult

class JsonlFileSpanExporter(SpanExporter):
    def __init__(self, path: str):
        self.path = path

    def export(self, spans):
        with open(self.path, "a", encoding="utf-8") as f:
            for s in spans:
                ctx = s.get_span_context()
                parent = s.parent
                rec = {
                    "name": s.name,
                    "trace_id": format(ctx.trace_id, "032x"),
                    "span_id": format(ctx.span_id, "016x"),
                    "parent_id": format(parent.span_id, "016x") if parent else None,
                    "start_time_unix_nano": s.start_time,
                    "end_time_unix_nano": s.end_time,
                    "attributes": dict(s.attributes or {}),
                    "status": s.status.status_code.name if s.status else None,
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return SpanExportResult.SUCCESS

    def shutdown(self):
        pass
