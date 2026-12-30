FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 MDP_DB_PATH=:memory:
COPY backend/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt
COPY backend ./backend
COPY config ./config
CMD ["sh", "-c", "uvicorn backend.demo:app --host 0.0.0.0 --port ${PORT:-8000}"]
