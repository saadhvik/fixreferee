#!/usr/bin/env bash
# Photograph the designs: shoot.sh name width height [dark]
cd "$(dirname "$0")" && mkdir -p shots
D=$(pwd -W 2>/dev/null || pwd); T=$(mktemp -d); W=$(cygpath -m "$T")
EDGE="/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
OUT="$1-$2${4:+-$4}"
printf '<body style="margin:0"><iframe src="file:///%s/%s.html" style="border:0;width:%spx;height:%spx;display:block"></iframe>' "$D" "$1" "$2" "$3" > "$T/f.html"
"$EDGE" --headless=new --disable-gpu --hide-scrollbars --allow-file-access-from-files --user-data-dir="$W/p" ${4:+--blink-settings=preferredColorScheme=0} --window-size="$(( $2 < 600 ? 600 : $2 )),$(( $3 + 100 ))" --screenshot="$D/shots/$OUT.png" "file:///$W/f.html" >/dev/null 2>&1
rm -rf "$T"
python -c "
from PIL import Image;import sys
p=sys.argv[1];i=Image.open(p).crop((0,0,int(sys.argv[2]),int(sys.argv[3])));i.save(p,optimize=True)" "shots/$OUT.png" "$2" "$3" 2>/dev/null || echo "no crop $OUT"
