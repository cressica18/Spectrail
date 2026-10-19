FROM python:3.12-slim

# Install system dependencies (no build tools needed for pure python libs)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user
RUN useradd -u 10001 -m spectrail

# Fixed pre-installed dependencies (no runtime pip install)
RUN pip install --no-cache-dir \
    pytest==8.3.3 \
    pytest-timeout==2.3.1 \
    fastapi==0.115.0 \
    httpx==0.27.2 \
    pydantic==2.9.2

# Copy plugin
RUN mkdir -p /opt/spectrail /work /out /src && \
    chown -R spectrail:spectrail /opt/spectrail /work /out /src

COPY spectrail_plugin.py /opt/spectrail/spectrail_plugin.py
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

USER spectrail
WORKDIR /work

ENTRYPOINT ["/entrypoint.sh"]
