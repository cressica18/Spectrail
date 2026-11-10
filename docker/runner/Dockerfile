# SpecTrail Runner - Sandboxed Test Execution Container
# Hardened for running untrusted test code

FROM python:3.12-slim

# Install system dependencies and Node.js
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    gnupg \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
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

# Copy plugin and entrypoint
RUN mkdir -p /opt/spectrail /work /out /src && \
    chown -R spectrail:spectrail /opt/spectrail /work /out /src

COPY spectrail_plugin.py /opt/spectrail/spectrail_plugin.py
COPY js_to_spectrail.py /opt/spectrail/js_to_spectrail.py
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh /opt/spectrail/js_to_spectrail.py

# Create writable directories for tmpfs mounts
RUN mkdir -p /work /tmp && chown -R spectrail:spectrail /work /tmp

USER spectrail
WORKDIR /work

# Read-only root filesystem will be enforced at runtime via --read-only
# with tmpfs mounts for /work, /tmp, /out

ENTRYPOINT ["/entrypoint.sh"]
