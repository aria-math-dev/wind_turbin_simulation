FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MDP_DB_PATH=:memory: OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
COPY backend/requirements.txt ./requirements.txt
RUN pip install --only-binary=:all: --no-cache-dir -r requirements.txt && pip check
COPY backend/*.py ./backend/
COPY config/*.json ./config/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --start-period=15s --retries=5 CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.getenv('PORT', '8000'), timeout=2)"
CMD ["sh", "-c", "exec uvicorn backend.demo:app --host 0.0.0.0 --port \"${PORT:-8000}\" --limit-concurrency 24 --timeout-keep-alive 5"]
