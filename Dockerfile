FROM docker.io/library/python:3.12-slim-bookworm
WORKDIR /opt/myxiaomi
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libtk8.6 curl iproute2 iputils-ping ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/var/lib/myxiaomi LOCALAPPDATA=/var/lib/myxiaomi RUNTIME_DIRECTORY=/run/myxiaomi
COPY --chown=10001:10001 container/empty/ /var/lib/myxiaomi/
COPY --chown=10001:10001 container/empty/ /run/myxiaomi/
COPY adaptive.py advanced.py app.py charts.py compatibility.py connections.py printers.py printer_mdns.py printer_snmp.py printer_watch.py network_icons.py discovery.py dns_benchmark.py failover.py lan.py management.py network_setup.py pi_server.py name_sync.py profiles.py router.py model_controls.py settings.py web_controls.py web_screens.py wifi_qr.py wifi_wps.py ./
COPY templates/*.html ./templates/
COPY native_wan.py quality_probe.py health_history.py health_monitor.py health_view.py monitoring.py traffic.py router_health.py performance.py speed_test.py ./
USER 10001:10001
LABEL org.myxiaomirouter.drain="1" org.opencontainers.image.source="https://github.com/RafaelTechHub/MyXiaomiRouter"
EXPOSE 8443
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 CMD ["python", "pi_server.py", "health"]
ENTRYPOINT ["python", "pi_server.py"]
CMD ["serve"]
