FROM registry.access.redhat.com/ubi9/python-312:9.6 AS router
WORKDIR /app
COPY src/router/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/router/router.py ./
USER 1001
EXPOSE 8080
CMD ["python3", "-u", "router.py"]

FROM registry.access.redhat.com/ubi9/python-312:9.6 AS meter
WORKDIR /app
COPY src/meter/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/meter/meter.py ./
COPY src/meter/pricing.yaml* ./
USER 1001
EXPOSE 8080
CMD ["python3", "-u", "meter.py"]

FROM registry.access.redhat.com/ubi9/python-312:9.6 AS gate
WORKDIR /app
COPY src/gate/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/gate/gate.py ./
USER 1001
EXPOSE 8080
CMD ["python3", "-u", "gate.py"]

FROM registry.access.redhat.com/ubi9/python-312:9.6 AS frontend
WORKDIR /app
COPY frontend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY frontend/app.py ./
USER 1001
EXPOSE 7860
CMD ["python3", "app.py"]
