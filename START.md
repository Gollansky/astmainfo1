# Локальный запуск astma-info на macOS

Команды выполняются в папке `astma-info`. Если проект лежит на рабочем столе, войдите в него командой `cd ~/Desktop/astma-info`. Откройте два окна Терминала, если запускаете сервер Ollama вручную.

## 1. Проверьте Python и Ollama

В Терминале проверьте, установлен ли Python 3.12.

```bash
python3.12 --version
```

Если Python 3.12 отсутствует, установите его через Homebrew. [Установка Homebrew](https://brew.sh/) · [Python 3.12](https://formulae.brew.sh/formula/python@3.12)

```bash
brew install python@3.12
```

## 2. Запустите Ollama и загрузите модели

Для новой установки скачайте официальное приложение `Ollama.dmg`, перенесите Ollama в «Программы» и откройте его. Приложение запускает локальный сервер. Если Ollama уже установлена, проверьте сервер командой `ollama list`. Для ручного запуска через CLI выполните `ollama serve` и оставьте это окно открытым. [Скачать Ollama для macOS](https://ollama.com/download/mac) · [Команды Ollama](https://docs.ollama.com/cli)

```bash
ollama serve
```

Откройте второе окно Терминала, если сервер занимает первое. Если модели уже есть в выводе `ollama list`, переходите к шагу 3.

```bash
ollama pull qwen2.5:3b
ollama pull embeddinggemma
ollama list
```

В таблице должны быть `qwen2.5:3b` и `embeddinggemma:latest`.

## 3. Установите зависимости проекта

Продолжайте в окне для команд проекта. Подставьте путь к своей папке `astma-info`.

```bash
cd /Users/vladimirelhin/Documents/fleet/astma-info
python3.12 -m venv .venv-local
source .venv-local/bin/activate
python -m pip --isolated install --index-url https://pypi.org/simple --no-cache-dir --only-binary=numpy -r requirements.txt
python -c 'import numpy; print("NumPy", numpy.__version__, "OK")'
```

Переходите к шагу 4 после строки `NumPy … OK`. Создавайте `.venv-local` на Mac, с которого запускаете проект. Если macOS показывает предупреждение о `_multiarray_umath…darwin.so`, закройте окно и вернитесь к проверке импорта в Терминале. Файл загружает сам Python при импорте NumPy. [Установка NumPy](https://numpy.org/install/) · [Предупреждения macOS](https://support.apple.com/en-us/102445)

## 4. Соберите и проверьте индекс Qdrant

```bash
python -m astma_info.index build_index
```

Команда читает готовые русские переводы из `corpus/text/`, строит эмбеддинги через Ollama и сохраняет индекс в `.runtime/vectors`. На текущем корпусе ожидается строка `Проиндексировано фрагментов: 985`.

```bash
python -m astma_info.index search 'Чего стоит избегать при астме, если рядом курят?'
```

Проверьте, что в результатах есть `HOME-01` и `HOME-01-OLD`. У `HOME-01-OLD` должна быть отметка «архив».

## 5. Запустите Streamlit

```bash
ASTMA_INFO_SOURCE_MODE=live python -m streamlit run app.py \
  --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Откройте [чат в браузере](http://127.0.0.1:8501), когда в терминале появится адрес. В режиме `live` приложение использует публичные API Europe PMC и DOAJ без ключей. Для автономной демонстрации замените `live` на `snapshot` в команде запуска. [Запуск Streamlit](https://docs.streamlit.io/develop/concepts/architecture/run-your-app)

## 6. Проверьте работу в браузере

Используйте кнопки в боковой панели **Демо**.

| Кнопка | Ожидаемый результат |
|---|---|
| **Физическая активность** | Ответ с цитатой `ACT-01`. Вкладка **Фрагменты** показывает источник, год и ссылку на страницу PDF. |
| **Действующая и старая версии** | Ответ с `HOME-01`. Фрагмент `HOME-01-OLD` виден во вкладке **Фрагменты** с пометкой «архив». |
| **Пикфлоуметрия · MCP** | Строка `PEF-014`, показание `385 л/мин` и `87,5%` от личного лучшего значения. Во вкладке **Трасса** видны выбор маршрута `peak_flow` моделью и оба вызова MCP. |
| **Поиск в каталогах** | Последовательно нажмите **Разрешить один вызов** дважды. Справа видны статусы Europe PMC и DOAJ, а найденные карточки содержат ссылки на публикации. В режиме `snapshot` появится пометка «учебный снимок». |
| **Тревожный признак** | Цикл останавливается на `screen`. Интерфейс показывает причину остановки без справочного ответа. |

Чтобы остановить чат, нажмите `Ctrl+C` в окне Streamlit. При следующем запуске перейдите в папку проекта, выполните `source .venv-local/bin/activate` и повторите шаг 5 при работающем Ollama. После правок корпуса остановите Streamlit, повторите шаг 4 и снова запустите чат.

Если порт `8501` занят, замените `--server.port 8501` на `--server.port 8502` и откройте [чат на порте 8502](http://127.0.0.1:8502). Если Qdrant сообщает, что `.runtime/vectors` уже используется, остановите предыдущий экземпляр Streamlit перед сборкой индекса или запуском нового экземпляра.

## Если Ollama сообщает `wrong number of tensors`

Строка `expected 316, got 314` при загрузке `embeddinggemma` означает, что запущенный `llama-server` не применил преобразование формата модели. В таком случае остановите `ollama serve` через `Ctrl+C` и откройте официальное приложение Ollama из «Программ». Оно использует модели из `~/.ollama`. После запуска приложения повторите проверку поиска из шага 4, затем запускайте Streamlit. [Совместимость EmbeddingGemma в Ollama](https://github.com/ollama/ollama/blob/v0.40.19/llama/compat/README.md#supported-transformations) · [Установка Ollama на macOS](https://docs.ollama.com/macos)
