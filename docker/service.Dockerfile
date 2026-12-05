# One recipe for the gateway and the three game services. Build with --build-arg SERVICE=<folder>.
# Each service gets its own image with only its own packages (the three AI frameworks clash).
FROM python:3.12-slim

ARG SERVICE
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd --create-home --uid 10001 arcade
WORKDIR /app
COPY ${SERVICE}/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt

COPY shared/ /app/shared/
COPY ${SERVICE}/ /app/${SERVICE}/
RUN mkdir -p /data && chown arcade:arcade /data

# Never root at run time. The .env file is not in the image (.dockerignore): settings arrive as
# environment variables from docker-compose.yml, and secrets as files in a private volume.
USER arcade
WORKDIR /app/${SERVICE}
