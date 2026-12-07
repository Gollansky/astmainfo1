# Развёртывание astma-info с локальной моделью

Локально Ollama обслуживает две модели. `qwen2.5:3b` выбирает маршрут вопроса и подбирает цитаты для ответа, а `embeddinggemma` строит векторы. Streamlit запускает веб-чат. Qdrant хранит индекс в каталоге проекта, а два инструмента MCP запускаются приложением как дочерний процесс.

## 1. Установите Python и Ollama на Mac

Для запуска проверен Python 3.12. Проверьте его в терминале.

~~~bash
python3.12 --version
~~~

Если его нет, установите Python 3.12 через официальный установщик или Homebrew. Git потребуется для подготовки отдельного репозитория и установки официального валидатора скиллов. Под модели зарезервируйте около 3 ГБ на диске и дополнительное место для зависимостей. [Загрузки Python](https://www.python.org/downloads/) · [Ollama для macOS](https://ollama.com/download/mac)

Откройте приложение Ollama или запустите сервер в первом терминале.

~~~bash
ollama serve
~~~

Если появляется сообщение о занятом порте, проверьте существующий сервер командой `ollama list`. Когда он доступен, используйте его. Оставьте сервер запущенным на время работы чата.

Во втором терминале загрузите обе модели и проверьте их наличие.

~~~bash
ollama pull qwen2.5:3b
ollama pull embeddinggemma
ollama list
curl -fsS http://127.0.0.1:11434/api/tags
~~~

В выводе должны быть `qwen2.5:3b` и `embeddinggemma`. После загрузки модели выполняются локально. [Qwen2.5](https://ollama.com/library/qwen2.5:3b) · [EmbeddingGemma](https://ollama.com/library/embeddinggemma) · [FAQ Ollama](https://docs.ollama.com/faq)

## 2. Установите зависимости и соберите индекс

Во втором терминале перейдите в каталог проекта. После клонирования отдельного репозитория используйте путь к клону.

~~~bash
cd /Users/vladimirelhin/Documents/fleet/astma-info
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m astma_info.index build_index
~~~

Команда читает готовые переводы PDF из `corpus/text/*.txt`, отправляет фрагменты в локальную EmbeddingGemma и печатает число записей и путь к индексу. Шаг подготовки PDF уже выполнен. Индекс сохраняется в `.runtime/vectors`, трассы — в `.runtime/traces`. Для другого каталога задайте `ASTMA_INFO_RUNTIME_DIR` до запуска приложения. Чтобы пересобрать индекс после правок корпуса, остановите Streamlit, выполните `build_index` и снова запустите Streamlit.

Проверьте поиск на вопросе с архивной редакцией.

~~~bash
python -m astma_info.index search 'Чего стоит избегать при астме, если рядом курят?' --threshold 0.55 --limit 6
~~~

В списке должны быть `HOME-01` и `HOME-01-OLD`, последний с пометкой «архив». Для поиска по всем абзацам переводов добавьте `--full-text`.

## 3. Запустите веб-чат локально

Запустите приложение в режиме живого поиска. Europe PMC и DOAJ доступны через публичные API без ключей. [Europe PMC REST API](https://dev.europepmc.org/RestfulWebService) · [DOAJ API](https://doaj.org/api/docs)

~~~bash
ASTMA_INFO_SOURCE_MODE=live python -m streamlit run app.py --server.address 127.0.0.1
~~~

Откройте [локальный чат](http://127.0.0.1:8501). В меню **Демо** последовательно запустите «Физическая активность», «Действующая и старая версии» и «Пикфлоуметрия · MCP». Проверьте цитату, архивный фрагмент, запись `PEF-014` и результат `87,5%`. В «Поиске в каталогах» подтвердите вызовы Europe PMC и DOAJ и проверьте ссылки на найденные публикации. Контрольные вопросы и план защиты находятся в [README](README.md).

Для автономной демонстрации сохранённых учебных карточек запустите режим `snapshot`.

~~~bash
ASTMA_INFO_SOURCE_MODE=snapshot python -m streamlit run app.py --server.address 127.0.0.1
~~~

При занятом порте Streamlit можно добавить `--server.port 8502` и открыть `http://127.0.0.1:8502`. Для завершения работы нажмите Ctrl+C в терминале Streamlit. [Запуск Streamlit](https://docs.streamlit.io/develop/concepts/architecture/run-your-app)

## 4. Подготовьте отдельный репозиторий

Если проект уже на GitHub, откройте там ветку, которую выбрали в Streamlit. Проверьте структуру репозитория.

~~~text
app.py
requirements.txt
permissions.json
astma_info/
skills/
corpus/articles.yml
corpus/text/price-2025-ru.txt
corpus/text/sina-2024-ru.txt
corpus/text/sina-2021-ru.txt
data/peak_flow_readings.csv
data/source_snapshot.json
.streamlit/config.toml
~~~

При запуске Community Cloud скачивает файлы выбранной ветки и создаёт Python-окружение из `requirements.txt`. Готовые переводы `.txt` и CSV с замерами должны быть в репозитории. Локальные окружения `.venv` и `.venv-local`, индекс `.runtime`, исходные PDF и файлы `.env` и `.streamlit/secrets.toml` хранятся вне репозитория. [Структура проекта в Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization)

Для новой публикации из рабочего каталога `astma-info` скопируйте проект в отдельную пустую папку. В примере это `~/Documents/astma-info`.

~~~bash
mkdir -p ~/Documents/astma-info
rsync -a --exclude='.git/' --exclude='.venv/' --exclude='.venv-local/' --exclude='.runtime/' \
  --exclude='.env' --exclude='secrets.toml' --exclude='__pycache__/' \
  --exclude='.pytest_cache/' --exclude='/corpus/originals/' ./ ~/Documents/astma-info/
cd ~/Documents/astma-info
git init -b main
git add .
git status --short
git commit -m "Build asthma reference prototype" \
  -m "Add the cited corpus, local MCP tools, and deployment guide."
~~~

Создайте пустой репозиторий на GitHub. Замените `YOUR_ACCOUNT` на имя владельца и выполните команды для публикации.

~~~bash
git remote add origin https://github.com/YOUR_ACCOUNT/astma-info.git
git push -u origin main
~~~

Откройте опубликованную ветку `main` на GitHub и сверьте её с деревом файлов выше. Если приложение уже привязано к вашему репозиторию и ветке, продолжайте с настройки Ollama.

## 5. Получите ссылку Streamlit Community Cloud

Community Cloud запускает веб-чат, Qdrant и MCP-сервер из репозитория. **Ollama с обеими моделями работает на Mac.** Если `OLLAMA_URL` не задан в Secrets, проект обращается к `127.0.0.1:11434` на сервере Streamlit. При ошибке на шаге `search` или `compose` проверьте, что приложение получает HTTPS-адрес туннеля из шага 5.3. При ошибке на шаге MCP переходите к разделу 6.

### 5.1. Проверьте Ollama на Mac

Откройте Ollama на Mac, где скачаны обе модели. Выполните команды в Терминале на этом Mac.

~~~bash
ollama list
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' \
  -d '{"model":"embeddinggemma","input":"проверка"}' \
  http://127.0.0.1:11434/api/embed
~~~

В списке должны быть `qwen2.5:3b` и `embeddinggemma`, а запрос должен вернуть `HTTP 200`. При ошибке сначала проверьте локальный запуск по [START.md](START.md), включая раздел про `wrong number of tensors`.

### 5.2. Создайте защищённый HTTPS-туннель на Mac

Установите ngrok. В панели ngrok найдите свой **Authtoken** и подставьте его вместо `PASTE_YOUR_NGROK_AUTHTOKEN` в Терминале. [Установка ngrok](https://ngrok.com/docs/start) · [Панель ngrok](https://dashboard.ngrok.com/get-started/your-authtoken)

~~~bash
brew install ngrok
ngrok config add-authtoken 'PASTE_YOUR_NGROK_AUTHTOKEN'
~~~

Создайте отдельный пароль для доступа Streamlit к Ollama. Скопируйте результат `openssl rand` и используйте его в политике ngrok и в Secrets Streamlit. Authtoken нужен для входа агента ngrok в свой аккаунт. Пароль нужен для доступа к API через туннель.

~~~bash
openssl rand -hex 24
mkdir -p ~/.config/astma-info
nano ~/.config/astma-info/ollama-policy.yml
~~~

Вставьте следующий YAML в `nano` и замените `PASTE_YOUR_GENERATED_PASSWORD` на созданный пароль. Для сохранения нажмите `Ctrl+O`, `Enter`, затем `Ctrl+X` для выхода.

~~~yaml
on_http_request:
  - actions:
      - type: basic-auth
        config:
          credentials:
            - "astma-info:PASTE_YOUR_GENERATED_PASSWORD"
  - expressions:
      - 'req.method != "POST" || !(req.url.path in ["/api/embed", "/api/chat"])'
    actions:
      - type: custom-response
        config:
          status_code: 404
          body: "Not found"
  - actions:
      - type: add-headers
        config:
          headers:
            host: "localhost:11434"
~~~

Политика принимает аутентифицированные POST-запросы к маршрутам эмбеддингов и чата и передаёт Ollama ожидаемый заголовок `Host`. Запустите туннель и оставьте окно Терминала открытым. [HTTP Basic Auth](https://ngrok.com/docs/traffic-policy/actions/basic-auth) · [Заголовок Host](https://ngrok.com/docs/traffic-policy/actions/add-headers) · [Ollama и ngrok](https://docs.ollama.com/faq#how-can-i-use-ollama-with-ngrok)

~~~bash
chmod 600 ~/.config/astma-info/ollama-policy.yml
ngrok http 127.0.0.1:11434 \
  --traffic-policy-file ~/.config/astma-info/ollama-policy.yml \
  --inspect=false
~~~

Скопируйте левый HTTPS-адрес из строки **Forwarding**. В новом окне Терминала подставьте его вместо `https://YOUR-NGROK-DOMAIN`. Проверьте туннель перед настройкой Streamlit.

~~~bash
ASTMA_TUNNEL_URL='https://YOUR-NGROK-DOMAIN'

curl -sS -o /dev/null -w 'Без пароля: HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' \
  -d '{"model":"embeddinggemma","input":"проверка доступа"}' \
  "$ASTMA_TUNNEL_URL/api/embed"

curl -sS --user astma-info -o /dev/null -w 'Эмбеддинги: HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' \
  -d '{"model":"embeddinggemma","input":"проверка доступа"}' \
  "$ASTMA_TUNNEL_URL/api/embed"

curl -sS --user astma-info -o /dev/null -w 'Чат: HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5:3b","messages":[{"role":"user","content":"Ответь одним словом: да."}],"stream":false}' \
  "$ASTMA_TUNNEL_URL/api/chat"
~~~

Ожидаемые коды по порядку `401`, `200`, `200`. На двух последних запросах введите пароль из `ollama-policy.yml`. Если ответ отличается, найдите код в таблице раздела 6. Чтобы увидеть текст ошибки, повторите соответствующую команду `curl` без `-o /dev/null -w '…'`.

### 5.3. Подключите туннель в Streamlit Community Cloud

**Если сайт уже создан**, откройте [панель Streamlit](https://share.streamlit.io/). Рядом с приложением нажмите **⋮ → Settings → Secrets**. Вставьте блок ниже и нажмите **Save**. [Настройки приложения](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/app-settings)

**Если создаёте сайт впервые**, войдите в ту же панель через GitHub и нажмите **Create app → Yup, I have an app**. Укажите свой репозиторий `astma-info`, ветку `main` и `app.py` в поле **Main file path**. В **Advanced settings** выберите **Python 3.12**, вставьте блок в **Secrets**, сохраните настройки и нажмите **Deploy**. [Публикация в Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)

Запишите параметры ровно в таком формате TOML в корне поля **Secrets**. Подставьте адрес из **Forwarding** без `/api` на конце и пароль из политики туннеля. `ASTMA_INFO_SOURCE_MODE = "live"` включает публичные каталоги Europe PMC и DOAJ. Для автономного демо с сохранёнными карточками задайте `snapshot`. [Secrets Streamlit](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)

~~~toml
OLLAMA_URL = "https://YOUR-NGROK-DOMAIN"
OLLAMA_HTTP_USERNAME = "astma-info"
OLLAMA_HTTP_PASSWORD = "PASTE_YOUR_GENERATED_PASSWORD"
OLLAMA_CHAT_MODEL = "qwen2.5:3b"
OLLAMA_EMBED_MODEL = "embeddinggemma"
ASTMA_INFO_SOURCE_MODE = "live"
~~~

### 5.4. Проверьте сайт после запуска

1. На сайте `*.streamlit.app` выберите **«Пикфлоуметрия · MCP»**. Ожидаются `PEF-014`, `385 л/мин` и `87,5%`. В **«Трассе»** должны появиться `route` с результатом `peak_flow`, `get_peak_flow_reading` и `calculate_peak_flow_percent`. Этот сценарий проверяет маршрутизацию через Ollama, файлы проекта и MCP-процесс на сервере Streamlit.
2. Выберите **«Физическая активность»**. Первый справочный запрос собирает индекс Qdrant из 985 фрагментов на сервере Streamlit через `embeddinggemma`. После сборки ожидается цитата `ACT-01`. В трассе видны `search` и `compose`. Этот сценарий проверяет обе модели через туннель.
3. Проверьте сценарии **«Поиск в каталогах»** и **«Тревожный признак»**. В первом подтвердите вызовы Europe PMC и DOAJ. Во втором должна появиться остановка на шаге `screen`.

Оставьте Mac включённым, а Ollama и ngrok запущенными, пока нужен облачный чат. Если меняется адрес **Forwarding**, запишите новый HTTPS-адрес в `OLLAMA_URL` в Secrets. Для демонстрации используйте учебные данные, поскольку запросы обрабатываются на сервере Streamlit и передаются через туннель.

## 6. Если запуск не удался

В чате откройте вкладку **«Трасса»** и запишите название шага, завершившегося с `tool_error`. Для ошибок установки и запуска приложения откройте **Manage app** в правом нижнем углу страницы. Там находятся логи Community Cloud. [Где открыть облачные логи](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/app-settings#access-app-settings-from-your-cloud-logs)

| Что видно | Что проверить |
|---|---|
| `tool_error` на `route` | Модель нужна для выбора маршрута. Повторите тест `/api/chat` из шага 5.2 и проверьте адрес, пароль и `OLLAMA_CHAT_MODEL` в Secrets. |
| `tool_error` на `search` | Откройте `corpus/articles.yml` и проверьте наличие всех трёх файлов из `corpus/text/` в выбранной ветке GitHub. Повторите тест `/api/embed` из шага 5.2. При `HTTP 200` сравните адрес и пароль в Secrets с настройками туннеля. |
| `tool_error` на `compose` | Поиск уже отработал. Повторите тест `/api/chat` из шага 5.2 и проверьте `OLLAMA_CHAT_MODEL` в Secrets. |
| `tool_error` на `get_peak_flow_reading` или `calculate_peak_flow_percent` | Проверьте наличие `data/peak_flow_readings.csv` и `astma_info/mcp_server.py` в той же ветке. В логах запуска ищите ошибки установки зависимостей, импорта `mcp` или чтения CSV. |
| `HTTP 401` с паролем | Сравните пользователя `astma-info` и пароль в Secrets и в `ollama-policy.yml`. Пароль запрашивает `curl --user astma-info`. |
| `HTTP 403` от Ollama | Убедитесь, что ngrok запущен с политикой из шага 5.2 и она передаёт `Host: localhost:11434`. |
| `HTTP 404` с паролем | Сверьте путь, метод `POST` и адрес `OLLAMA_URL`. В Secrets нужен базовый адрес туннеля. Имя модели в ответе `model not found` проверьте командой `ollama list`. |
| `HTTP 502` или сообщение ngrok, что туннель недоступен | Повторите локальный тест из шага 5.1. Оставьте ngrok запущенным и сравните текущий адрес `Forwarding` с `OLLAMA_URL`. |
| `HTTP 500` с `expected 316, got 314` | Сервер Ollama падает при загрузке `embeddinggemma`. Повторите локальный тест из шага 5.1 и выполните исправление из [START.md](START.md). |
| Ошибка блокировки Qdrant | При локальном запуске остановите прежний экземпляр Streamlit перед сборкой индекса. В Community Cloud перезапустите приложение из панели управления. |
| Europe PMC или DOAJ недоступны | Проверьте статус каталога во вкладке **«Фрагменты»** и шаг `find_europe_pmc` или `find_doaj` в трассе. Для демо с сохранёнными карточками задайте `ASTMA_INFO_SOURCE_MODE = "snapshot"` и проверьте наличие `data/source_snapshot.json`. |

После демонстрации остановите ngrok и Ollama, если они больше не нужны. Локальный запуск Streamlit можно повторить в любой момент из виртуального окружения.
