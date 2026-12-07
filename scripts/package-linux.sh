#!/usr/bin/env bash
# Build using a relocatable uv CPython and the pinned upstream Electron Linux archive.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
zipfile=${ELECTRON_ZIP:-"$HOME/.cache/electron/9197c7fdd9303b7f3d5692b44665ce5f9d22c1fc811f41cddfc7084c13046537/electron-v45.6.0-linux-x64.zip"}
printf '%s  %s\n' eff2a0a09060c5ab97420a0bcc00d23c43e704553f13d5d4407a42ffad6ac772 "$zipfile" | sha256sum --check
pybase=$(.venv/bin/python -c 'import sys;print(sys.base_prefix)')
site=$(.venv/bin/python -c 'import sysconfig;print(sysconfig.get_path("purelib"))')
[[ -f "$pybase/lib/libpython3.12.so.1.0" && -f "$site/fastapi/__init__.py" ]]
(cd frontend-react && npm run build)
mkdir -p release
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
dest="$stage/story-alternator"
unzip -q "$zipfile" -d "$dest"
mv "$dest/electron" "$dest/story-alternator"
service="$dest/resources/service"
mkdir -p "$service/backend" "$dest/resources/app"
cp desktop/{main.cjs,package.json} "$dest/resources/app/"
cp -a "$pybase" "$service/python"
cp -a "$site/." "$service/python/lib/python3.12/site-packages/"
cp -r backend-standalone/{reader_service.py,library_admin.py,library,providers} "$service/backend/"
cp -r frontend-react/dist "$service/web"
PYTHONHOME="$service/python" "$service/python/bin/python3" -c 'import fastapi,uvicorn,httpx,multipart'
tar -czf "$stage/archive.tar.gz" -C "$stage" story-alternator
mv "$stage/archive.tar.gz" release/story-alternator-linux-x64.tar.gz
(cd release && sha256sum story-alternator-linux-x64.tar.gz > story-alternator-linux-x64.sha256)
