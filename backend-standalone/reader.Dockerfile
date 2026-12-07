FROM node:26-bookworm-slim@sha256:c54438ba7af5c051f986abcbd084d07111a0c442343f3c27941806a4dddcb57c AS renderer
WORKDIR /src
COPY frontend-react/package*.json ./
RUN npm ci
COPY frontend-react/ ./
RUN npm run build

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY backend-standalone/reader-requirements.lock .
RUN pip install --no-cache-dir -r reader-requirements.lock && useradd -m reader && mkdir /data && chown reader /data
COPY backend-standalone/reader_service.py backend-standalone/library_admin.py ./
COPY backend-standalone/library ./library
COPY backend-standalone/providers ./providers
COPY --from=renderer /src/dist /app/web
USER reader
ENV STORY_HOSTED=1 STORY_LIBRARY=/data STORY_STATIC=/app/web
VOLUME /data
EXPOSE 8000
CMD ["uvicorn","reader_service:app","--host","0.0.0.0","--port","8000","--no-access-log"]
