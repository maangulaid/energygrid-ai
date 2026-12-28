FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY docs/data ./docs/data
RUN pip install ".[db]" && useradd --create-home app
USER app
EXPOSE 8000
CMD ["uvicorn", "energygrid.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
