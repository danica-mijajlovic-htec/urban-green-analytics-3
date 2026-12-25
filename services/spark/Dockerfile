FROM apache/spark:4.0.2

ADD --chmod=644 --checksum=sha256:faa232c017b0cb4480c14643eb82abf6d0cac4b4d032059bf999b9246d045eb6 \
    https://repo1.maven.org/maven2/org/apache/spark/spark-sql-kafka-0-10_2.13/4.0.2/spark-sql-kafka-0-10_2.13-4.0.2.jar /opt/spark/jars/
ADD --chmod=644 --checksum=sha256:cc5ccc2f8d0d600cb1c356f3de21fb8b21cfaae16e73e350f4fd25a2d727a7ce \
    https://repo1.maven.org/maven2/org/apache/spark/spark-token-provider-kafka-0-10_2.13/4.0.2/spark-token-provider-kafka-0-10_2.13-4.0.2.jar /opt/spark/jars/
ADD --chmod=644 --checksum=sha256:15c1e137f2c2c94398e27abc4060a03b6bde10bf9fac15e8f70c02320b202f18 \
    https://repo1.maven.org/maven2/org/apache/kafka/kafka-clients/3.9.0/kafka-clients-3.9.0.jar /opt/spark/jars/
ADD --chmod=644 --checksum=sha256:5273c8bc8c0dca2211175c0d27efbd7228efae99689aac001a8e1ef8e872e9ef \
    https://repo1.maven.org/maven2/org/apache/commons/commons-pool2/2.12.1/commons-pool2-2.12.1.jar /opt/spark/jars/
ADD --chmod=644 --checksum=sha256:01334a07e179cae2b7e251f24857f11e3759108c9d6a79dcbe362a4295227da2 \
    https://repo1.maven.org/maven2/org/apache/hadoop/hadoop-aws/3.4.1/hadoop-aws-3.4.1.jar /opt/spark/jars/
ADD --chmod=644 --checksum=sha256:62638f33045690c6bc5e496b54b0b2e89a9ad38cbedacdf6e017fea6bc85f55c \
    https://repo1.maven.org/maven2/software/amazon/awssdk/bundle/2.29.52/bundle-2.29.52.jar /opt/spark/jars/
ADD --chmod=644 --checksum=sha256:c5d41a2fabf5d74b0b1082f7e7c22f1dd0e180126db507c2be5916224b4fe247 \
    https://repo1.maven.org/maven2/org/apache/spark/spark-hadoop-cloud_2.13/4.0.2/spark-hadoop-cloud_2.13-4.0.2.jar /opt/spark/jars/

COPY spark-defaults.conf /opt/spark/conf/