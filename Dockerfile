# syntax=docker/dockerfile:1
FROM python:3.13-slim AS deps
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.13-slim
# Pick up security fixes released after the base image was built
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app \
    && mkdir /data && chown app /data \
    # pip and setuptools are not needed at runtime, and their vendored
    # packages (urllib3, msgpack) were the only findings in the image scan
    && python -m pip uninstall --yes --root-user-action=ignore pip setuptools
WORKDIR /srv
COPY --from=deps /install /usr/local
COPY app/ app/
USER 10001
ENV PYTHONUNBUFFERED=1 DATABASE=/data/links.db
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-", "app.wsgi:application"]
