# GitVerse CI/CD: triggers, syntax, contexts, matrix

Reference for `.gitverse/workflows/*.yaml`. Verify against current docs when a
feature seems missing: https://gitverse.ru/docs/cicd/docs/triggers and
https://gitverse.ru/docs/cicd/docs/workflow.

## Workflow file requirements

- YAML syntax; located in `.gitverse/workflows/`. The runner also processes
  `.yaml` files from `.github/workflows/`; when both directories exist, repo
  settings (Settings → Repository → CI/CD) define the priority. With a single
  directory, files run regardless of the priority option.

## Trigger support matrix

| Status | Trigger | Notes |
|---|---|---|
| Supported | `push` | Filters: `branches`, `branches-ignore`, `tags`, `tags-ignore`, `paths`, `paths-ignore`; tag filters accept regex (`v[0-9]+.[0-9]+.[0-9]+`); `!pattern` entries exclude |
| Supported | `pull_request` | Activity types: `opened`, `edited`, `closed`, `reopened`, `synchronize` only |
| Supported | `pull_request_target` | Runs from the PR base branch config. Types: the five above **plus** `review_requested`, `review_request_removed` |
| Supported | `pull_request_review` | Activity type: `reviewed` only (no `submitted`/`edited`/`dismissed`) |
| Supported | `pull_request_review_comment` | Partial activity types |
| Supported | `create` | Branch or tag creation; `branches`/`tags` filters |
| Supported | `delete` | Branch or tag deletion; `branches`/`tags` filters |
| Supported | `fork` | Repository forked; payload in `gitverse.event.forkee` |
| Supported | `release` | `types: [published, edited]` |
| Supported | `schedule` | Cron (POSIX standard, UTC); min interval 15 min cloud / 5 min self-hosted & org runners |
| Supported | `workflow_call` | Reusable workflows |
| Supported | `workflow_dispatch` | Manual run; **the workflow file must exist on the default branch**, otherwise the run button does not appear |
| NOT supported | `issues`, `issue_comment`, `label`, `milestone`, `watch`, `public`, `gollum` | Remove when migrating from GitHub Actions |
| NOT supported | `workflow_run`, `repository_dispatch`, `status`, `check_run`, `check_suite`, `commit_comment`, `content_reference`, `page_build`, `project`, `project_card`, `project_column`, `org_block`, `organization`, `registry_package`, `repository_import` | No GitVerse equivalent — redesign around supported triggers |

If `types` is omitted for a partially supported trigger, the workflow fires on
all (supported) activity types of that trigger.

## Workflow-level keys

- `name` — display name, used for filtering runs in the CI/CD tab.
- `run-name` — per-run name, e.g. `Deploy to dev by @${{ gitverse.actor }}`.
- `on` — triggers (see above).
- `env` — workflow-level environment variables; also settable per job and per
  step (most specific wins).
- `concurrency` — not documented for GitVerse; do not rely on it.

## Job-level keys

- `jobs.<job_id>` — identifier; `jobs.<job_id>.name` — display name.
- `needs: job1` / `needs: [job1, job2]` — ordering; combine with
  `if: ${{ always() }}` to run even when dependencies failed.
- `if` — expression gate; examples:
  `if: ${{ !startsWith(gitverse.ref, 'refs/tags/') }}`,
  `if: gitverse.repository == 'actions/starter-workflows'`,
  `if: ${{ gitverse.event_name == 'pull_request' }}`.
- `runs-on` — runner label: scalar (`ubuntu-latest`, custom label) or array
  (`[self-hosted, linux, x64]`; all labels must match). May contain
  expressions: `runs-on: [self-hosted, "${{ inputs.chosen-os }}"]`.
- `environment: staging_environment` or
  `environment: { name: production_environment, url: ${{ steps.step_id.outputs.url_output }} }`.
- `timeout-minutes` — positive integer only (no fractions). Defaults: 15 min
  cloud runner, 3 h local runner. Cloud hard cap: 30 min.
- `outputs` — map step outputs to job outputs:
  `output1: ${{ steps.step1.outputs.test }}`; consume downstream via
  `needs.job1.outputs.output1`; matrix jobs can emit keys like
  `output_${{ matrix.version }}`.
- `defaults.run.shell` / `defaults.run.working-directory` — job-wide defaults
  for `run` steps.
- `strategy` — see Matrix section.
- `continue-on-error: true` — job failure does not fail the workflow.
- `container` — run the whole job in a container:
  ```yaml
  container:
    image: node:18
    env: { NODE_ENV: development }
    ports: [80]
    volumes: [my_docker_volume:/volume_mount]
    options: --cpus 1
    credentials:
      username: ${{ gitverse.actor }}
      password: ${{ secrets.gitverse_token }}
  ```
  Short form `container: node:18`. Note: a job `container` (run inside image)
  is different from `docker build` (needs Docker daemon → self-hosted).
- `uses` / `with` / `secrets` — call a reusable workflow. The calling job has
  **no `runs-on` and no `steps`**:
  ```yaml
  jobs:
    call-workflow-1: # remote, pinned by SHA
      uses: repo-org/this-repo/.gitverse/workflows/workflow-1.yml@172239021f7ba04fe7327647b213799853a9eb89
    call-workflow-2: # local
      uses: ./.gitverse/workflows/workflow-2.yml
      with: { username: user }
      secrets:
        access-token: ${{ secrets.CLOUD_RU_PASSWORD }}
    call-workflow-3:
      uses: ./.gitverse/workflows/called-workflow.yml
      secrets: inherit # forward all caller secrets
  ```
  Private repos of the same organization can call each other.

## Step-level keys

`id`, `name`, `uses`, `run`, `with` (incl. `with.args`, `with.entrypoint`),
`env`, `if`, `working-directory`, `continue-on-error`, `timeout-minutes`.

Step outputs (GitVerse analogue of `GITHUB_OUTPUT`):

```yaml
- id: step1
  run: echo "test=hello" >> "$GITVERSE_OUTPUT"
# later: ${{ steps.step1.outputs.test }}
```

`uses` ref forms: version tag `@v5`, exact release `@v5.2.0`, branch `@master`,
commit SHA (most reproducible, recommended by docs). Local action:
`uses: ./.gitverse/actions/hello-world-action`. Docker-based actions cache
their image on global runners and do not rebuild on Dockerfile change —
prefer composite actions there.

Conditional on secret presence:

```yaml
env:
  super_secret: ${{ secrets.SuperSecret }}
steps:
  - if: ${{ env.super_secret != '' }}
    run: echo 'secret is set'
```

## `workflow_dispatch` inputs

Types: `choice` (with `options`), `number`, `boolean`, string (no `type`).
Consume via `${{ inputs.<name> }}` (docs also show
`${{ gitverse.event.inputs.<name> }}`; prefer `inputs.` in new files).

```yaml
on:
  workflow_dispatch:
    inputs:
      environment:
        type: choice
        options: [dev, staging, production]
        default: staging
      timeout:
        type: number
        default: 60
      deploy:
        type: boolean
        default: true
      deploy_version:
        required: true
        default: '1.0.0'
```

## `workflow_call` (reusable workflow)

```yaml
on:
  workflow_call:
    inputs:
      message:
        description: "Message to print"
        required: false
        default: "Hello from reusable workflow!"
    outputs:
      workflow_output1:
        description: "The first job output"
        value: ${{ jobs.my_job.outputs.job_output1 }}
    secrets:
      access-token:
        description: 'Token passed from the caller'
        required: false
```

Secrets received via `on.workflow_call.secrets` are used as
`${{ secrets.access-token }}` inside the reusable workflow and can be passed
to nested calls or actions.

## Contexts

| Context | Description | Example |
|---|---|---|
| `gitverse` | Event, repository, actor (preferred) | `${{ gitverse.repository }}` |
| `github` | Same as `gitverse`, compatibility alias | `${{ github.repository }}` |
| `env` | Environment variables | `${{ env.MY_VAR }}` |
| `job` | Current job data | `${{ job.status }}` |
| `jobs` | All jobs in workflow | `${{ jobs.build.result }}` |
| `runner` | Execution environment | `${{ runner.os }}` |
| `secrets` | Repository/organization secrets | `${{ secrets.TOKEN }}` |
| `strategy` | Matrix info | `${{ strategy.job-index }}` |
| `matrix` | Current matrix values | `${{ matrix.python-version }}` |
| `steps` | Previous step results | `${{ steps.test.outputs.coverage }}` |
| `inputs` | `workflow_call`/`workflow_dispatch` inputs | `${{ inputs.name }}` |
| `vars` | Repo/org configuration variables | `${{ vars.ENVIRONMENT }}` |

Common `gitverse.*` fields: `actor`, `repository`, `ref`, `ref_name`, `sha`,
`event_name`, `event` (payload, e.g. `event.pull_request.number`,
`event.release.name`, `event.forkee.full_name`, `event.head_commit.message`,
`event.cron`), `workspace`, `head_ref`.

Functions: `hashFiles('**/package-lock.json')`, `toJSON(...)` (docs also spell
it `toJson`), `contains`, `startsWith`, `format`, plus status functions
`always()`, `failure()`, `success()` for `if:` conditions.

Passing values into shell (avoid injection — prefer `env:`):

```yaml
- name: Show context
  env:
    REPOSITORY: ${{ gitverse.repository }}
    SHA: ${{ gitverse.sha }}
  run: echo "$REPOSITORY $SHA"
```

## Matrix strategy

- Declare variables with value arrays; one job per combination
  (`os: [ubuntu-latest, macos]` × `version: [12, 14, 16]` → 6 jobs).
- Values may be objects: `node: [{version: 14}, {version: 20, env: NODE_OPTIONS=...}]`
  accessed as `matrix.node.version`, `matrix.node.env`.
- `include`: list of objects. Key-values are added to every existing
  combination they can extend without overwriting; objects that fit no
  combination create new jobs. Original matrix values are never overwritten;
  later `include` entries may overwrite earlier added values.
- `exclude`: removes combinations on partial match (all listed keys must
  match). All `exclude` rules are processed **before** `include`.
- `fail-fast` (default true): cancel in-flight jobs on first failure.
- `max-parallel: N`: cap concurrent matrix jobs (docs note 2 is currently the
  platform max of simultaneous jobs).
- Hard limit: **256 jobs** per matrix.
- Common pattern — experimental combo allowed to fail:
  ```yaml
  strategy:
    fail-fast: true
    matrix:
      version: [6, 7, 8]
      experimental: [false]
      include:
        - version: 9
          experimental: true
  continue-on-error: ${{ matrix.experimental }}
  ```

## Event logging pattern (useful for debugging triggers)

```yaml
- name: Log event
  run: |
    echo "Trigger: ${{ gitverse.event_name }}"
    echo "Action: ${{ gitverse.event.action || 'N/A' }}"
    echo "Branch: ${{ gitverse.head_ref || gitverse.ref }}"
    echo "SHA: ${{ gitverse.sha }}"
    echo "Actor: ${{ gitverse.actor }}"
```
