# ClinicSlot booking validator image
#
# By default it runs the booking API on port 8000:
#   docker run --rm -p 8000:8000 clinicslot:<tag>
# The same image can also run the CLI demo or the test suite:
#   docker run --rm clinicslot:<tag> python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00
#   docker run --rm clinicslot:<tag> python -m pytest -v

# Pinned Python version - every environment gets exactly the same runtime
FROM python:3.12-slim

ARG APP_VERSION=dev
ARG GIT_COMMIT=unknown
LABEL org.opencontainers.image.title="clinicslot" \
      org.opencontainers.image.description="GP clinic appointment booking validator" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_COMMIT}"

# Don't write .pyc files, and flush output straight away so docker logs shows it
# HOST=0.0.0.0 so the API can be reached from outside the container
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CLINIC_ENV=dev \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app

# Install dependencies first: this layer is cached and only rebuilt
# when requirements.txt changes, not on every source change
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml .
COPY src ./src
COPY data ./data
# Release tooling (scripts/ and its tests) runs on the Jenkins agent, not in the image
COPY tests ./tests

# Run as a normal user instead of root
RUN useradd --create-home --uid 10001 clinic
USER clinic

EXPOSE 8000

# Docker marks the container unhealthy if /health stops answering
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

CMD ["python", "-m", "src.api"]
