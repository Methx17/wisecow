FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash \
        cowsay \
        fortune-mod \
        fortunes-min \
        netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

# cowsay and fortune install under /usr/games
ENV PATH="/usr/games:${PATH}"

WORKDIR /app
COPY wisecow.sh /app/wisecow.sh
RUN sed -i 's/\r$//' /app/wisecow.sh \
    && chmod 755 /app/wisecow.sh \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin wisecow \
    && chown -R wisecow:wisecow /app

USER wisecow

EXPOSE 4499

CMD ["./wisecow.sh"]
