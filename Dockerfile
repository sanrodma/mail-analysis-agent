FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860

WORKDIR /app
COPY pyproject.toml README.TXT ./
COPY app.py ./
COPY mail_analysis ./mail_analysis
RUN pip install --no-cache-dir uv && uv sync --no-dev

EXPOSE 7860
CMD ["sh", "-c", "uv run --no-sync streamlit run app.py --server.address 0.0.0.0 --server.port ${PORT:-7860}"]
