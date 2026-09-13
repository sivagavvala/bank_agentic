FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.7.1 /uv /uvx /bin/

WORKDIR /srv

COPY pyproject.toml ./
RUN uv sync --no-install-project

COPY app ./app

ENV PATH="/srv/.venv/bin:$PATH"

EXPOSE 8001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
