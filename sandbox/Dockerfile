FROM python:3.12-slim
RUN pip install --no-cache-dir duckdb==2.0.1
COPY run.py /run.py
# Scratch space for the referee only. Proposed fixes get no volume, so it stays read-only for them.
RUN mkdir /work && chown 65534 /work
USER 65534
ENTRYPOINT ["python", "-I", "/run.py"]
