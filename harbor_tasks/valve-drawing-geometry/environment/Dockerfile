FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN apt-get update \
    && apt-get install -y --no-install-recommends freecad-python3=1.0.0+dfsg-8+deb13u3 poppler-utils \
    && rm -rf /var/lib/apt/lists/* \
    && module="$(find /usr/lib -name FreeCAD.so -print -quit)" \
    && test -n "$module" \
    && mkdir -p /opt/agent-gym-cad \
    && ln -s "$(dirname "$module")" /opt/agent-gym-cad/lib
ENV PYTHONPATH=/opt/agent-gym-cad/lib QT_QPA_PLATFORM=offscreen
RUN /usr/bin/python3 -c 'import FreeCAD, Part; assert Part.makeBox(1, 2, 3).Volume == 6'
WORKDIR /workspace
COPY workspace/ /workspace/
