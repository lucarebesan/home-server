FROM python:3.12-alpine

RUN apk add --no-cache ffmpeg && pip install --no-cache-dir 'pyftpdlib[ssl]==2.2.0'

COPY server.py /app/server.py
USER 1001:1001
CMD ["python", "/app/server.py"]
