FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AGENTOPSPLANE_DATABASE_PATH=/var/lib/agentopsplane/agentopsplane.db

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

RUN mkdir -p /var/lib/agentopsplane && useradd --create-home --uid 10001 agentopsplane \
    && chown -R agentopsplane:agentopsplane /var/lib/agentopsplane
USER agentopsplane

EXPOSE 8787
CMD ["uvicorn", "agentopsplane.api:app", "--host", "0.0.0.0", "--port", "8787"]
