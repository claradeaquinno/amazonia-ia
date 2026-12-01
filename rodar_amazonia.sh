#!/usr/bin/env bash
# Fase A (pesos de garimpo e queimada) e depois Fase B (grade e rotulos da Amazonia), em segundo plano.
cd "$(dirname "$0")" || exit 1
PY=/home/israel/venvs/amazonia-ia/bin/python
if pgrep -f "salvar_modelos_extra.py|rotulos_amazonia.py" > /dev/null; then
  echo "ja esta rodando:"; pgrep -af "salvar_modelos_extra.py|rotulos_amazonia.py"; exit 1
fi
nohup bash -c "$PY -u salvar_modelos_extra.py && $PY -u rotulos_amazonia.py" >> dados/amazonia_log.txt 2>&1 &
sleep 20
ps -o pid,etime,pcpu,cmd -p $! || { echo "nao subiu; ultimas linhas:"; tail -n 15 dados/amazonia_log.txt; exit 1; }
echo "ok: PID $!  |  acompanhar: tail -f dados/amazonia_log.txt | grep --line-buffered -v -e LGBMDeprecationWarning -e eval_set"
