#!/usr/bin/env bash
# Lanca o walk_forward.py em segundo plano com o python da venv do WSL.
cd "$(dirname "$0")" || exit 1
PY=/home/israel/venvs/amazonia-ia/bin/python
[ -x "$PY" ] || { echo "python da venv nao encontrado: $PY"; exit 1; }
if pgrep -f "walk_forward.py" > /dev/null; then
  echo "walk_forward.py ja esta rodando:"; pgrep -af "walk_forward.py"; exit 1
fi
nohup "$PY" -u walk_forward.py > dados/walk_forward_log.txt 2>&1 &
PID=$!
sleep 20
if ps -o pid,etime,pcpu,stat,cmd -p "$PID"; then
  echo "ok: PID $PID"
  echo "acompanhar: tail -f dados/walk_forward_log.txt | grep --line-buffered -v -e LGBMDeprecationWarning -e eval_set"
else
  echo "o processo nao subiu; ultimas linhas do log:"; tail -n 15 dados/walk_forward_log.txt; exit 1
fi
