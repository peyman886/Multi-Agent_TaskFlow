# Isolated, non-root sandbox image: the ONLY place where agent-modified code and tests are executed.
#
# Build:  docker compose build sandbox      (or: docker build -f docker/sandbox.Dockerfile -t pr-crew-sandbox .)
# The crew runs it as (see src/prcrew/sandbox.py):
#   docker run --rm --network=none --memory=512m --cpus=1 --pids-limit=256 --read-only \
#     --tmpfs /tmp --cap-drop=ALL --security-opt no-new-privileges \
#     -v <workspace>:/workspace:ro pr-crew-sandbox python -m pytest -q tests
#
# Changes vs the starter kit: python 3.12 (same as the crew), no git/ruff (tests need neither,
# a smaller image is a smaller attack surface).

FROM python:3.12-slim

RUN pip install --no-cache-dir pytest==8.3.3

RUN useradd --create-home --shell /bin/bash agent
WORKDIR /workspace
USER agent
ENV PYTHONPATH=/workspace/src \
    PYTHONDONTWRITEBYTECODE=1

CMD ["python", "-m", "pytest", "-q"]
