# Used like yq's image: same user, folder and entry point. dist/ has the binaries.
FROM alpine:3
ARG TARGETARCH

RUN addgroup -g 1000 yq \
    && adduser -u 1000 -G yq -s /bin/sh -h /home/yq -D yq \
    && install -d -o yq -g yq /workdir \
    && ln -s byq /usr/bin/yq

COPY LICENSE dist/LICENSES.txt /usr/share/licenses/byq/
COPY dist/byq_linux_$TARGETARCH /usr/bin/byq

WORKDIR /workdir
USER yq
ENTRYPOINT ["/usr/bin/yq"]
