FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ARVIO_CONFIG=/data/config.json ARVIO_PRIVATE=/data/private FOFU_DIST=/data/dist
WORKDIR /opt/fofu
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ app/
COPY locales/ locales/
COPY bootstrap.py config.example.json artwork.py build.py check.py media_info.py pairing.html pairing.py preferences.py server.py settings.py thumbnails.py torbox.py ./
RUN chmod -R a+rX /opt/fofu
USER 1000:1000
CMD ["sh", "-ec", "python build.py && exec python server.py"]
