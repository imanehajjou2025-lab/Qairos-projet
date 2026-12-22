# Image OCR locale (Tesseract + français + Poppler) : gratuite, sans service externe, sans envoi de document.
# Sert à lire les décrets marocains scannés avant d'en extraire les références d'articles.
FROM python:3.11-slim-trixie
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra poppler-utils \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
