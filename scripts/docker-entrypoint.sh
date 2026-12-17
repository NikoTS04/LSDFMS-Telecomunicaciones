#!/bin/sh
set -eu

DATA_DIR=${DATA_DIR:-/app/data}
mkdir -p "$DATA_DIR"
if [ -e "$DATA_DIR/.lsdfms-initializing" ]; then
    echo "Inicialización incompleta en $DATA_DIR; revise los datos antes de reiniciar." >&2
    exit 1
fi

# No copiar sobre datasets, índices o marcadores existentes, ni siquiera tras un fallo.
if [ -z "$(find "$DATA_DIR" -mindepth 1 ! -name .gitkeep -print -quit)" ]; then
    if [ "${INIT_DEMO:-true}" = true ]; then
        touch "$DATA_DIR/.lsdfms-initializing"
        cp /opt/lsdfms-demo/* "$DATA_DIR/"
        rm "$DATA_DIR/.lsdfms-initializing"
    fi
fi

exec java -cp /app/build/classes com.hpc.lsdfms.Main serve "$DATA_DIR" \
    --host 0.0.0.0 --port "${PORT:-8080}" --web /app/web "$@"
