FROM python:3.12-slim
WORKDIR /shop
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Order records and sample phone photos. Seeded, so every build holds the same ones.
RUN python make_files.py
RUN useradd --create-home --uid 10001 appuser
USER 10001
EXPOSE 8000
# SERVICE picks the service, MODULE its release (app or app_v2). START_DELAY stands in for a slow start, as in the pilot.
CMD ["sh","-c","sleep ${START_DELAY:-0}; exec uvicorn ${SERVICE}.${MODULE:-app}:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log"]
