# MinIO no longer publishes images, so the server and its client are built from source.
FROM golang:1.26-trixie AS build

ENV CGO_ENABLED=0
RUN go install github.com/minio/minio@RELEASE.2025-10-15T17-29-55Z
RUN go install github.com/minio/mc@RELEASE.2025-08-13T08-35-41Z

FROM debian:trixie-slim

COPY --from=build /go/bin/minio /go/bin/mc /usr/local/bin/
COPY setup.sh /setup/
COPY policies /setup/policies
RUN useradd --system --no-create-home minio \
    && mkdir /data \
    && chown minio /data
USER minio

# mc writes its settings to the home folder, which this user doesn't have.
ENV HOME=/tmp
EXPOSE 9000 9001
CMD ["minio", "server", "/data", "--console-address", ":9001"]