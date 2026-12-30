FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY screened_mcp/ ./screened_mcp/

USER nobody

EXPOSE 8000

CMD ["uvicorn", "screened_mcp.server:app", "--host", "0.0.0.0", "--port", "8000"]
