FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG INSTALL_WINDOWS_COMPILER=0
RUN if [ "$INSTALL_WINDOWS_COMPILER" = "1" ]; then apt-get update && apt-get install -y --no-install-recommends gcc-mingw-w64-x86-64 && rm -rf /var/lib/apt/lists/*; fi
COPY bot.py router.py store.py file_studio.py android_studio.py binary_studio.py intent.py jobs.py wallet.py commerce.py formatting.py delivery.py aurora.py aurora_wallet.py mini_server.py venom_runtime.py nexus.py nexus_wallet.py ./
COPY miniapp/ ./miniapp/
RUN useradd -m -u 10001 venom && mkdir /data && chown venom /data
USER venom
ENV DATABASE=/data/venom_v2.db PYTHONUNBUFFERED=1
VOLUME /data
CMD ["python","bot.py"]
