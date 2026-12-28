#!/bin/zsh
set -e
cd "$(dirname "$0")"
export UV_CACHE_DIR="$PWD/.uv-cache"
export PIP_CACHE_DIR="$PWD/.pip-cache"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
if ! command -v uv >/dev/null; then
  echo "Не найден uv. Установите Python 3.11 и uv или следуйте README."
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  uv venv --python 3.11 .venv
fi
uv pip install --python .venv/bin/python pip presidio-analyzer presidio-anonymizer
.venv/bin/python -m spacy download ru_core_news_sm
.venv/bin/python -c 'from privacy import PrivacyEngine; e=PrivacyEngine(); print(e.status()); assert e.analyzer is not None, "Presidio не активирован"'
echo "Готово. Остановите ранее запущенную лабораторию и повторно запустите Запустить.command."
