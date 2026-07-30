FROM debian:bookworm-slim

ARG DHALL_HASKELL_VERSION=1.42.2
ARG DHALL_JSON_VERSION=1.7.12

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bzip2 \
        ca-certificates \
        curl \
        make \
        nodejs \
        python3 \
    && curl --fail --location --silent \
        "https://github.com/dhall-lang/dhall-haskell/releases/download/${DHALL_HASKELL_VERSION}/dhall-json-${DHALL_JSON_VERSION}-x86_64-linux.tar.bz2" \
        | tar --extract --bzip2 --file - --directory /usr/local \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . .

RUN make check

EXPOSE 3000
ENV PORT=3000
CMD ["make", "run"]
