FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check

COPY scraper/ ./scraper/
COPY assistant/ ./assistant/
COPY main.py ./

# Check the CLI and imports without contacting Zendesk or Gemini.
RUN python main.py --help

# Mount the synchronized data directory at /app/data at runtime.
ENTRYPOINT ["python", "main.py"]
