FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgomp1 fonts-liberation && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG INSTALL_PADDLE=0
RUN if [ "$INSTALL_PADDLE" = "1" ]; then pip install --no-cache-dir "paddlepaddle==3.0.0" "paddleocr>=3,<4"; fi
COPY app.py ai_recovery.py .
COPY labels.py .
COPY recognition.py .
COPY verification.py .
COPY batch.py .
COPY identity.py scan_evidence.py .
COPY rules.py .
COPY catalog.py manager.py label_app.py label_generator.py . 
COPY templates templates
CMD ["gunicorn","--bind","0.0.0.0:8080","app:app"]
