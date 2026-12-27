FROM python:3.14-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY service.py .
RUN install -d -m 0700 -o 10001 -g 10001 /var/lib/rfd-mcp
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "service:from_config_file", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
