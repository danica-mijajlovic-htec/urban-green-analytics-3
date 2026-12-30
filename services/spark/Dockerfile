FROM apache/spark:4.0.2

ARG MAVEN=https://repo1.maven.org/maven2

# Kafka connector
ADD --chmod=644 ${MAVEN}/org/apache/spark/spark-sql-kafka-0-10_2.13/4.0.2/spark-sql-kafka-0-10_2.13-4.0.2.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/org/apache/spark/spark-token-provider-kafka-0-10_2.13/4.0.2/spark-token-provider-kafka-0-10_2.13-4.0.2.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/org/apache/kafka/kafka-clients/3.9.0/kafka-clients-3.9.0.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/org/apache/commons/commons-pool2/2.12.1/commons-pool2-2.12.1.jar /opt/spark/jars/

# S3A
ADD --chmod=644 ${MAVEN}/org/apache/hadoop/hadoop-aws/3.4.1/hadoop-aws-3.4.1.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/software/amazon/awssdk/bundle/2.29.52/bundle-2.29.52.jar /opt/spark/jars/

ADD --chmod=644 ${MAVEN}/org/apache/spark/spark-hadoop-cloud_2.13/4.0.2/spark-hadoop-cloud_2.13-4.0.2.jar /opt/spark/jars/
COPY spark-defaults.conf /opt/spark/conf/spark-defaults.conf

# boto3 does the server-side copy when publishing.
# The recovery folder must belong to spark or its volume is owned by root.
USER root
RUN pip3 install --no-cache-dir boto3==1.45.9 \
    && mkdir /opt/spark/recovery && chown spark:spark /opt/spark/recovery
USER spark
