FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 https://github.com/mranshurx/guild-glory /app/bot \
    && rm -rf /app/bot/.git
WORKDIR /app
COPY server.py .
RUN pip install --no-cache-dir -r /app/bot/requirements.txt fastapi uvicorn
ENV BOT_DIR=/app/bot WORK_DIR=/app/jobs PORT=8000 MAX_WORKERS=6
EXPOSE 8000
CMD ["python", "server.py"]
