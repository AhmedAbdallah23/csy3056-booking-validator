# ClinicSlot booking validator image
#
# Default command runs the component against the sample requests.
# The same image can also run the test suite:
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
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CLINIC_ENV=dev

WORKDIR /app

# Install dependencies first: this layer is cached and only rebuilt
# when requirements.txt changes, not on every source change
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml .
COPY src ./src
COPY data ./data
COPY config/prod.yaml ./config/
# Release tooling (scripts/ and its tests) runs on the Jenkins agent, not in the image
COPY tests ./tests

# Run as a normal user instead of root
RUN useradd --create-home --uid 10001 clinic
USER clinic

CMD ["python", "-m", "src.cli", "--input", "data/sample_requests.json", "--now", "2027-01-11T08:00"]
