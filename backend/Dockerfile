FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# Copy root strategy modules and Nifty 500 universe list
COPY requirements.txt /app/requirements.txt
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY inside_bar_screener.py /app/inside_bar_screener.py
COPY inside_bar_breakout.py /app/inside_bar_breakout.py
COPY best_bullish_screener.py /app/best_bullish_screener.py
COPY __init__.py /app/__init__.py
COPY data/nifty500_symbols.csv /app/data/nifty500_symbols.csv
COPY backend /app/backend

RUN mkdir -p /app/data/cache /app/output

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
