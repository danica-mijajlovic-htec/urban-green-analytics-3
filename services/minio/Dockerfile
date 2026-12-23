# Build MinIO server and client from official source.
FROM golang:1.24 AS build

ARG MINIO_VERSION=RELEASE.2025-10-15T17-29-55Z
ARG MC_VERSION=RELEASE.2025-08-13T08-35-41Z

ENV CGO_ENABLED=0

RUN go install github.com/minio/minio@${MINIO_VERSION}
RUN go install github.com/minio/mc@${MC_VERSION}

FROM alpine:3.22

RUN apk add --no-cache ca-certificates

COPY --from=build /go/bin/minio /go/bin/mc /usr/local/bin/

COPY setup.sh /setup/setup.sh
COPY policies /setup/policies
COPY check.sh /setup/check.sh

EXPOSE 9000 9001

ENTRYPOINT ["minio"]
