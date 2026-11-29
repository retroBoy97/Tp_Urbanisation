FROM python:3.12-slim
WORKDIR /app
COPY invoice-service/requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY common/ common/
COPY invoice-service/invoice_service.py .
USER nobody
EXPOSE 8004
HEALTHCHECK --interval=5s --timeout=3s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8004/health')"
CMD ["uvicorn", "invoice_service:app", "--host", "0.0.0.0", "--port", "8004"]
