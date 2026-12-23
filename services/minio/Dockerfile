FROM golang:1.24.8-bookworm AS builder

ENV CGO_ENABLED=0
ENV GOTOOLCHAIN=local

RUN git clone --depth 1 --branch RELEASE.2025-10-15T17-29-55Z \
    https://github.com/minio/minio.git /src/minio

WORKDIR /src/minio

RUN go build -trimpath \
    -ldflags "$(go run buildscripts/gen-ldflags.go)" \
    -o /out/minio .

RUN git clone --depth 1 --branch RELEASE.2025-08-13T08-35-41Z \
    https://github.com/minio/mc.git /src/mc

WORKDIR /src/mc

RUN go build -trimpath \
    -ldflags "$(go run buildscripts/gen-ldflags.go)" \
    -o /out/mc .

FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /out/minio /usr/local/bin/minio
COPY --from=builder /out/mc /usr/local/bin/mc

COPY --from=builder /src/minio/LICENSE /usr/share/licenses/minio/LICENSE
COPY --from=builder /src/mc/LICENSE /usr/share/licenses/mc/LICENSE

ENTRYPOINT ["minio"]
