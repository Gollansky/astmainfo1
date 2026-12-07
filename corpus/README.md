# Источники текстового корпуса

Файлы в `text/` содержат перевод текста, извлечённого из издательских PDF через `pdftotext`. В двух действующих публикациях взяты аннотация и основной текст до списка литературы. Иллюстрации и оформление таблиц остаются в оригинальных PDF. Основной массив переведён локальной моделью Argos EN → RU. Абзацы, которые показывает чат, сверены с оригиналом и отредактированы. Заголовок `=== Страница PDF N ===` указывает номер страницы в файле, считая с единицы.

| Перевод | Публикация и лицензия |
|---|---|
| [Price, 2025](text/price-2025-ru.txt) | Oliver J. Price и соавт. *Exercise Recommendations and Practical Considerations for Asthma Management—An EAACI Position Paper*. Allergy 2025, 80, 1572–1591. © 2025 The Authors. Перевод под той же лицензией. [PDF](https://pmc-oa-opendata.s3.amazonaws.com/PMC12186601.1/PMC12186601.1.pdf) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [SINA, 2024](text/sina-2024-ru.txt) | Mohamed Saad Al-Moamary и соавт. *The Saudi initiative for asthma – 2024 update: Guidelines for the diagnosis and management of asthma in adults and children*. Annals of Thoracic Medicine 2024, 19, 1–55. © 2023 Annals of Thoracic Medicine. Перевод под той же лицензией. [PDF](https://pmc-oa-opendata.s3.amazonaws.com/PMC10911239.1/PMC10911239.1.pdf) · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [SINA, 2021](text/sina-2021-ru.txt) | Mohamed S. Al-Moamary и соавт. *The Saudi Initiative for Asthma - 2021 Update: Guidelines for the diagnosis and management of asthma in adults and children*. Annals of Thoracic Medicine 2021, 16, 4–56. © 2021 Annals of Thoracic Medicine. Переведён один архивный абзац с восьмой страницы PDF под той же лицензией. [PDF](https://pmc-oa-opendata.s3.amazonaws.com/PMC7908897.1/PMC7908897.1.pdf) · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |

В [`articles.yml`](articles.yml) указаны имена текстовых файлов, версии, ссылки и начала абзацев, допущенных к ответам чата. Внутри самих `.txt` страницы и абзацы отделены пустыми строками. Поиск с `--full-text` доступен для проверки всей базы из терминала.
