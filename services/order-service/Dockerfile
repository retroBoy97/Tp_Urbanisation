FROM python:3.12-slim
WORKDIR /app
COPY order-service/requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY common/ common/
COPY order-service/order_service.py .
USER nobody
EXPOSE 8001
HEALTHCHECK --interval=5s --timeout=3s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/health')"
CMD ["uvicorn", "order_service:app", "--host", "0.0.0.0", "--port", "8001"]
