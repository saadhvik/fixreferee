# Build from the repository root: docker build -f infra/image/Dockerfile .
FROM public.ecr.aws/lambda/python:3.12
RUN pip install --no-cache-dir duckdb==2.0.1
COPY src/fixreferee/__init__.py src/fixreferee/arrivals.py src/fixreferee/monthly.py /opt/fixreferee/package/fixreferee/
# The row check, the frozen referee and the approved query, copied as they are.
COPY referee/check_rows.py referee/judge.py /opt/fixreferee/
COPY results/reference/sql/C12.sql /opt/fixreferee/query.sql
# What TLC said about each file already saved, to notice if one is replaced.
COPY results/phase0/source_manifest.json /opt/fixreferee/
COPY infra/image/handler.py infra/image/watch.py ${LAMBDA_TASK_ROOT}/
ENV PYTHONPATH=/opt/fixreferee/package
