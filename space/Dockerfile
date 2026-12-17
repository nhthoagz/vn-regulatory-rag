FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

RUN pip install --no-cache-dir \
    "fastapi>=0.110" "uvicorn>=0.29" "pyyaml>=6.0" "pydantic>=2.7" \
    "python-dotenv>=1.0" "httpx>=0.27" "huggingface_hub>=0.23"

COPY src ./src
COPY config ./config
COPY bootstrap.py ./bootstrap.py

EXPOSE 8000

CMD ["python", "bootstrap.py"]
