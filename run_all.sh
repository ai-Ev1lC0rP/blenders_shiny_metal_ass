#!/usr/bin/env bash
# Soup to nuts, headless. Uses "blender" if it is on PATH, otherwise the pip bpy module (python3).
# Usage: ./run_all.sh            quick preview quality
#        QUALITY=final ./run_all.sh   full-quality stills and a 22 s film (slow on a CPU)
set -euo pipefail
cd "$(dirname "$0")"
if command -v blender >/dev/null 2>&1; then RUN=(blender -b --python-exit-code 1 -P); SEP=(--); else RUN=(python3); SEP=(); fi
bl() { local script=$1; shift; "${RUN[@]}" "$script" "${SEP[@]}" "$@"; }

if [ "${QUALITY:-preview}" = "final" ]; then RES=1920x1080; SAMPLES=256; SECONDS_=22; else RES=960x540; SAMPLES=24; SECONDS_=5; fi

echo "== Step 2: check the numbers";        python3 tools/check_parts.py
echo "== Step 3: build (single and twin)";  bl blender/build_engine.py; bl blender/build_engine.py --twin --out out/engine_twin.blend
echo "== Step 4: check the build";          bl blender/assembly_check.py
echo "== Step 4: views for the judges";     bl blender/scene_render.py --mode views --res "$RES" --samples "$SAMPLES"
echo "== Step 5: hero still and film";      bl blender/scene_render.py --blend out/engine_twin.blend --mode still --res "$RES" --samples "$SAMPLES"
bl blender/scene_render.py --blend out/engine_twin.blend --mode film --seconds "$SECONDS_" --res "$RES" --samples "$SAMPLES"
echo "== Step 6: to the web";               bl blender/export_web.py
python3 -c "from PIL import Image; Image.open('renders/hero_twin.png').convert('RGB').save('web/assets/hero.jpg', quality=88)"
[ -f renders/film.mp4 ] && cp renders/film.mp4 web/assets/film.mp4
echo "Done. Serve the page with:  python3 -m http.server 8000 --directory web   then open http://localhost:8000"
