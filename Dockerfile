# The ArchiVe for a NAS or another computer without a screen. How to use it: docs/nas.md
FROM python:3.14-slim
LABEL org.opencontainers.image.source="https://github.com/Cyanbog126/the-archive" \
      org.opencontainers.image.title="The ArchiVe" \
      org.opencontainers.image.licenses="MIT"
# curl fetches the weekly file (app/sources/weekly.py)
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
WORKDIR /program
COPY LICENSE THIRD_PARTY.md ./
COPY licenses licenses
COPY app app
RUN python -m compileall -q app
# SQLITE_TMPDIR: the weekly file needs a lot of room for a moment, which must not be memory
ENV SHELF_SERVER=1 SHELF_DATA=/data SQLITE_TMPDIR=/data PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8770 8771
CMD ["python", "-m", "app"]
