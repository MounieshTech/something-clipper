# Backend image: Flask API + the clipper (ffmpeg, Whisper on CPU). One process on purpose:
# the job queue lives in memory, so run a single gunicorn worker with many threads.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./requirements.txt
COPY backend/requirements.txt ./backend-requirements.txt
RUN sed -i 's#^-r ../requirements.txt#-r requirements.txt#' backend-requirements.txt && pip install --no-cache-dir -r backend-requirements.txt

COPY clipper ./clipper
COPY backend ./backend

ENV CLIPPER_DATA=/data HF_HOME=/data/hf PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=5000
VOLUME /data
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:5000/api/config')" || exit 1

CMD ["gunicorn", "backend.wsgi:app", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "16", "--timeout", "0"]
