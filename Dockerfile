FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KANITIZI_DATA=/var/lib/kanitizi

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY kanitizi ./kanitizi
COPY web ./web
COPY demo/customer-package ./demo/customer-package
COPY site/assets ./site/assets
COPY webapp.py run.py serve.py ./

RUN useradd --create-home --uid 10001 kanitizi \
    && mkdir -p /var/lib/kanitizi \
    && chown -R kanitizi:kanitizi /app /var/lib/kanitizi
USER kanitizi

VOLUME ["/var/lib/kanitizi"]
EXPOSE 8780
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import json,urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:8780/readyz')); raise SystemExit(0 if d.get('status') == 'ready' else 1)"

CMD ["python", "webapp.py", "--data", "/var/lib/kanitizi"]
