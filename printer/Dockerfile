# printer/Dockerfile

FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

# libusb：直接驅動 USB 印表機；fonts-noto-cjk：繁中字型 (單據整張畫成圖)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libusb-1.0-0 \
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pytest.ini .
COPY printer_service ./printer_service
COPY tests ./tests

EXPOSE 8100

CMD ["uvicorn", "printer_service.main:app", "--host", "0.0.0.0", "--port", "8100"]
