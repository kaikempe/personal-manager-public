# Obsidian vault

The vault is optional. With it, the dashboard chat remembers what you told it, project notes show the status from
`registry/`, and the gym module reads its plan and food log from notes you can edit anywhere.

Set `VAULT_DIR` in `config.env` and, for the daily sync, run `./scripts/install_vault.sh`.

## Layout

The tools look in five places. Every folder name is a setting (relative to `VAULT_DIR`), so map them to the layout
you already have. A folder that does not exist is skipped, never created.

| setting | default | used for | written by the tools? |
|---|---|---|---|
| `PM_VAULT_AREAS` | `05 Areas` | notes the chat reads (people, preferences, routines). "Remember that…" adds a dated bullet under `## Learned in chat` in one of them | yes: that one section, and a line in `Areas.md` for a new note |
| `PM_VAULT_KNOWLEDGE` | `03 Knowledge` | `Lessons/` and `Patterns/` are read by the chat. "Save this as a playbook" writes `Patterns/Playbook - <title>.md`. `Tech/` holds one hub note per technology | yes: new playbooks, links in tech hubs |
| `PM_VAULT_PROJECTS` | `01 Projects` | one note per project. A note whose frontmatter has `registry: <name>` gets `status` and `confirmed` from `registry/<name>.md`. `Projects.md` is regrouped by status | yes: those two fields, the index order |
| `PM_VAULT_COURSES` | `02 University/Courses` | course notes kept in step with BB Tracker (matched by `bb_course_id`); year indexes and `University.md` sit in its parent | yes: listed fields, one generated section, a note for a new course |
| `PM_GYM_NOTE`, `PM_FOOD_NOTE` | `05 Areas/Gym.md`, `05 Areas/Food/Food log.md` | the gym plan and the food log ([gym.md](gym.md)) | the plan: one weight cell, only when you accept a proposal |

Your own text is never rewritten. Only the fields and sections named above change, and `python3 scripts/vault_sync.py
--dry-run` shows what would change before anything does.

A minimal vault that uses everything:

```
My Vault/
  01 Projects/Projects.md, my-app.md          (my-app.md has "registry: my-app" in its frontmatter)
  03 Knowledge/Lessons/   Patterns/   Tech/
  05 Areas/Areas.md, People.md, Gym.md
  05 Areas/Food/Food log.md
```

## What the chat reads

On every question the chat gets the titles of the notes in the areas, lessons and patterns folders, the full text of
up to five notes that match the words you used, and every note with `chat: always` in its frontmatter (keep those
short). A note with `sensitive: true`, or with a name like "password", "passport" or "token", is never read. Add
your own words to `PM_SENSITIVE_EXTRA` (a regex).

## The daily job

`./scripts/install_vault.sh` runs `scripts/vault_daily.py` at 21:30:
1. `vault_sync.py`: registry status into project notes, BB Tracker facts into course notes, tech hub links
2. your vault's own `_Meta/vault_check.py`, if it has one (a notification when it flags something)
3. your own audit script, if `PM_VAULT_AUDIT` names one (e.g. a check of what another assistant changed)
4. a git commit of the vault, if the vault is a git repository (never pushed)

Log: `~/Library/Logs/personal-manager-vault.log`.

On macOS the vault often sits in iCloud Drive, which only programs you allowed may read. Install the job with the same
`python3` that can read it (Homebrew's usually can); the docstring of `scripts/vault_daily.py` explains why.
