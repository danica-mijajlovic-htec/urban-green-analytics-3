FROM apache/spark:4.0.2

USER root

# Install version-compatible Kafka and S3A connectors at build time.
RUN set -eu; \
    base_url="https://repo.maven.apache.org/maven2"; \
    for artifact in \
        org/apache/spark/spark-sql-kafka-0-10_2.13/4.0.2/spark-sql-kafka-0-10_2.13-4.0.2.jar \
        org/apache/spark/spark-token-provider-kafka-0-10_2.13/4.0.2/spark-token-provider-kafka-0-10_2.13-4.0.2.jar \
        org/apache/kafka/kafka-clients/3.9.0/kafka-clients-3.9.0.jar \
        org/apache/commons/commons-pool2/2.12.1/commons-pool2-2.12.1.jar \
        org/apache/hadoop/hadoop-aws/3.4.1/hadoop-aws-3.4.1.jar \
        software/amazon/awssdk/bundle/2.29.52/bundle-2.29.52.jar; \
    do \
        curl --fail --silent --show-error --location --retry 3 \
            "${base_url}/${artifact}" \
            --output "${SPARK_HOME}/jars/${artifact##*/}"; \
        chmod 644 "${SPARK_HOME}/jars/${artifact##*/}"; \
    done

USER spark
