FROM ghcr.io/coollabsio/minio:RELEASE.2025-10-15T17-29-55Z@sha256:69b55a1c1c5dc285ce04db96689f5b2102317fc77a50680a1874ca6efd1c87f9
COPY setup.sh /setup/setup.sh
COPY policies /setup/policies
COPY check.sh /setup/check.sh
ENTRYPOINT ["/bin/sh", "/setup/setup.sh"]
