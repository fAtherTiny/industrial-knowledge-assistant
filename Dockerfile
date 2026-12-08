FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /srv/ika
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY . .
RUN mkdir -p data/documents
EXPOSE 8000
CMD ["sh", "-c", "gunicorn --workers 2 --bind 0.0.0.0:${PORT} 'run:app'"]
