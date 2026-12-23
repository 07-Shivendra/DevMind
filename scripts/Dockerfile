FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir apscheduler==3.10.4 httpx==0.27.2
COPY scheduler.py .
CMD ["python", "scheduler.py"]
