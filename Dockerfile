FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd -m app && mkdir -p /app/data && chown -R app /app/data
COPY alembic.ini ./
COPY migrations ./migrations
COPY data/gate_cases.json ./data/gate_cases.json
USER app
EXPOSE 8000
CMD ["agent-gate", "serve", "--host", "0.0.0.0", "--port", "8000"]
