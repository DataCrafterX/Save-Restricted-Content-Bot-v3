FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl ffmpeg aria2 gcc libc6-dev wget bash \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip wheel \
    && pip install --no-cache-dir -r requirements.txt \
    && python -c "import tgcrypto; print('tgcrypto OK')"

COPY . .
RUN chmod +x start.sh

ENV PORT=7860
EXPOSE 7860

CMD ["./start.sh"]
