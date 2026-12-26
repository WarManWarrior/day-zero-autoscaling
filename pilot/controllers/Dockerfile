FROM python:3.12-slim
RUN pip install --no-cache-dir kubernetes==37.0.3 prophet==1.6.0
WORKDIR /work
COPY day_zero.py prophet_scaler.py ./
ENV PYTHONUNBUFFERED=1 KUBECONFIG=/kube/config
