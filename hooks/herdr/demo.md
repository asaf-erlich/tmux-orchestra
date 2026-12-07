# herdr demo: a Claude-aware sidebar

A walkthrough of what this setup adds on top of vanilla
[herdr](https://github.com/ogulcancelik/herdr). Each step says what to do, what you
should see, and which piece makes it happen. The full reference is in
[README.md](README.md).

**The pitch.** Vanilla herdr shows each agent's state (working, blocked, idle). With
a few small hooks it also shows what each Claude session is doing and how long ago it
finished: the last prompt, a "cleared" marker, how long ago the turn ended,
background work, compaction and API errors. Everything lives in herdr's own sidebar,
with no daemon beyond one tiny ticker and no changes to herdr itself.

**Setup for the demo.** Run herdr, open three or four tabs in different git repos, and
start `claude` in each. Keep the sidebar open (it is 40 columns wide and grows to 90).

---

## 1. Tabs name themselves after the repo

- **Do:** open a new tab (`F2` or `prefix c`) and `cd` into a git repo.
- **See:** the tab label changes from `3` to the repo name. `cd` into another repo and
  it follows. Rename a tab by hand (`F8`) and it is left alone from then on.
- **How:** a `chpwd` hook in `~/.zshrc` calls `herdr tab rename`. It only renames
  numeric labels or names it set itself.

## 2. Workspaces show the focused repo, branch and tab count

- **Do:** click between tabs, agents and workspaces. Open a tab, then close it. In a
  shell, `git switch` to another branch.
- **See:** the workspace row shows `⧉ N` (its tab count) and a second line with the
  `repo:branch` of whatever you focused. It follows each click within about a second;
  a branch switch shows up within 15 seconds.
- **How:** `workspace-meta.py` subscribes to herdr's socket API for focus, tab and pane
  events, looks up the focused pane's directory, and reports `ws_repobranch` and
  `ws_tabs` workspace tokens that `[ui.sidebar.spaces]` renders. Nothing in `~/.zshrc`.
  The earlier version used a zsh `precmd` hook, which only fired when a prompt drew
  in any pane (so a background tab could overwrite it, and focus never updated it).

## 3. Every agent row tells you who, where and how long

The agent rows have three lines:

```
<icon> <state text> <repo> <tab> <age>
<session marker> <last prompt>
<Claude's own session title>
```

- **Do:** look at a few agents side by side.
- **See:** the repo and tab make same-named agents distinguishable, and the third line
  is the title Claude gave the session, so you can tell "refactor auth" from "fix CI".
- **How:** `[ui.sidebar.agents] rows` in `config.toml`, using custom `$token`s that the
  hooks below fill in.

## 4. Last prompt, always visible

- **Do:** send Claude a prompt in one tab, then switch to another.
- **See:** the second line shows `❯ <your prompt>` (first 120 characters). Come back an
  hour later and you still know what that agent was asked.
- **How:** the `UserPromptSubmit` hook sets the `prompt` token.

## 5. Cleared and empty sessions

- **Do:** run `/clear` in one Claude, and start a fresh `claude` in another.
- **See:** `∅ cleared` and `∅ empty session` replace the prompt line until you send a
  prompt. You can tell at a glance which panes hold live context and which are blank.
- **How:** `SessionStart` reads the `source` field (`clear`, `startup`) and sets the
  `session` token; the next prompt clears it.

## 6. How long ago it finished

- **Do:** let a turn finish, then watch the right edge of row 1.
- **See:** `now`, then `5m`, `3h`, `2d`, `6w`. Vanilla herdr gives a bare timestamp, so
  you cannot tell how stale an agent is. Working agents show no age.
- **How:** the `Stop` hook stamps a `finished` epoch token. herdr cannot recompute
  tokens, so `age-ticker.sh` (one shared background loop, 30 s tick) refreshes the
  `age` token. It exits on its own once herdr stops answering.

## 7. States herdr does not have

Vanilla herdr knows working, blocked and idle. The `$state` token adds three more,
shown in the first row:

| Show | Trigger |
|---|---|
| `compacting` | `PreCompact` (try `/compact`) |
| `2 background: npm run build` | `Stop` with background tasks still running |
| `✗ error: <message>` | `StopFailure` (an API error ends the turn) |

- **Do:** run `/compact`; ask Claude to start a long background command; if you can,
  trigger an API error.
- **See:** the matching text appears in row 1 and disappears on the next prompt.
- **Note:** nothing is shown when the agent is idle. The word "idle" was removed on
  purpose: most agents are idle most of the time, so the row only speaks when
  something is notable and the saved space goes to the repo and age.

## 8. tmux muscle memory

- **Do:** use `ctrl+b` or `F12` as the prefix. Try `F2`/`F3`/`F4` (new, previous,
  next tab), `alt+left`/`alt+right`, `shift+arrows` to move between panes,
  `alt+shift+arrows` to resize, `ctrl+F2`/`shift+F2` to split, `ctrl+F3`/`ctrl+F4` (or
  `prefix {` / `prefix }`) to swap a pane with its neighbour, `F6` to detach, `F8` to
  rename, `shift+F11` to zoom, `ctrl+shift+left/right` to move a tab.
- **See:** the tmux and byobu keys work with no relearning. The mapping and its
  origin for each binding are commented in `config.toml`.
- **Not ported:** synchronize-panes, list-clients, next-layout and send-to-all have no
  herdr equivalent.

---

## Why it stays small

- **Display only.** The hooks never change herdr's agent state; herdr still owns
  working/blocked/idle. If a hook fails, the sidebar just shows less.
- **No-ops outside herdr.** Each script exits at once unless `HERDR_ENV=1` and
  `HERDR_PANE_ID` are set, so the same Claude settings work in tmux, plain terminals
  and herdr.
- **Separate sources.** Each hook reports under its own `--source`, so tokens never
  overwrite each other.
- **Cheap.** `claude-session-meta.sh` is plain POSIX `sh` (`jq` optional, only for the
  background count); the ticker is one `herdr pane list` plus a few `report-metadata`
  calls every 30 seconds.
- **Shares logic with tmux-orchestra.** The age buckets and the background-task filter
  match `lib/render.sh` and `bin/orchestra-claude-hook`, so the herdr and tmux sidebars
  agree.

## Install it yourself

1. Copy the `rows` blocks from [README.md](README.md) into `~/.config/herdr/config.toml`
   and reload with `herdr server reload-config`.
2. Register `hooks/herdr/claude-session-meta.sh` in `~/.claude/settings.json` on
   `SessionStart`, `UserPromptSubmit`, `Stop`, `StopFailure` and `PreCompact`
   (`"command": "sh <path>/claude-session-meta.sh", "timeout": 10`).
3. Optional: add the `chpwd` tab-rename block from the README to `~/.zshrc`.
   `workspace-meta.py` starts itself from the same hook (needs `python3`).

## Compared with the tmux sidebar

Same information, different home. Not available in herdr: animated spinners (herdr
draws static glyphs), keyboard selection and click-to-focus inside the sidebar,
orphaned and resumable session lists, and unread dots. See the parity table in
[README.md](README.md).
