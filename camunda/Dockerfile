# Camunda 7 Run: the official Camunda distribution (engine, REST API, Cockpit, Tasklist, Admin),
# extended with the HTTP connector used by the BPMN service tasks and the PostgreSQL driver.
# Camunda no longer publishes Camunda 7 images on Docker Hub, so the image is built from the
# official download. Every file is checked against its published checksum.
FROM eclipse-temurin:17-jre

ARG CAMUNDA_VERSION=7.24.0
ARG CAMUNDA_SHA256=326e452c5688cf598c12b3297ccf733d1e59c0d81ac570c43a0342d379134b40
ARG CONNECT_SHA1=9a5a6165ef2ad19cac2c775bd52de25602321855
ARG POSTGRES_DRIVER_VERSION=42.7.15
ARG POSTGRES_DRIVER_SHA1=b914f940d45e3a661e9faab38b0091f432b65c27
ARG MAVEN=https://repo1.maven.org/maven2

RUN apt-get update && apt-get install -y --no-install-recommends curl unzip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /camunda

RUN curl -fsSL -o run.zip \
        "https://downloads.camunda.cloud/release/camunda-bpm/run/${CAMUNDA_VERSION%.*}/camunda-bpm-run-${CAMUNDA_VERSION}.zip" \
    && echo "${CAMUNDA_SHA256}  run.zip" | sha256sum -c - \
    && unzip -q run.zip && rm run.zip \
    && rm -rf configuration/resources/* \
    && cd configuration/userlib \
    && curl -fsSLO "${MAVEN}/org/camunda/connect/camunda-connect-connectors-all/${CAMUNDA_VERSION}/camunda-connect-connectors-all-${CAMUNDA_VERSION}.jar" \
    && echo "${CONNECT_SHA1}  camunda-connect-connectors-all-${CAMUNDA_VERSION}.jar" | sha1sum -c - \
    && curl -fsSLO "${MAVEN}/org/postgresql/postgresql/${POSTGRES_DRIVER_VERSION}/postgresql-${POSTGRES_DRIVER_VERSION}.jar" \
    && echo "${POSTGRES_DRIVER_SHA1}  postgresql-${POSTGRES_DRIVER_VERSION}.jar" | sha1sum -c -

COPY default.yml configuration/default.yml

EXPOSE 8080
HEALTHCHECK --interval=5s --retries=60 CMD curl -fs http://localhost:8080/engine-rest/engine || exit 1
CMD ["./internal/run.sh", "start", "--webapps", "--rest"]
