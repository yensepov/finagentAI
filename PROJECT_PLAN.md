CURRENT_MILESTONE: A

# План разработки finagent

## 1) Цель продукта
Создать веб-приложение для финансового агента, который помогает бизнесу
загружать банковские выписки, сохранять данные в SQLite и анализировать операции.
Пользователь проходит опросник профиля бизнеса, а система использует ответы
для улучшения классификации транзакций и формирования отчетов.
Сервис генерирует Excel-отчеты по готовым шаблонам и позволяет их скачивать.
Интерфейс предоставляет просмотр отчетов и доступ к истории обработки.
Дополнительно поддерживается голосовой ввод для общения и уточнения данных.

## 2) Стек
- Backend: FastAPI (Python 3.13)
- Frontend: одна страница HTML + JS + CSS
- DB: SQLite
- pandas
- openpyxl
- OpenAI API

## 3) Структура папок (целевая)
finagent/
  src/app/main.py
  src/app/static/
  src/app/templates/
  templates/template_opiu.xlsx
  templates/template_dds.xlsx
  data/uploads/
  data/db.sqlite
  requirements.txt
  README.md
  PROJECT_PLAN.md
  .env / .env.example / .gitignore

## 4) Milestones A–G
### A: каркас сайта + /api/chat echo
Definition of Done:
- Есть одностраничный UI со статиками и шаблонами.
- Реализован endpoint `/api/chat` с echo-логикой.
- Базовая структура проекта соответствует целевой.

### B: upload Excel/PDF -> pandas -> SQLite
Definition of Done:
- Реализована загрузка Excel/PDF файлов в `data/uploads/`.
- Парсинг Excel в pandas и сохранение в SQLite.
- База содержит таблицу операций с метаданными файла.

### C: опросник профиля бизнеса + хранение
Definition of Done:
- UI-форма опросника профиля бизнеса.
- API для сохранения и получения профиля.
- Данные профиля хранятся в SQLite.

### D: классификация операций (группировка назначений) + overrides
Definition of Done:
- Реализована первичная классификация по назначению платежа.
- Возможность override классификации пользователем.
- Сохранение override и повторное применение.

### E: генерация Excel отчетов по шаблонам + download endpoints
Definition of Done:
- Генерация отчетов по шаблонам `template_opiu.xlsx` и `template_dds.xlsx`.
- Данные корректно заполняются в шаблоны.
- Добавлены endpoints для скачивания отчетов.

### F: UI отображение отчетов + кнопки скачать
Definition of Done:
- UI показывает список сгенерированных отчетов.
- Кнопки скачивания подключены к backend endpoints.
- Отчеты доступны после перезагрузки страницы.

### G: voice recording -> backend -> transcription -> chat
Definition of Done:
- Запись голоса на фронтенде и отправка на backend.
- Backend выполняет транскрипцию.
- Текст уходит в `/api/chat` и результат возвращается в UI.
