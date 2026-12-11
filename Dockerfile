FROM python:3.11-slim
WORKDIR /app
COPY . /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
EXPOSE 23371
CMD ["python3", "-m", "proofpress", "--db", "/data/room.sqlite3", "serve", "--host", "0.0.0.0", "--port", "23371"]
