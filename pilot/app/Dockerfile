FROM python:3.12-slim
ARG VERSION=v1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app_${VERSION}.py ./app.py
RUN useradd --create-home --uid 10001 appuser
USER 10001
EXPOSE 8000
# START_DELAY stands in for a slow start; tune it so created-to-Ready is 15 s.
CMD ["sh","-c","sleep ${START_DELAY:-12}; exec uvicorn app:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log"]
