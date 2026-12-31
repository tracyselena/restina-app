#!/bin/sh
# Signs dist/Restina.dmg so installed copies will accept it as an update.
# Attach both files to the GitHub release.
set -e
cd "$(dirname "$0")"
KEY="${RESTINA_KEY:-$HOME/.restina-signing/private.pem}"
openssl dgst -sha256 -sign "$KEY" -out dist/Restina.dmg.sig dist/Restina.dmg
echo "Signed: dist/Restina.dmg.sig"
