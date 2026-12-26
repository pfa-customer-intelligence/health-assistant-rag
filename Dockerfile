# Image de l'application (T21) : API, interface web et outils de restauration.
# Ubuntu 24.04, comme la machine cible : Python 3.12 et client PostgreSQL 16 dans les paquets officiels.
FROM ubuntu:24.04

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv postgresql-client-16 curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
COPY backend/requirements.txt backend/requirements.txt
RUN python3 -m venv .venv && .venv/bin/pip install --no-cache-dir -r requirements.txt -r backend/requirements.txt

COPY . .
RUN mkdir -p /donnees && chown -R ubuntu:ubuntu /donnees && chown ubuntu:ubuntu /app
USER ubuntu
EXPOSE 8000
CMD ["bash", "docker/entree.sh"]
