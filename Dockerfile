FROM python:3.12-slim AS demo
WORKDIR /seed
COPY scripts/generate_cdr.py /generate_cdr.py
RUN python /generate_cdr.py --output /seed/data --files 8 --total-size 8MiB

FROM eclipse-temurin:17-jdk-jammy AS build
WORKDIR /app
COPY src/ src/
RUN mkdir -p build/classes && find src -name '*.java' > sources.txt \
    && javac --release 17 -encoding UTF-8 -Xlint:all -Werror \
       -d build/classes @sources.txt

FROM eclipse-temurin:17-jre-jammy
WORKDIR /app
RUN groupadd --gid 10001 lsdfms \
    && useradd --uid 10001 --gid lsdfms --no-create-home lsdfms \
    && mkdir -p /app/data && chown lsdfms:lsdfms /app/data
COPY --from=build /app/build/classes/ build/classes/
COPY --from=demo /seed/data/ /opt/lsdfms-demo/
COPY web/ web/
COPY scripts/docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod 755 /app/docker-entrypoint.sh
ENV PORT=8080 DATA_DIR=/app/data INIT_DEMO=true JAVA_TOOL_OPTIONS="-Xmx256m"
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/app/docker-entrypoint.sh"]
