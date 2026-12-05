FROM python:3.11-slim

RUN useradd --create-home --shell /bin/false sandboxuser
WORKDIR /app

RUN pip install --no-cache-dir fastapi uvicorn pydantic

COPY runner.py /app/runner.py

USER sandboxuser
EXPOSE 8090

CMD ["uvicorn", "runner:app", "--host", "0.0.0.0", "--port", "8090"]
