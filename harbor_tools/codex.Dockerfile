FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS binaries
WORKDIR /release
COPY codex-x86_64-unknown-linux-musl.tar.gz ripgrep-15.1.0-x86_64-unknown-linux-musl.tar.gz ./
RUN printf '%s\n' \
      '9af4d751fce183faedea629437d5252dbf458eeb04130cf4f97be844621ea985  codex-x86_64-unknown-linux-musl.tar.gz' \
      '1c9297be4a084eea7ecaedf93eb03d058d6faae29bbc57ecdaf5063921491599  ripgrep-15.1.0-x86_64-unknown-linux-musl.tar.gz' \
      | sha256sum -c - \
    && tar -xzf codex-x86_64-unknown-linux-musl.tar.gz \
    && tar -xzf ripgrep-15.1.0-x86_64-unknown-linux-musl.tar.gz \
    && install -m 755 codex-x86_64-unknown-linux-musl /usr/local/bin/codex \
    && install -m 755 ripgrep-15.1.0-x86_64-unknown-linux-musl/rg /usr/local/bin/rg

FROM binaries AS helpers
COPY codex-code-mode-host-x86_64-unknown-linux-musl.tar.gz codex-exec-server-x86_64-unknown-linux-musl.tar.gz ./
RUN printf '%s\n' \
      'cbed6a8d25e8268792b757767fbc76d4c62e84bcf8ee4a63f97547f0de3aaceb  codex-code-mode-host-x86_64-unknown-linux-musl.tar.gz' \
      '96709e8cecc01c97369ba24d2adac7a528b3580c22f8966fa4cda701048abcde  codex-exec-server-x86_64-unknown-linux-musl.tar.gz' \
      | sha256sum -c - \
    && tar -xzf codex-code-mode-host-x86_64-unknown-linux-musl.tar.gz \
    && tar -xzf codex-exec-server-x86_64-unknown-linux-musl.tar.gz \
    && install -m 755 codex-code-mode-host-x86_64-unknown-linux-musl /usr/local/bin/codex-code-mode-host \
    && install -m 755 codex-exec-server-x86_64-unknown-linux-musl /usr/local/bin/codex-exec-server

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
COPY --from=binaries /usr/local/bin/codex /usr/local/bin/rg /usr/local/bin/
COPY --from=helpers /usr/local/bin/codex-code-mode-host /usr/local/bin/codex-exec-server /usr/local/bin/
RUN codex --version && rg --version
