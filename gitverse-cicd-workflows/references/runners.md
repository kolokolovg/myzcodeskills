# GitVerse runners: types, act_runner setup, labels, config, diagnosis

Reference for runner-related questions. Full docs:
https://gitverse.ru/docs/cicd/docs/runners (overview, cloud-hosted,
self-hosted, organization-runners).

## Runner types

| Type | Runs jobs | Managed by | Use for |
|---|---|---|---|
| Cloud (GitVerse-hosted) | Isolated Ubuntu 24.04 container, destroyed after job | GitVerse | Typical CI: build, test, lint |
| Self-hosted (local) | Your server/VM/container | User | Docker daemon, internal networks, GPU, long jobs, custom tools, cache |
| Organization | Self-hosted registered at org level | Organization | Shared CI infra across org repos |

Scheduling: a workflow event picks jobs; each job goes to a runner whose
labels match `runs-on` (array = ALL labels must match). Several runners may
share identical labels — jobs are distributed to the first free one in random
order.

## Cloud runner facts

- Label: `ubuntu-latest`; image based on
  `gitverse/runner-image:ubuntu-24.04` (published in GitVerse packages).
- Ephemeral: no files/dependencies survive between jobs or runs.
- No access to the user's internal network; no `docker.sock` → use Kaniko for
  image builds.
- Caching: the official capability table says **not supported** on cloud
  runners (the `actions/cache` cache service is part of act_runner config).
  Docs contain a contradicting manual example on `ubuntu-latest` — verify on
  first use; rely on caching for self-hosted.
- Time: default `timeout-minutes` 15, hard cap 30 minutes per job.
- Monthly build minutes: 500 private / 1000 public per user or org; verified
  organizations: 1000 / 2000. Check: Settings → Limits (repo, org, or
  profile); history of consumption available for orgs and users.

## Self-hosted runner: act_runner

The runner application is `act_runner` (Gitea-compatible), available as
native binaries for various OS/arch and as Docker images
(`gitverse.ru/gitverse/act-runner:latest`, versioned tags like `:4.3.0`).
Downloads are linked from Settings → Runners → Add runner; all versions live
in the GitVerse org packages.

### Register

```bash
chmod +x act_runner
./act_runner register                     # interactive
./act_runner --config config.yaml register
# non-interactive:
./act_runner register \
  --no-interactive \
  --instance https://gitverse.ru \
  --token <registration_token> \
  --name <runner_name> \
  --labels <labels>
```

Registration prompts for: instance URL (public GitVerse: `https://gitverse.ru`
— the legacy `https://gitverse.ru/sc` address is discontinued as of 2026 and
runners registered with it must be re-registered), registration token (from
the Add runner page or API), optional name (defaults to hostname), optional
labels (defaults applied if empty).

### Run

```bash
./act_runner daemon
./act_runner daemon --config config.yaml
```

### Run in Docker

```bash
docker run \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v $PWD/config.yaml:/config.yaml \
  -e CONFIG_FILE=/config.yaml \
  -e RUNNER_REGISTRATION_TOKEN=<registration_token> \
  -e RUNNER_NAME=<runner_name> \
  --name my_runner \
  -d gitverse.ru/gitverse/act-runner:latest
```

Variant with env instead of config file (used in GitVerse tutorials):
`-e INSTANCE_URL=https://gitverse.ru/ -e RUNNER_REGISTRATION_TOKEN=<token>`.

### systemd service

`/etc/systemd/system/act_runner.service`:

```ini
[Unit]
Description=My GitVerse runner
Documentation=https://gitverse.ru/docs/cicd/docs/runners/
After=docker.service

[Service]
ExecStart=/opt/act_runner/act_runner daemon --config /opt/act_runner/config.yaml
ExecReload=/bin/kill -s HUP $MAINPID
WorkingDirectory=/opt/act_runner
TimeoutSec=0
RestartSec=10
Restart=always
User=act_runner

[Install]
WantedBy=multi-user.target
```

Then `sudo systemctl daemon-reload && sudo systemctl enable act_runner --now`.

### Execution modes and labels

Two modes: **Host** (job runs on the runner machine) and **Docker** (job runs
inside a container). Docker mode is recommended for isolation and
reproducibility.

Default label set for a Linux runner:

```
linux:host, x64:host, self-hosted:host,
img-ubuntu-latest:gitverse:gitverse/runner-image:ubuntu-latest,
img-ubuntu-22.04:gitverse:gitverse/runner-image:ubuntu-22.04,
img-ubuntu-20.04:gitverse:gitverse/runner-image:ubuntu-20.04
```

Label format `name:target`:

- `self-hosted:host` — label `self-hosted`, jobs on the host itself.
- `img-ubuntu-20.04:gitverse:gitverse/runner-image:ubuntu-20.04` — label
  `img-ubuntu-20.04`, jobs run in a container from that image.

The `:host` suffix is optional but unique custom labels are recommended
(`linux_amd64:host`, `windows:host`). Workflow side:
`runs-on: [self-hosted, linux, x64]` (host mode) or `runs-on: img-ubuntu-20.04`
(container mode). Host labels also include `windows`, `macos`, `arm64`.

### config.yaml (generate with `./act_runner generate-config`)

Key fields:

```yaml
log:
  level: info            # trace..fatal
runner:
  file: .runner
  capacity: 1            # max concurrent jobs on this runner
  envs: {}               # env vars for all jobs
  env_file: .env
  timeout: 1h            # max job runtime
  shutdown_timeout: 0s
  insecure: false        # skip TLS verification
  fetch_timeout: 5s
  fetch_interval: 2s
  labels: ["macOS:host", "x64:host", "self-hosted:host",
           "img-ubuntu-latest:gitverse:gitverse/runner-image:ubuntu-latest"]
cache:
  enabled: true          # actions/cache support (self-hosted!)
  dir: ""
  host: ""
  port: 0
  external_server: ""
container:
  network: ""
  privileged: false
  options:               # extra docker run args
  workdir_parent:
  valid_volumes: []      # allowed volume mounts
  docker_host: ""
  force_pull: true       # always pull fresh images
  force_rebuild: false   # rebuild action images every run (slows CI)
host:
  workdir_parent:
```

Docker-based actions are cached on global runners and not rebuilt when their
Dockerfile changes; `force_rebuild: true` is the self-hosted escape hatch.

## Organization runners

- Registered by the org **Owners** team: Organization → Settings → Runners →
  Add runner. Same act_runner flow, but the runner serves every repo of the
  organization.
- A workflow on an org runner can `checkout`/`uses` other repositories of the
  same organization without extra auth. Cross-repo access policy: allowed
  private→private and private→public within one owner; public→private is
  denied; cross-owner access requires the target owner/repo to be public.
- Example cross-repo checkout:
  ```yaml
  - uses: actions/checkout@v5
    with:
      repository: organisation/another-repo
      ref: 'master'
  ```

## Monitoring and status

Settings → Runners lists runners with status: **Свободен** (idle),
**Идет сборка** (building), **Недоступен** (registered but offline). Click a
runner for history (start time, duration, link to the workflow run).

## Diagnosis playbook (from FAQ)

| Symptom | Check |
|---|---|
| Job "В ожидании" then "Отменено" | No runner matches `runs-on` labels; runner offline; cloud minutes exhausted; runner `capacity` full |
| Workflow never starts | CI/CD toggle off; repo is a mirror (mirrors have no CI/CD); `workflow_dispatch` file not on default branch |
| 401 pulling Docker image on runner | Both `DOCKER_USERNAME` and `DOCKER_PASSWORD` set correctly at the right scope |
| Job killed at 30 min | Cloud hard cap — split the job or move to self-hosted |
| Docker action ignores Dockerfile changes | Cached image on global runners — switch to composite action or self-hosted with `force_rebuild` |
| Support ticket needed | Record an HAR file of the failing page (docs: community/support/har_create) |

## Security recommendations (docs)

Run jobs in containers where possible; restrict runner network access to
critical services; use a dedicated OS account for the runner process; keep
tokens in GitVerse secrets, not in workflow files; update act_runner and
images regularly; never run untrusted workflow code on runners with access to
Docker daemon, private repos, or deploy infrastructure.
