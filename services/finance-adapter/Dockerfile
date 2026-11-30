FROM python:3.12-slim
WORKDIR /app
COPY finance-adapter/requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY common/ common/
COPY finance-adapter/finance_adapter.py finance-adapter/legacy_accounting.py ./
RUN mkdir /data && chown nobody:nogroup /data
USER nobody
EXPOSE 8090
HEALTHCHECK --interval=5s --timeout=3s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8090/health')"
CMD ["uvicorn", "finance_adapter:app", "--host", "0.0.0.0", "--port", "8090"]
