# Dockerfile

FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY environment.yml .
RUN pip install --no-cache-dir fastapi uvicorn[standard] "sqlalchemy>=2.0,<2.1" psycopg2-binary pydantic-settings alembic "python-jose[cryptography]" "passlib[bcrypt]" python-multipart

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]