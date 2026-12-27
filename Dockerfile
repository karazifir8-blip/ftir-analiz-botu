FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    PORT=8000

WORKDIR /app

COPY api/requirements-api.txt /app/api/requirements-api.txt
RUN pip install --no-cache-dir --prefer-binary --only-binary=numpy,scipy,pandas,scikit-learn -r /app/api/requirements-api.txt

COPY config.yaml /app/config.yaml
COPY src /app/src
COPY api /app/api
COPY models /app/models

EXPOSE 8000

CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
