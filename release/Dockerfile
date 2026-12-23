# dist/ has the binaries
FROM alpine:3
ARG TARGETARCH

RUN addgroup -g 1000 uq \
    && adduser -u 1000 -G uq -s /bin/sh -h /home/uq -D uq \
    && install -d -o uq -g uq /workdir

COPY LICENSE dist/LICENSES.txt /usr/share/licenses/uq/
COPY dist/uq_linux_$TARGETARCH /usr/bin/uq

WORKDIR /workdir
USER uq
ENTRYPOINT ["/usr/bin/uq"]
