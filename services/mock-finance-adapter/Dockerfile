FROM python:3.12-slim
WORKDIR /app
COPY mock-finance-adapter/requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY common/ common/
COPY mock-finance-adapter/mock_finance_adapter.py .
USER nobody
EXPOSE 8090
HEALTHCHECK --interval=5s --timeout=3s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8090/health')"
CMD ["uvicorn", "mock_finance_adapter:app", "--host", "0.0.0.0", "--port", "8090"]
