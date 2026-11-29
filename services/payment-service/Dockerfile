FROM python:3.12-slim
WORKDIR /app
COPY payment-service/requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY common/ common/
COPY payment-service/payment_service.py .
USER nobody
EXPOSE 8005
HEALTHCHECK --interval=5s --timeout=3s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8005/health')"
CMD ["uvicorn", "payment_service:app", "--host", "0.0.0.0", "--port", "8005"]
