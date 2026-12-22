ARG PY_BASE=registry.access.redhat.com/ubi9/python-312:9.6

FROM ${PY_BASE} AS router
WORKDIR /app
COPY src/router/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/router/router.py ./
USER 1001
EXPOSE 8080
ENV ROUTER_LISTEN=0.0.0.0:8080
CMD ["python3", "-u", "router.py"]

FROM ${PY_BASE} AS meter
WORKDIR /app
COPY src/meter/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/meter/meter.py src/meter/pricing.yaml* ./
USER 1001
EXPOSE 8080
ENV METER_CONFIG=/app/pricing.yaml METER_LISTEN=0.0.0.0:8080
CMD ["python3", "-u", "meter.py"]

FROM ${PY_BASE} AS gate
WORKDIR /app
COPY src/gate/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/gate/gate.py ./
USER 1001
EXPOSE 8080
ENV GATE_LISTEN=0.0.0.0:8080
CMD ["python3", "-u", "gate.py"]

FROM ${PY_BASE} AS frontend
WORKDIR /app
COPY frontend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY frontend/app.py ./
USER 1001
EXPOSE 7860
ENV GRADIO_SERVER_NAME=0.0.0.0 GRADIO_SERVER_PORT=7860
CMD ["python3", "app.py"]
