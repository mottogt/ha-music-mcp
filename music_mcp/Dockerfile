FROM python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS build
WORKDIR /app
RUN pip install --no-cache-dir uv
ADD https://codeload.github.com/shuricksumy/MCP-MusicAssistant/tar.gz/8af42e564e0f2421f58c31b01afa1c3b85c6d475 /tmp/upstream.tar.gz
RUN tar -xzf /tmp/upstream.tar.gz --strip-components=1
COPY apply_patch.py resolver.py ./
RUN python apply_patch.py && uv sync --frozen --no-dev --no-editable
COPY bridge.py voice.py test_bridge.py test_voice.py test_resolver.py ./
RUN .venv/bin/python -m unittest -v test_bridge test_voice test_resolver
FROM python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY start.py bridge.py voice.py /app/
RUN sed -i -e 's|/app/.venv/bin/music-assistant-mcp|/app/voice.py|' -e '/^    proc = subprocess.Popen/i\    env["DEFAULT_PLAYER_ALIASES"] = opts.get("default_player_aliases") or ""' start.py && grep -q DEFAULT_PLAYER_ALIASES start.py && python -m py_compile start.py && chmod 755 voice.py
EXPOSE 8005
CMD ["python", "-u", "/app/start.py"]
