# Spark with the connectors for the data lake and Kafka. The jars are
# part of the image, so a job never downloads anything when it starts.
FROM apache/spark:4.0.2

ARG MAVEN=https://repo1.maven.org/maven2

# Reading Kafka from Spark.
ADD --chmod=644 \
    ${MAVEN}/org/apache/spark/spark-sql-kafka-0-10_2.13/4.0.2/spark-sql-kafka-0-10_2.13-4.0.2.jar \
    ${MAVEN}/org/apache/spark/spark-token-provider-kafka-0-10_2.13/4.0.2/spark-token-provider-kafka-0-10_2.13-4.0.2.jar \
    ${MAVEN}/org/apache/kafka/kafka-clients/3.9.0/kafka-clients-3.9.0.jar \
    ${MAVEN}/org/apache/commons/commons-pool2/2.12.1/commons-pool2-2.12.1.jar \
    /opt/spark/jars/

# Reading and writing the data lake: S3A and the AWS SDK it uses.
ADD --chmod=644 \
    ${MAVEN}/org/apache/hadoop/hadoop-aws/3.4.1/hadoop-aws-3.4.1.jar \
    ${MAVEN}/software/amazon/awssdk/bundle/2.29.52/bundle-2.29.52.jar \
    /opt/spark/jars/

# Lets Spark use the S3A committers, which don't rename files.
ADD --chmod=644 \
    ${MAVEN}/org/apache/spark/spark-hadoop-cloud_2.13/4.0.2/spark-hadoop-cloud_2.13-4.0.2.jar \
    /opt/spark/jars/

COPY spark-defaults.conf /opt/spark/conf/spark-defaults.conf

# Folders the cluster writes to: the logs of the executors and the
# events the history server reads.
USER root
RUN install -d -o spark -g spark /opt/spark/work /opt/spark/events
USER spark

WORKDIR /opt/spark
