# Agents Web

A light, local web interface for the **Claude Code CLI** (`claude`), the **Antigravity CLI** (`agy`) and the
**Codex CLI** (`codex`).
Chat with your coding agents from the browser on your PC, or from your phone on the same Wi-Fi,
while they keep running on your own machine with your own logins, files and tools.

It is a single Python file (standard library only), one HTML page and a tiny C tray icon.
It doesn't run a cloud service or telemetry, and it doesn't need an API key: it drives the CLIs
you already use, so your existing subscriptions, settings and terminal sessions all carry over.

> Unofficial project. Not affiliated with, endorsed by or sponsored by Anthropic, Google or OpenAI.
> Claude, Claude Code, Antigravity, Codex and ChatGPT are trademarks of their respective owners.

<p align="center">
  <img src="docs/screenshots/chat-claude.png" alt="Agents Web: a Claude Code chat with tool calls, a table, a code block and token usage, the chat list and usage limits in the sidebar" width="100%">
</p>

## Features

- **Multiple agents, one page.** Switch between Claude Code, Antigravity, Codex and optional Ollama chats, each with its own theme. Codex has an animated teal background and signs in with a one-time code from any device.
- **Optional local models through Ollama.** Install Ollama separately and make a model of your choice available to Agents Web. The Agents Web packages contain the integration, with model downloads handled by the user. See [Set up Ollama](#set-up-ollama-optional).
- **Slash commands.** Type `/` in the message box for the commands of that AI, as in the terminal: `/clear`, `/compact`, `/loop`, `/model`, `/effort`, the Claude Code commands and skills of your CLI, and the `agy` commands. Arrows pick, Enter runs, Tab completes.
- **Terminal habits.** Up and Down bring back what you sent, Shift+Tab switches the permission mode, Esc twice stops the reply, `@` picks a file of the chat's folder and `!command` runs a shell command there, with the output shown in the chat and passed to the AI with your next message.
- **Loops that keep working.** `/loop 30m <task>` runs a task every 30 minutes, `/loop <task>` lets the AI pick its own pace and stop when done. For every AI, it survives the end of the CLI process and a restart of the service, with a bar that shows the next run, **Run now** and **Stop loop**.
- **Team: every AI working together.** The **Team** button puts Claude Code, Codex and Antigravity (and more accounts of each, or Ollama) on one project, each on its own account and with full access to the PC if you want. The chat's AI leads: it plans, hands out a task to each AI, they do their parts one after another in the same folder, and the leader checks the work, hands out more or answers you. Or everyone answers each message in turn. See [Team](#team).
- **Call another AI.** A button in the chat header brings a second AI into the conversation: Antigravity, Codex or Claude into a chat of another AI, or another Claude account. It reads the conversation by itself, so there is nothing to explain. It can join the chat as a team (every message goes to both, under a joined theme with both marks), answer once, or debate the chat's AI by itself for a few rounds or until you stop it. **Keep only** goes on with the other AI alone, **Remove** takes it out. Each reply shows who wrote it, with its model, effort and color.
- **Connectors and Claude in Chrome.** The MCP servers of every AI in one place, as the CLIs see them: their state, sign in (Notion and other OAuth servers, from the phone too), add and remove. Turn on Claude in Chrome per chat and Claude uses your own browser, like `/chrome` in the terminal.
- **Several Claude accounts.** Add extra Claude logins and pick the account per chat. Each account has its own model, effort and permission choices. When one account reaches its usage limit, the chat continues the same conversation on another one, with one click or by itself. All accounts share one Claude memory.
- **Your model and effort by default.** Pick in Settings the model and effort every new chat of each AI starts with, so you do not change them in each chat.
- **Real usage limits.** Shows the 5-hour session and weekly limits as reported by the CLIs themselves (Claude, Antigravity and the ChatGPT plan behind Codex), right above the message box, plus tokens per model. **New chat** shows the percentage used and time to reset for each account before you pick one. Antigravity follows the default model for new chats. Local Ollama has no 5-hour limit.
- **Light on tokens.** The page is just a front end for the CLIs, with the same sessions and prompt cache as the terminal. `/clear` and `/compact` work for every AI, Claude chats compact by themselves at a context size you pick, and a chip in the token bar reminds you to compact when the context grows big.
- **Terminal conversations.** Your existing `claude` and `agy` sessions show up in the sidebar. You can open, continue, rename or delete them, and a Claude chat can move to another working folder.
- **Rich replies.** Markdown with tables, live previews of `html` and `svg` blocks in a sandboxed frame that follows the page theme, and inline images, videos, audio and PDFs for absolute file paths the agent mentions.
- **Phone friendly.** Pair a phone with a 6 digit PIN or a QR code. You get https on the same port with a private local CA, voice dictation and notifications when a reply is ready.
- **Approvals, questions and plans (Claude).** Permission prompts, questions from Claude and plans to approve show up as cards in the chat, with a diff for every edit.
- **Edit, retry and fork (Claude).** Change a message you sent and get a new reply, or fork any reply into a new chat. The original conversation stays in Claude Code.
- **Root approvals in the browser.** When an agent runs `pkexec`, a card shows the command and you approve it with your password (https or the PC only) or deny it.
- **Smart titles.** New chats get a short title written by Claude Haiku from your first message, shown while the reply is still coming in. One click in Settings names your older chats too. Empty chats you leave behind do not pile up in the sidebar.
- **Room to read.** Fold the chat list into a thin icon rail (Ctrl+B), pick a Normal, Wide or Full chat width and one of four text sizes, in a dark, light or true black **Void** theme for OLED screens (or follow the system). Scrolling glides, and **Auto scroll** can be turned off so the page never moves while you read.
- **Code that reads well.** Syntax highlighting for the common languages without any library, Copy and Wrap buttons on every block, and runs of tool calls folded into one summary line with the lines changed.
- **Saved prompts.** Keep the prompts you reuse and insert one from the same "/" list as the commands, or with the prompts button. They live on the PC, so the phone has them too.
- **Workflow helpers.** Message queue while the agent works, full text search, pinned chats, recent chats on the start screen, keyboard shortcuts, an image viewer, a draft kept per chat, export as Markdown, working folder picker with "New folder", file uploads, resizable sidebar, a jump to latest button and a stop button.
- **Linux and Windows.** Packages for Debian and Ubuntu (.deb), Fedora, RHEL and openSUSE (.rpm) and Arch (pacman), an AppImage for any other distribution, a one line install for your user, and an installer for Windows 10 and 11. The page can also be installed as an app.
- **Updates by themselves.** New releases install at a quiet moment, after a SHA256 check of the download. Settings can switch that to a notice only, or off. Packages, which need your password, show the notice and install with one click.
- **No dependencies.** The server uses only the Python standard library, the page needs no build step or CDN, and the tray uses under 4 MB of RAM.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/chat-codex.png" alt="A Codex chat with its teal theme, commands it ran and the answer"><br><b>Codex</b>, with its own theme, model and effort chips</td>
    <td width="50%"><img src="docs/screenshots/chat-antigravity.png" alt="An Antigravity chat with a code block"><br><b>Antigravity</b> (Gemini), in the same page</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/team-tasks.png" alt="Claude leads a team: its plan and the tasks it gave Codex and Antigravity, then Codex doing its task"><br><b>Team</b>: Claude hands out tasks to Codex and Antigravity</td>
    <td><img src="docs/screenshots/team-dialog.png" alt="The Team window: pick the AIs and accounts, their model and effort, how they work and full access"><br>Pick the AIs and accounts of the team</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/tools-diff.png" alt="Tool calls opened, with the diff of an edit"><br>Every tool call, with the <b>diff</b> of each edit</td>
    <td><img src="docs/screenshots/light.png" alt="A chat where Claude and Antigravity answer together, in the light theme"><br><b>Two AIs in one chat</b>, here in the light theme</td>
  </tr>
</table>

<sub>The screenshots use demo data, taken from a test copy with stand-in CLIs.</sub>

## Requirements

- **Linux** (x86_64) with a desktop session (KDE Plasma, GNOME, etc), systemd 247 or newer and Python 3.9 or newer.
  Every release is installed, updated and removed in CI on Debian 12 and 13, Ubuntu 22.04 and 24.04, Fedora,
  AlmaLinux 9, openSUSE Leap 16.0 and Tumbleweed and Arch Linux. Ubuntu 20.04 is too old (systemd 245).
- **Windows 10 or 11** (64 bit). Tested in CI on the Windows Server 2022 and 2025 runners of GitHub.
- To use a hosted agent, install and sign in to its CLI. For local models, follow the [Ollama setup](#set-up-ollama-optional).
  - Claude Code: `curl -fsSL https://claude.ai/install.sh | bash` (Windows PowerShell: `irm https://claude.ai/install.ps1 | iex`), then run `claude` once to sign in.
  - Antigravity CLI: `curl -fsSL https://antigravity.google/cli/install.sh | bash`, then run `agy` once to sign in.
  - Codex CLI: `curl -fsSL https://chatgpt.com/codex/install.sh | sh` or `npm install -g @openai/codex` (Windows PowerShell:
    `irm https://chatgpt.com/codex/install.ps1 | iex`). Sign in from Accounts in the page, or run `codex` once and pick
    **Sign in with ChatGPT**.
- On Linux the installer adds what is missing from: Python 3, curl, polkit, OpenSSL, qrencode, iproute2,
  util-linux and procps. The packages ask for the same ones. The AppImage brings its own Python.

## Set up Ollama (optional)

1. [Install Ollama](https://ollama.com/download) on the computer running Agents Web.
2. Open the Ollama app or start the service with `ollama serve`.
3. Pick a model from the [Ollama library](https://ollama.com/search) and download it with `ollama pull <model>`,
   replacing `<model>` with its name.
4. In Agents Web, open **New chat → Ollama** and select **Check again** if the setup dialog appears. Start the
   chat and use the model picker to choose from the models available on your Ollama service.

Ollama can run on a CPU with enough system RAM. Choose a smaller model for CPU-only use and expect slower
replies. See [Ollama's CPU and GPU documentation](https://docs.ollama.com/faq#how-can-i-tell-if-my-model-was-loaded-onto-the-gpu).
Agents Web connects to `http://127.0.0.1:11434` by default. Set `OLLAMA_HOST` in the Agents Web server's
environment if you already run Ollama at a different reachable address.

## Install

### Linux

One line installs a copy for your user that updates itself without a password:

```bash
curl -fsSL https://raw.githubusercontent.com/Kxinha/AgentsWeb/main/install.sh | bash
```

From the GitLab mirror:

```bash
curl -fsSL https://gitlab.com/kxinha/agents-web/-/raw/main/install.sh | bash -s -- --gitlab
```

It asks for your password (sudo) only to add missing distribution packages, and shows the list first. The
download is checked against the `SHA256SUMS` of the release, and the tray icon comes prebuilt.

To get the system package of your distribution instead (.deb, .rpm or pacman, picked for you), add
`--package`. It asks for your password, and updates do too:

```bash
curl -fsSL https://raw.githubusercontent.com/Kxinha/AgentsWeb/main/install.sh | bash -s -- --package
```

Or download a file from the [latest release](https://github.com/Kxinha/AgentsWeb/releases/latest)
(the same files are on [GitLab](https://gitlab.com/kxinha/agents-web/-/releases)) and install it yourself:

| Distribution | File | Install with |
|---|---|---|
| Debian, Ubuntu and derivatives | `agents-web_<version>_amd64.deb` | `sudo apt install ./agents-web_*_amd64.deb` |
| Fedora, RHEL, AlmaLinux, Rocky | `agents-web-<version>-1.x86_64.rpm` | `sudo dnf install ./agents-web-*.x86_64.rpm` |
| openSUSE | the same `.rpm` | `sudo zypper install --allow-unsigned-rpm ./agents-web-*.x86_64.rpm` |
| Arch and derivatives | `agents-web-<version>-1-x86_64.pkg.tar.zst` | `sudo pacman -U ./agents-web-*.pkg.tar.zst` |
| any other | `Agents_Web-<version>-x86_64.AppImage` | `chmod +x Agents_Web-*.AppImage`, then run it |

The packages are not signed with a repository key. Check a download against `SHA256SUMS` with
`sha256sum -c SHA256SUMS --ignore-missing`.

| Path | What |
|---|---|
| `~/.local/opt/agents-web/` | the app, for the per user install (server, page, tray icon, pkexec helper) |
| `/usr/lib/agents-web/` | the app, for the packages |
| `~/.local/bin/agents-web` or `/usr/bin/agents-web` | launcher command |
| `agents-web.desktop` in `~/.local/share/applications` or `/usr/share/applications` | menu entry "Agents" |
| `~/.config/agents-web/` | settings, access token, paired phones, extra Claude logins, https certificates |
| `~/.local/share/agents-web/` | chats, uploads, previews, usage cache, `server.log`, `update.log` |

Installer options: `--package`, `--ref <tag>` (a specific version), `--gitlab`, `--no-deps`, `--no-start`,
`--uninstall`, `--purge`. You can also clone the repository and run `./install.sh` from it. Moving from the per
user copy to a package (or back) keeps chats and settings.

### Windows 10 and 11

In PowerShell:

```powershell
irm https://raw.githubusercontent.com/Kxinha/AgentsWeb/main/install.ps1 | iex
```

From the GitLab mirror:

```powershell
& ([scriptblock]::Create((irm https://gitlab.com/kxinha/agents-web/-/raw/main/install.ps1))) -GitLab
```

It downloads `AgentsWeb-Setup-<version>.exe` from the latest release, checks it against `SHA256SUMS` and installs
it for your user, without administrator rights. You can also run that file from the release page yourself. It
is not signed, so SmartScreen may say "Windows protected your PC": click **More info**, then **Run anyway**.
The installer brings its own Python.

| Path | What |
|---|---|
| `%LOCALAPPDATA%\Programs\Agents Web\` | the app (`AgentsWeb.exe` tray icon, server, page, Python) |
| `%APPDATA%\agents-web\` | settings, access token, paired phones, extra Claude logins, https certificates |
| `%LOCALAPPDATA%\agents-web\` | chats, uploads, previews, usage cache, `server.log`, `update.log` |

**Administrator.** Each time Agents Web starts on an administrator account, Windows asks (the UAC prompt) to let
it run as administrator. Say yes and Claude, Codex and Antigravity run as administrator too, so they can install
programs, change system settings and run elevated PowerShell. The page shows **Administrator** next to the
permissions of a chat. Say no and it runs with normal rights (the chip says **No administrator**). The tray menu
item **Run as administrator** turns the prompt off or on, and `AGENTS_WEB_ADMIN=0` turns it off too. Your browser
still opens without administrator rights.

It adds **Agents Web** to the Start menu and to Apps (Settings, Apps, Installed apps). Everything works as on
Linux except root approvals, which are a Linux feature, and the QR code for pairing, which needs `qrencode`
(type the PIN instead). The https certificates need `openssl`, which comes with Git for Windows.

## Use

Open **Agents** from the app menu, or run `agents-web`. The tray icon starts the service and the page opens at
<http://127.0.0.1:47830/>. On the PC no login is needed.

```
agents-web            start (or open the page if it is already running)
agents-web stop       stop the service and every running agent
agents-web restart    restart the service
agents-web status     running or stopped
agents-web log        follow the server log
agents-web version    print the installed version
agents-web update     install the latest release now
agents-web uninstall  remove the app
```

The AppImage takes the same commands (`./Agents_Web-*.AppImage stop`, `status`, `update` and so on) and
`server`, which runs only the server in the foreground, for a machine without a desktop. On Windows, open
**Agents Web** from the Start menu. `AgentsWeb.exe --quit` stops it from a terminal.

The tray menu has Open Agents, Pair phone, Restart service, Start on login and Quit. On desktops without a tray
area (stock GNOME), use the commands above or an AppIndicator extension.

### Phone

<p align="center">
  <img src="docs/screenshots/phone.png" alt="Agents Web on a phone: the chat list with usage limits, a chat, and a command waiting for approval" width="90%">
</p>

Click **Mobile** in the sidebar (or "Pair a phone" in the tray) and scan the QR code, or open the address shown
and type the PIN. The phone must be on the same local network. The https address is needed for voice
dictation and notifications. Your browser warns about the certificate once. You can accept the warning, or
install the PC certificate offered on the pairing screen. That certificate is limited to private IP
addresses, so it can never vouch for an internet site.

If your firewall blocks the port, open it for your LAN. On firewalld:
`sudo firewall-cmd --permanent --add-port=47830/tcp && sudo firewall-cmd --reload`.

### Accounts

<p align="center">
  <img src="docs/screenshots/usage.png" alt="The Usage window: session and weekly limits of two Claude accounts, Antigravity, Codex and a local Ollama" width="85%">
</p>

**Accounts** lists the Claude, Antigravity and Codex logins. Your normal `~/.claude` login is the default Claude
account. **Add account** creates an extra Claude login with its own config folder
(`CLAUDE_CONFIG_DIR`), and **Sign in** opens a terminal for it. Antigravity uses the single Google
account of the `agy` CLI.

Codex uses your normal `~/.codex` login, and extra Codex accounts get their own `CODEX_HOME`. **Sign in with a
code** shows a link and a one-time code (from `codex login --device-auth`): open the link on any device, the
phone included, type the code, and the page notices by itself when the login is saved. **Browser on the PC**
opens the usual browser sign in on the PC instead.

A Claude chat can change account at any time from the Account chip in its header, history included: the
CLI session moves to the config folder of the new account and the next message resumes it there. When a
reply stops because the account reached its usage limit, a card under it offers **Continue on <account>**
for each other Claude account, with how much of its 5-hour limit is used, and continues the conversation
there with one click. Antigravity conversations stay with their account.

A move takes the whole conversation along (every branch made by Edit and Fork, the subagents, the file
history) and is all or nothing: if a file cannot be moved, nothing changes and the chat stays where it was.
A chat that used the account's default model or effort keeps the same ones on the new account.

With two or more Claude accounts, Settings has a **Claude accounts** section:

- **Switch account at the limit** (off by default). When a reply stops at the usage limit, the chat moves to
  the Claude account with the most room left and sends "Continue where you left off." for you. The reply
  shows a note about the switch. It stops when every account is at its limit.
- **One memory for all accounts** (on by default). Claude Code keeps its memory (`/memory`, the notes Claude
  saves about you and your projects) per login. With this on, every Claude account uses the memory of the main
  account (the first one) for the same project, so what Claude learned on one account is there on the
  others. The memories the other accounts had before are merged in once, and the old index is kept in
  `~/.local/share/agents-web/memory-backups/`.

### Permissions

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/approval.png" alt="Claude asks to run a deploy script, with Allow, Always allow and Deny"></td>
    <td width="50%"><img src="docs/screenshots/question.png" alt="Claude asks a question with three options"></td>
  </tr>
</table>

New chats start in **Full access** (`--permission-mode bypassPermissions` for Claude, `--dangerously-skip-permissions`
for agy). Pick another mode per chat from the permission chip.

| Claude mode | What happens |
|---|---|
| Full access | Agents Web automatically allows tool requests, including Bash and file changes |
| Accept edits, ask for the rest | file edits and basic file commands such as `touch` in the working folder run, other commands show a card |
| Ask before each action | reading files and read only commands such as `echo` run, anything else shows a card first |
| Plan first, then approve | Claude explores and writes a plan, you approve it (then edits are accepted, or Claude asks before each change) or send it back |
| Auto | Claude Code decides on its own which actions to allow |
| Don't ask (deny) | anything not already allowed is refused without a card |

Full access still shows questions, plans for review and separate Linux password requests through `pkexec`.
Changing the mode during a reply takes effect on the next message.

In modes that ask for permission, a card shows the command, the URL or a diff of the edit. **Allow**, **Deny** (with an optional note that Claude
reads) or **Always allow <tool> here**, which stops the questions for that tool in that chat. The header lists
those tools, and clicking the list makes Claude ask again. Questions from Claude (multiple choice or your own
words) appear the same way, in every mode. You get a notification when the page is in the background.

Antigravity has no prompts in print mode, so its modes (Full access, Accept edits, Auto, Plan) act alone. Codex
neither: **Full access** runs without a sandbox, **Edit in the folder** lets it change files only in the working
folder (`workspace-write`), and **Read only** lets it look but not change anything. Only run agents in folders
you trust.

### Call another AI

<p align="center">
  <img src="docs/screenshots/team.png" alt="Claude reviews the checkout code and Antigravity adds a third issue in the same chat" width="85%">
</p>

**Call another AI**, in the chat header, brings a second AI into the chat you are in. Pick who (Claude,
Antigravity, Codex, or another account), the model, the effort (for Claude and Codex) and how it takes part. There is nothing
to write: it reads the whole conversation by itself.

- **Join the chat** (the default). The two work as a team: each message you send goes to both, the chat's own
  AI answers first and the other one right after, with that reply in front of it, so it builds on it instead of
  repeating it. The page switches to a joined theme with both marks, and the header shows both AIs with the
  guest's model and effort, **Keep only** and **Remove**. Queued messages wait for both replies.
- **One reply.** It reads the chat so far and answers once, about what you ask it or, left empty, with its own
  view on the last reply. The chat's own AI gets that answer, and your message to it, along with your next
  message.
- **Debate.** The two take turns by themselves for 2 to 10 rounds (one reply from each per round) or with no
  limit until you stop it. Neither is told it is a debate: each one just gets the other's reply. A bar above the message box shows the progress. **End after this reply** lets the reply
  being written finish and stops there, and Stop ends it at once. A message you send during a debate waits for
  the current reply, goes to the chat's own AI, and the debate then goes on.

**Keep only** (in the header or the dialog) lets the chat go on with the other AI alone: it becomes the chat's
own AI, catches up on what it missed by itself, and the first one can be called back later. **Remove** takes the
other AI out and the chat's own AI goes on alone.

Every reply shows the AI, the model and the effort that wrote it, and in chats with two AIs each has its own
color line (orange for Claude, blue to purple for Antigravity, teal for Codex).

Each AI keeps its own CLI session, so calling the same one again only sends what it has not seen yet. It never
gets more freedom than the chat: its permission mode follows the chat's one (Plan stays Plan, for example).
Every reply uses the quota of the account that writes it.

### Team

<p align="center">
  <img src="docs/screenshots/team-working.png" alt="A team chat: Codex finished its task, Antigravity is working on its own, and a bar shows the round and who works now" width="85%">
</p>

**Team**, in the chat header (or `/team`), makes the AIs you are signed in to work together on the chat's
project, whatever company makes them: Claude Code, Codex, Antigravity, other accounts of each, and Ollama. The
chat's own AI leads, with its account; every other AI uses its own account and its own quota. Pick who joins, the
model and effort of each one, and how they work:

- **The leader splits the work** (the default). For a job worth splitting, the leader plans it and ends its reply
  with a task for each AI that should work. They run one after another, never at the same time, in the chat's
  folder, and each one reads the whole chat, the plan and the reports of the ones before it. When they are done
  the leader gets their reports, checks the work (it reads the files and runs the tests) and then hands out more
  tasks or answers you. You pick how many rounds of tasks it may hand out per message (1 to 10, or no limit). A
  simple question gets only the leader's answer, so a team chat costs nothing extra when there is nothing to split.
- **Everyone answers.** Each message you send goes to the whole team: the leader first, then each AI in turn,
  building on the replies before it.

**Full access to this PC for the whole team** (on by default) puts the leader in its full access mode, and the
others follow it on their own CLI: they run commands and edit files without asking. Turned off, everyone follows
the chat's Permissions mode, and approval cards show up as usual.

The leader's tasks show as cards under its reply, and each AI's reply starts with the task it got. While the team
works, a bar above the message box shows the round, who is working and who comes next. **End after this reply**
lets the current reply finish and stops the team there; Stop ends it at once. A message you send meanwhile waits
in the queue until the team is done. Each AI keeps its own CLI session, so the next round only sends it what is
new. **End the team** in the Team window lets the leader go on alone, and the others come back where they left
off when you start the team again. Duplicating a team chat keeps the team.

### Commands and loops

<p align="center">
  <img src="docs/screenshots/commands.png" alt="Typing / opens the list of commands of the chat's AI" width="85%">
</p>

Type `/` at the start of an empty message and a list of commands opens, the ones of the chat's AI. Arrows pick,
Enter runs, Tab writes the name so you can add arguments, Esc closes. Your saved prompts are in the same list.

| Command | What it does |
|---|---|
| `/clear` | starts a fresh session in the same chat. The AI forgets the conversation so far, and a line in the chat marks the spot. The cheapest way to change subject |
| `/compact` | summarizes the conversation so far and goes on from the summary. Claude uses its own `/compact` (the card shows the context before and after), Antigravity and Codex write a summary that a fresh session starts from |
| `/loop [now\|interval] <task>` | keeps working while you are away (see below). `/loop stop` ends it |
| `/model <model>`, `/effort <level>` | change the model or effort of the chat. Without an argument `/model` opens the model list |
| `/usage`, `/new` | open the Usage page, start a new chat |
| `/mcp` | opens Connectors, the MCP servers of the chat's AI |
| `/chrome [on\|off]` | Claude: turns Claude in Chrome on or off for the chat. Without an argument it opens the Chrome panel |

The Model and Effort chips list what each account's CLI offers (for Claude, the same list as `/model` in the
terminal), and **Default** names what it stands for right now, such as "Default (Opus 5.5)" and "Default (Extra
high)".

Claude chats also list the Claude Code commands and skills your CLI reports (`/context`, `/init`, `/review`,
your own skills and so on), and Antigravity chats list the commands of `agy /help`. Commands that only make sense
in a terminal are left out.

**Files.** Type `@` anywhere in a message and the files of the chat's folder show up, filtered as you type (in a
git repository the list is `git ls-files`, so ignored files stay out). Enter or Tab writes `@path`, and the AI
reads the file itself.

**Shell.** A message that starts with `!` runs as a shell command in the chat's folder (bash on Linux,
PowerShell on Windows) instead of going to the AI: `!git status`, `!npm test`. The output shows in a terminal
card with the exit code, and the AI gets the command and its output in front of your next message, so you can
ask about it. A command stops after 2 minutes, and `!!` at the start sends the message as it is.

**Loops.** `/loop 30m run the tests and fix what fails` runs the task now and then every 30 minutes (any of
`s`, `m`, `h` or `d`, at least one minute). `/loop <task>` with no interval lets the AI choose: after each run
it says when to run again (1 to 60 minutes) or that the task is done. `/loop now <task>` does not wait at all: the
next run starts as soon as the reply ends, until the AI says the task is done or you stop it. The **No wait**
button on the loop bar does the same for a loop that is already on, and **Start the next run right away** in
Settings, Loops makes it the default for loops with no interval. In Claude chats this is the Claude Code
`/loop` itself; Agents Web catches the wakeups and scheduled jobs it creates and keeps them after the CLI exits.
For Antigravity and Codex, Agents Web runs the loop. A bar above the message box shows the run number, the mode
and when the next run starts, with **Run now** and **Stop loop**, and the chat list shows a loop icon. Loops are
saved in the chat, so they go on after a restart of the service or the PC, and they end with `/loop stop`, after
7 days, or after 3 failed runs in a row, with a note saying why. Each run uses the quota of the chat's account.

**Keep the loop going with another AI.** Turn it on in Settings, Loops, and list the AIs a loop may move to, in
order, each with its account (or any account of that AI), model and effort, for example Gemini at Low, then a
GPT model at Low, then Claude Opus at Low. When a loop run stops at the usage limit, the first AI of the list
that has room takes the chat over with the whole conversation (like **Keep only** in Call another AI) and the
loop runs again right away there. An AI that hit its limit is skipped for 5 hours. In Claude chats with several
accounts, switching to another Claude account at the limit still comes first when that is on. The **Other AI**
button on the loop bar turns it off or on for that loop only.

### Connectors and Claude in Chrome

**Connectors** (the chat menu, Settings or `/mcp`) lists the MCP servers each account's CLI loads, with a tab per
account. It runs the CLIs' own commands (`claude mcp`, `codex mcp`, `agy mcp`), so the terminal sees the same
servers. Each server shows whether it is connected, needs a sign in, failed or is off. **Sign in** works for
servers that use OAuth, like the official Notion server: the page shows the sign in link, and once you allow it
the CLI saves the login. On the PC that ends by itself. On a phone the browser ends on a `localhost` address it
cannot open: paste that address in the box and Agents Web hands it to the CLI. **Popular** adds Notion with one
click (Claude and Codex), and **Add a server** takes an address with optional headers, or a command with its
environment. Select the accounts under **Add to** to register the same server with Claude Code, Antigravity and
Codex in one submission. The form shows a result for each account, and any sign-in uses that agent's own flow.
For an address with custom headers, select Claude Code and Antigravity. Antigravity servers can be turned off
and on, and claude.ai connectors link to claude.ai, where they are managed. Chats pick up a change on their next
message.

**Claude in Chrome** lets Claude open pages, click, type and read in your own browser, with your sign ins. Turn
it on per chat with the **Chrome** chip or `/chrome on`, or for every new Claude chat in the Chrome tab of
Connectors. That tab lists the Chromium browsers and profiles on the PC, which of them have the Claude extension,
whether a browser is connected now, and opens the extension page (or the reconnect page) in the profile you pick.
Install the extension in the profile you browse with, open it and sign in to Claude; Claude Code adds its native
host to the browser by itself the first time a chat runs with Chrome on. MCP tool calls show readable names in
the chat, such as "Chrome · navigate" or "Notion · search".

### Edit, retry and fork

Hover a message you sent (on phones the buttons are always visible): **Edit** changes it and gets a new reply,
**Retry** sends it again. Under a reply, **Fork** opens a new chat that continues from that point. The chat
in the page moves to the new branch, and the original conversation stays in Claude Code, where
`claude --resume` still finds it. These work for Claude chats, on messages from version 1.4.0 on.

### Settings

Settings covers the appearance (Dark, Void, Light or System theme, chat width, text size, smooth scrolling, auto
scroll, the chat list and animations),
**New chats** (the model and effort each AI's new chats start with; Default leaves it to the CLI),
saved prompts, the alert when a reply is ready (chime, vibration and notification), the dictation language,
**Tokens** (the context size at which Claude chats compact by themselves, 300k by default),
**Rich replies** (a short hint that tells agents about the previews, about 140 tokens),
**Root password here** (send `pkexec` prompts to the page instead of the desktop password dialog),
**Claude accounts** (see Accounts), **Codex** (the permission mode of new Codex chats) and **Updates** (see below).

### Keyboard

| Key | Action |
|---|---|
| Enter | send (on phones Enter adds a new line, use the send button) |
| Shift+Enter | new line |
| Ctrl+K (Cmd+K) | search chats and messages |
| Ctrl+B | hide or show the chat list |
| Ctrl+Shift+O | new chat |
| Alt+Up, Alt+Down | previous or next chat in the list |
| Ctrl+, | Settings |
| / | focus the message box (outside a text field); at the start of a message, open the commands and saved prompts |
| Tab | in the command list, write the command so you can add arguments |
| Up, Down | in the message box, bring back messages you sent before |
| Shift+Tab | in the message box, switch the permission mode of the chat |
| Escape twice | stop the reply that is running |
| @ | in a message, pick a file of the chat's folder |
| ! | at the start of a message, run it as a shell command |
| ? or Ctrl+/ | list of shortcuts |
| Escape | clear the search, close a menu or the image viewer, leave selection mode |

What you type stays with its chat: switch to another chat and back, and the unsent text is still there.

### Port

The default port is 47830. To change it, set `AGENTS_WEB_PORT` in your session environment, for example in
`~/.config/environment.d/agents-web.conf`:

```
AGENTS_WEB_PORT=48000
```

`AGENTS_WEB_CONFIG_DIR` and `AGENTS_WEB_DATA_DIR` move the settings and the chats to other folders. Together
with another port they run a second instance that shares nothing with the main one, for example to try a
version from a checkout:

```bash
AGENTS_WEB_PORT=47950 AGENTS_WEB_CONFIG_DIR=/tmp/aw/cfg AGENTS_WEB_DATA_DIR=/tmp/aw/data python3 src/server.py
```

## Update and uninstall

Agents Web looks for a new release two minutes after it starts and then twice a day. Settings, **Updates**,
shows the installed version, how it was installed and the choice for **Automatic updates**:

| Choice | What happens |
|---|---|
| Install (default) | the new release is downloaded, checked against its SHA256 sum and installed when no reply has run for 10 minutes. The service restarts and an open page reloads by itself |
| Notify | a green dot on Settings and a notice with the release notes and an **Update now** button |
| Off | nothing is checked until you click **Check for updates** |

| Installed with | How it updates |
|---|---|
| `install.sh` (per user) | by itself, no password |
| AppImage | by itself, the file is replaced in place (it must be writable by you) |
| Windows installer | by itself, the new installer runs silently and starts Agents Web again |
| .deb, .rpm, pacman | a notice. **Install now** asks for your password in a polkit window on the PC and installs the package with apt, dnf, zypper or pacman |

A download that does not match the release's SHA256 sum is never installed. From a terminal:

```bash
agents-web update                    # the same, now (sudo for packages)
agents-web uninstall                 # per user copy: keeps chats and settings
agents-web uninstall --purge         # deletes them too
sudo apt remove agents-web           # packages: sudo dnf remove, zypper remove or pacman -R
```

For the AppImage, delete the file (and `~/.config/agents-web` and `~/.local/share/agents-web` to drop the chats
and settings). On Windows, uninstall **Agents Web** from Settings, Apps. It asks whether to delete chats and
settings too.

Uninstalling leaves your Claude Code and agy sessions alone, and keeps the distribution packages it added.

## Documentation

- [How it works](docs/ARCHITECTURE.md): processes, storage, the HTTP API and how the CLIs are driven
- [Security](docs/SECURITY.md): network exposure, pairing, https, root approvals and what is not protected
- [Changelog](CHANGELOG.md)

## Troubleshooting

- **Page does not open.** Run `agents-web status` and `agents-web log`. A busy port shows up in the log.
- **The service keeps restarting.** The log of the run before the last restart is kept in
  `~/.local/share/agents-web/server.log.1`.
- **Account shows "signed out".** Click Sign in in Accounts, or run `claude` (or `agy`) in a terminal once.
- **Phone cannot connect.** Both devices must be on the same network. Check the firewall (see Phone). VPN
  and container interfaces are ignored on purpose.
- **No tray icon on GNOME.** Install an AppIndicator extension, or use the `agents-web` commands.
- **An update failed.** Settings, Updates, shows the error, and `~/.local/share/agents-web/update.log`
  (`%LOCALAPPDATA%\agents-web\update.log` on Windows) has the whole output. Automatic updates try again after
  the next restart. `agents-web update` runs the same update in a terminal.
- **The AppImage does not start.** It needs the `fusermount` program of FUSE (the `fuse3` package on most
  distributions). Without it, set `APPIMAGE_EXTRACT_AND_RUN=1` in your environment, and the AppImage unpacks
  itself to a temporary folder each time it starts.

## Development

Run the server straight from a checkout, then open <http://127.0.0.1:47830/>:

```bash
python3 src/server.py
```

The tests start the real server in a throwaway `HOME`, on a free port, with a fake `claude` binary, so they
never touch your chats, logins or quota. They need only Python 3.9+, `setpriv` and (for the https test)
`openssl`:

```bash
python3 -m unittest discover -s tests -v
```

`tests/test_atualizacao.py` runs the updater of an installed copy against a fake release (`file://` links): the
SHA256 check, every kind of install, a password that is refused, automatic and notify only.

The release files are built in the official distribution containers, with Docker or Podman. `packaging/build.sh`
builds one of them inside a container, and `packaging/build-all.sh` builds them all into `dist/`:

```bash
packaging/build-all.sh                          # dist/: .deb, .rpm, .pkg.tar.zst, .AppImage, .exe, .tar.gz, SHA256SUMS
OUT=dist/old VERSION=1.9.9 packaging/build-all.sh   # an older build to update from
```

`packaging/test-install.sh` installs the old build in a fresh container, checks the tray, runs the unit tests
against the installed copy, updates it from the page, and removes it. `packaging/test-windows.ps1` does the same
on Windows with a fake `claude.exe`, and also runs `install.ps1` in Windows PowerShell 5.1.

GitHub Actions runs all of it on every push: the tests on Python 3.10, 3.13 and 3.14, `shellcheck`, the build,
20 install and update tests in containers (9 distributions) and the Windows test on Windows Server 2022 and 2025.
A `v*` tag that passes is published as a GitHub release with the files and their `SHA256SUMS`.

`tests/e2e_contas.py` checks account moves and the shared memory with the real `claude` CLI and two of your
own Claude accounts. It starts its own server with temporary data and cleans up the sessions it made, but it
spends about 15 short Claude Haiku replies, so it is not part of the unit tests:

```bash
python3 tests/e2e_contas.py            # the first two Claude accounts
python3 tests/e2e_contas.py claude1 claude2
```

`tests/e2e_equipe.py` runs a real Team: Claude (Haiku) leads, Codex and Antigravity do the tasks it gives them in
a small temporary project, and the project's tests must pass at the end. It uses the first account of each AI (or
the ones you name) and their cheapest models, and deletes its chat and sessions:

```bash
python3 tests/e2e_equipe.py
python3 tests/e2e_equipe.py claude1 openai google
```

## License

[GPL-3.0-or-later](LICENSE). Copyright (C) 2026 Kxinha.

You can use, change and share this project. If you share it, changed or not, the source code has to stay open under the same license, and the credit to Kxinha with the link to this repository has to stay. That credit is an additional term under section 7(b) of the GPL, written at the end of [LICENSE](LICENSE).
