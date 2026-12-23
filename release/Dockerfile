# Used like yq's image: same user, folder and entry point. dist/ has the binaries.
FROM alpine:3
ARG TARGETARCH

RUN addgroup -g 1000 yq \
    && adduser -u 1000 -G yq -s /bin/sh -h /home/yq -D yq \
    && install -d -o yq -g yq /workdir \
    && ln -s uq /usr/bin/yq

COPY LICENSE dist/LICENSES.txt /usr/share/licenses/uq/
COPY dist/uq_linux_$TARGETARCH /usr/bin/uq

WORKDIR /workdir
USER yq
ENTRYPOINT ["/usr/bin/yq"]
