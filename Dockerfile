# Prebuilt Neo4j image with the Night Watch dog graph inside.
#
# Build (needs release-assets/neo4j.dump, which is not in git; see README):
#   docker build -t ghcr.io/arielecamara/night-watch-kg:v1.0.0 .
# Run (set your own password at run time; nothing secret is baked into the image):
#   docker run -d --name night-watch-kg -p 127.0.0.1:7474:7474 -p 127.0.0.1:7687:7687 \
#     -e NEO4J_AUTH=neo4j/<your-password> ghcr.io/arielecamara/night-watch-kg:v1.0.0
#
# The base image declares VOLUME /data, so the graph is loaded into /var/lib/neo4j/graph-data
# instead and server.directories.data points there. The dump stays in the builder stage only.

ARG NEO4J_IMAGE=neo4j:5.26.34-community@sha256:0bf0ec1c55ca60ea3841fe33615921909b3dd355cd77c1f37ef121fb7192cc88

FROM ${NEO4J_IMAGE} AS builder
COPY --chown=neo4j:neo4j release-assets/neo4j.dump /tmp/dump/neo4j.dump
USER neo4j
RUN printf 'server.directories.data=/tmp/graph-data\n' > /tmp/load.conf \
 && neo4j-admin database load neo4j --from-path=/tmp/dump --additional-config=/tmp/load.conf \
 && rm -rf /tmp/graph-data/dbms /tmp/graph-data/databases/system /tmp/graph-data/transactions/system

FROM ${NEO4J_IMAGE}
LABEL org.opencontainers.image.title="night-watch-kg" \
      org.opencontainers.image.description="Neo4j 5.26 Community with the Night Watch dog knowledge graph preloaded" \
      org.opencontainers.image.source="https://github.com/arielecamara/night-watch-kg" \
      org.opencontainers.image.licenses="EUPL-1.2" \
      org.opencontainers.image.version="1.0.0"
ENV NEO4J_server_directories_data=/var/lib/neo4j/graph-data
COPY --from=builder --chown=neo4j:neo4j /tmp/graph-data /var/lib/neo4j/graph-data
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=30 \
  CMD wget --no-verbose --tries=1 --spider http://localhost:7474 || exit 1
