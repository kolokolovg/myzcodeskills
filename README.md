# myskills — мои глобальные скиллы и субагенты

Источник глобальных скилов, определений субагентов и глобального AGENTS.md:
здесь они живут и правятся, папку целиком можно скопировать на другой
компьютер. Рабочие папки харнеса — только дестинейшен: скилы переносятся в
`~/.agents/skills/`, субагенты — в `~/.zcode/agents/`, инструкции оркестратора
— в `~/.zcode/AGENTS.md`, и всегда отсюда туда, а не наоборот.

Каждый скилл — папка `<name>/` в корне с обязательным `SKILL.md`: в
frontmatter заданы `name` и `description` (по описанию агент решает, когда
скилл подходит), дальше — инструкции. Подробные материалы вынесены в
`references/`.

Каждый субагент — файл `agents/<name>.md`: в frontmatter заданы `name`,
`description` (по нему оркестратор решает, кому делегировать), `model` и
`tools`; тело файла становится системным промптом агента.

У пяти Flash-агентов есть двойники `agents/<name>-start.md` на бесплатном
Z.AI Start Plan: то же тело, другой `model` и `description`. Какой из пары
запускать, решает скилл `start-plan-quota`.

Глобальные инструкции ZCode — `orchestrator/AGENTS.md` (рабочая копия
`~/.zcode/AGENTS.md`): для оркестратора — стиль ответа в чате, экономия
контекста, когда запускать субагента, ожидание; для самих субагентов — блок
«If you are a subagent»: лимит отчёта и вынос длинного в файл. Субагенты
получают этот файл целиком, поэтому правил об объёме отчёта нет ни в телах
агентов, ни в промптах. В корень проекта файл не кладётся: ZCode загрузил бы
его ещё и как инструкции воркспейса, и в этом проекте текст попал бы в
контекст дважды.

## Состав

9 скилов (Java, Rust, CI/CD, реверс-инжиниринг, ZCode), 13 субагентов (8
основных и 5 двойников на Start Plan) и глобальный AGENTS.md.

### Java / Spring

| Скилл | Про что | Когда срабатывает |
|---|---|---|
| `java-clean-code` | «Чистый код» (Robert C. Martin) для Java: именование, функции, комментарии, обработка ошибок, границы, юнит-тесты, кодовые запахи | Написание, правка и ревью Java-кода: классы, методы, исключения, тесты, рефакторинг |
| `solid-principles` | SOLID (SRP, OCP, LSP, ISP, DIP) с Java-спецификой: диагностика нарушений по запахам кода и способы починки | Дизайн и рефакторинг классов и интерфейсов, ревью структуры кода, разбиение сервисов, границы модулей, Spring-бины |
| `clean-architecture` | Clean architecture и hexagonal (ports & adapters) для Java/Spring: правило зависимостей, слои, структура пакетов, границы слоёв, маппинг DTO, границы транзакций, тестирование по слоям, проверки ArchUnit | Проектирование структуры модуля или приложения, ревью архитектуры, размещение бизнес-логики, дилемма «куда положить этот код» |
| `code-discipline` | Дисциплина процесса (ub-mode): «сначала заставь работать → потом сделай правильно → практика». Порядок TDD, устранение корневой причины, quality gates (сложность, дублирование, мутационное тестирование через PMD/CPD/PIT), мелкие проверяемые шаги | Реализация фич, исправление багов, рефакторинг — когда важен процесс получения результата, а не только результат |

Четыре Java-скила дополняют друг друга и связаны перекрёстными ссылками.

### Rust

| Скилл | Про что | Когда срабатывает |
|---|---|---|
| `rust-clean-code-base` | Универсальные соглашения «чистого» Rust (не привязаны к проекту): моделирование предметной области в типах (newtype, enum вместо bool и sentinel-значений), владение, времена жизни, ошибки, async, FFI/unsafe, числа и приведение типов, производительность, структура workspace, тесты, режим ревью без правок | Написание, правка и ревью Rust-кода: модули, функции, типы, ошибки, тесты, `Cargo.toml` |
| `iced-gui` | GUI на iced: архитектура Elm/TEA, запуск приложения, `Task` и async, `Subscription`, виджеты и layout, темы и стили, feature flags, рендереры wgpu/tiny-skia и подводные камни Linux (llvmpipe, Wayland), различия версий 0.12/0.13/0.14 | Любой контакт с iced: написание и правка GUI-кода, ревью, отладка «лагает или окно не запускается», обновление версии, выбор виджетов, стилей и подписок, интеграция с tokio |

### CI/CD

| Скилл | Про что | Когда срабатывает |
|---|---|---|
| `gitverse-cicd-workflows` | GitVerse CI/CD: workflow-файлы в `.gitverse/workflows/*.yaml` — триггеры, jobs, needs, matrix, артефакты, кэш, Docker/Kaniko, облачные (ubuntu-latest) и self-hosted/организационные раннеры (act_runner), секреты и переменные, reusable workflows, composite actions, GitVerse Pages, релизы и пакеты, статус-бейджи, деплой (Cloud.ru, Kubernetes), ограничения платформы, миграция с GitHub Actions / GitLab CI / Jenkins и отличия от GitHub Actions | Создание, ревью, улучшение и отладка пайплайнов GitVerse: «настроить CI в GitVerse», переезд с GitHub Actions/GitLab CI/Jenkins, упавший билд или job, Pages, раннеры, секреты в CI, Kaniko, релиз из CI, статус-бейдж |

### Реверс-инжиниринг

| Скилл | Про что | Когда срабатывает |
|---|---|---|
| `binary-re-base` | Реверс-инжиниринг ELF-бинарников, исполняемых файлов и прошивок под Linux (ARM64, ARMv7, x86_64, MIPS, RISC-V) и Python-байткода (.pyc/marshal): триаж (rabin2), статический анализ (radare2, Ghidra headless), динамический (QEMU, GDB, Frida), синтез отчёта с проверяемыми доказательствами | Есть бинарник без исходников и вопрос о его поведении: «реверсни», «дизассемблируй», «декомпилируй», «что делает этот бинарник», «где проверяется ключ/лицензия», анализ ELF/.so/прошивки, обфусцированный Python-байткод |

### ZCode

| Скилл | Про что | Когда срабатывает |
|---|---|---|
| `start-plan-quota` | Проверка, потянет ли бесплатный Z.AI Start Plan (GLM-5.3-Flash через `account:zai-start-plan`) запуск субагента прямо сейчас: грант активен, не истёк, токенов хватает и не все три слота заняты активными обращениями к GLM-5.3-Flash на стартовом плане (считаются все сессии) — и какие типы субагентов запускать, `-start`-двойники на бесплатном плане или обычные агенты на платном coding plan | Перед запуском любого субагента, у которого есть `-start`-двойник (explorer, fixer, designer, researcher, fuzzer), и при любом упоминании start plan, бесплатных токенов, квоты, лимитов плана или экономии основного плана — даже если пользователь просит просто запустить explorer |

## Субагенты

Все привязаны к провайдеру `account:zai-individual-coding-plan`; модель и
уровень размышлений заданы в `model`, инструменты — в `tools`.

| Агент | Про что | Модель | Инструменты |
|---|---|---|---|
| `designer` | Реализация UI/UX: экраны, диалоги, layout, стили, визуальная согласованность — для той части задач, где важны вид и поведение интерфейса | GLM-5.3-Flash$high | Read, Edit, Write, Bash |
| `explorer` | Разведка кодовой базы: где определено, кто вызывает, как устроен модуль; для обхода незнакомой области, а не для известного файла или символа; отчёт из фактов `path:line` без оценок | GLM-5.3-Flash$low | Read, Bash |
| `fixer` | Быстрый исполнитель точно поставленных правок: механические изменения, готовый план правок, массовые переименования; не плодит субагентов и не расширяет задачу | GLM-5.3-Flash$high | Read, Edit, Write, Bash |
| `fuzzer` | Фаззинг только Rust-кода: детерминированные генераторы (LCG) против парсеров, десериализации, декодеров; отчёт о паниках и нарушенных инвариантах; правит только fuzz-тесты | GLM-5.3-Flash$high | Read, Write, Bash |
| `hunter` | Охотник за скрытыми сбоями: проглоченные исключения, обманчивые фолбэки, исчерпанные ретраи, проигнорированные коды возврата, паники на внутренних инвариантах, ресурсная гигиена; только читает | GLM-5.4$max | Read, Bash |
| `oracle` | Стратег и отладчик последней инстанции: спорные дизайн-решения, зависшие отладки, ревью планов; только анализирует | GLM-5.4$max | Read, Bash |
| `researcher` | Поиск по внешней документации, библиотекам и API в интернете плюс поиск кода на GitHub; дайджест со ссылками, локальную кодовую базу не ищет | GLM-5.3-Flash$high | Read, WebSearch, WebFetch, Bash, Context7 |
| `security-auditor` | Аудит безопасности кода на любом языке: инъекции, секреты, десериализация, XXE, SSRF, аутентификация, XSS/CSRF, криптография, path traversal, утечки в логи, уязвимые зависимости, Panic-DoS из недоверенного ввода; только читает | GLM-5.4$high | Read, Bash |

Скиллы встроены в агентов инструкцией в теле: прочитать скилл по абсолютному
пути `~/.agents/skills/<skill>/SKILL.md` и следовать ему в пределах задачи.

- `fixer`: `java-clean-code`, `rust-clean-code-base`;
- `hunter`: `java-clean-code`, `rust-clean-code-base`;
- `oracle`: `solid-principles`, `clean-architecture`, `rust-clean-code-base`, `code-discipline`;
- `fuzzer`: `rust-clean-code-base` (раздел Tests).

`designer`, `explorer`, `researcher` и `security-auditor` скиллы не читают —
так задумано: их задачи с чистым кодом не пересекаются.

### Двойники на Start Plan

Те же агенты на бесплатном плане (`account:zai-start-plan/GLM-5.3-Flash`).
Тело побайтово совпадает с базовым, отличаются только `name`, `description` и
`model`; уровень размышлений как у базового. Какой из пары запускать, решает
скилл `start-plan-quota` — по состоянию плана, а не по задаче.

| Двойник | Базовый агент | Модель | Инструменты |
|---|---|---|---|
| `explorer-start` | `explorer` | GLM-5.3-Flash$low | Read, Bash |
| `fixer-start` | `fixer` | GLM-5.3-Flash$high | Read, Edit, Write, Bash |
| `designer-start` | `designer` | GLM-5.3-Flash$high | Read, Edit, Write, Bash |
| `researcher-start` | `researcher` | GLM-5.3-Flash$high | Read, WebSearch, WebFetch, Bash, Context7 |
| `fuzzer-start` | `fuzzer` | GLM-5.3-Flash$high | Read, Write, Bash |

`hunter`, `oracle` и `security-auditor` работают на GLM-5.4, которого на
Start Plan нет, — двойников у них нет.

Правка тела базового агента переносится и в его двойника, иначе они разъедутся.

## Структура

```
myskills/
├── README.md
├── LICENSE             MIT для всего проекта
├── THIRD-PARTY-NOTICES.md   уведомления об исходных работах
├── .gitignore
├── orchestrator/
│   └── AGENTS.md      глобальные инструкции ZCode → ~/.zcode/AGENTS.md
├── agents/            определения субагентов, один файл на агента
│   ├── designer.md
│   ├── designer-start.md
│   ├── explorer.md
│   ├── explorer-start.md
│   ├── fixer.md
│   ├── fixer-start.md
│   ├── fuzzer.md
│   ├── fuzzer-start.md
│   ├── hunter.md
│   ├── oracle.md
│   ├── researcher.md
│   ├── researcher-start.md
│   └── security-auditor.md
├── binary-re-base/
│   ├── SKILL.md
│   ├── LICENSE        MIT-уведомление исходного скилла binary-re
│   └── references/     triage, static-analysis, dynamic-analysis, ghidra-headless,
│                       r2-commands, python-bytecode-re, arch-adapters, tool-setup, synthesis
├── clean-architecture/
│   └── SKILL.md
├── code-discipline/
│   └── SKILL.md
├── gitverse-cicd-workflows/
│   ├── SKILL.md
│   └── references/     triggers-syntax, runners, migration-deploy
├── iced-gui/
│   ├── SKILL.md
│   └── references/     versions, design-system
├── java-clean-code/
│   └── SKILL.md
├── rust-clean-code-base/
│   └── SKILL.md
├── solid-principles/
│   └── SKILL.md
└── start-plan-quota/
    ├── SKILL.md
    ├── references/     data-sources
    ├── scripts/        check_plan.py
    └── tests/          test_check_plan.py
```

## Установка на другой компьютер

Скиллы кладутся в `~/.agents/skills/` — кросс-агентный стандарт. Субагенты —
в `~/.zcode/agents/`, глобальный AGENTS.md — в `~/.zcode/AGENTS.md`: их формат
понимает только ZCode. В корне проекта, кроме скиллов, лежат служебные файлы
(`README.md`, `LICENSE`, `THIRD-PARTY-NOTICES.md`, `.gitignore`) и папки
`agents/` и `orchestrator/` — их в `~/.agents/skills/` не копировать:

```bash
mkdir -p ~/.agents/skills ~/.zcode/agents
cd /path/to/myskills
for d in */; do case "$d" in agents/|orchestrator/) continue;; esac; cp -a "$d" ~/.agents/skills/; done
cp -a agents/*.md ~/.zcode/agents/
cp -a orchestrator/AGENTS.md ~/.zcode/AGENTS.md
```

- **ZCode**: пользовательский scope, скиллы подхватываются автоматически, новая
  сессия видит их в списке доступных.
- **OpenCode**: `~/.config/opencode/skill` → симлинк на `~/.agents/skills`
  (глобальный scope), формат `SKILL.md` тот же:

  ```bash
  mkdir -p ~/.config/opencode
  ln -s ~/.agents/skills ~/.config/opencode/skill
  ```

## Перенос правок в рабочие папки

Всё правится здесь, в `~/dev/myskills/`. После правки скопировать изменённое
в рабочую папку харнеса:

```bash
cp -a ~/dev/myskills/<skill>/ ~/.agents/skills/          # скилл
cp -a ~/dev/myskills/agents/<agent>.md ~/.zcode/agents/  # субагент
cp -a ~/dev/myskills/orchestrator/AGENTS.md ~/.zcode/AGENTS.md  # инструкции оркестратора
```

ZCode перечитывает файлы агентов в начале каждого хода — новый агент виден со
следующего сообщения; скиллы подхватываются сразу.

Обратное направление запрещено: не копировать `~/.agents/skills/*/` или
`~/.zcode/agents/*.md` сюда и не править прямо в рабочих папках — такие правки
не попадут в источник. Переносятся только папки со скиллами, файлы
субагентов и `orchestrator/AGENTS.md`; корневые файлы (`README.md`, `LICENSE`
и другие) не переносятся.

## Лицензия

MIT, текст — в `LICENSE`. Одна папка — адаптация чужой работы, её уведомление
собрано в `THIRD-PARTY-NOTICES.md`:

- `binary-re-base` — адаптация скилла binary-re от 2389 Research, Inc. (MIT).
  Копия уведомления лежит в `binary-re-base/LICENSE` и переносится вместе со
  скиллом.

Скилл `gitverse-cicd-workflows` написан по официальной документации GitVerse
CI/CD (<https://gitverse.ru/docs/cicd>) и чужих текстов не адаптирует.
