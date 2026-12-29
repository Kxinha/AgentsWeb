# Changelog

## 2.18.1 (2026-12-29)

- Fixed a Linux terminal update from 2.17.0 that could report a Bash syntax error after a successful
  install. The installer now replaces the launcher in one step so the running command can finish.
- Includes the 2.18.0 changes. **New chat** shows 5-hour usage and reset times for each account.
  In **Full access**, Claude Code tool requests such as Bash and file edits run without approval cards.
  Questions, plan reviews and Linux password prompts stay separate.

## 2.18.0 (2026-12-29)

- **New chat** shows how much of each account's 5-hour limit you have used and when it resets.
  You can spot exhausted accounts before starting a chat. Antigravity shows the quota for the default
  model for new chats. Local Ollama has no 5-hour limit.
- **Full access** now automatically allows tool requests from Claude Code, including Bash and file edits,
  even when the CLI still asks. This applies to the current run and saves no permanent exceptions.
  Questions, plan reviews and Linux password requests still wait for you. If you change permissions
  during a reply, the new mode applies from the next message.

## 2.17.0 (2026-12-21)

Added

- **Team: Claude Code, Codex and Antigravity working together on one project.** A **Team** button in the chat
  header (and `/team`) puts every AI you are signed in to on the chat's project, each one on its own account:
  Claude, Codex, Antigravity, more accounts of each, and Ollama. Pick who joins and the model and effort of each.
- **The leader splits the work.** The chat's own AI leads: it plans, hands out a task to each AI that should
  work, they do their parts one after another in the chat's folder (each one reads the chat, the plan and the
  reports of the others), and then the leader checks the work, hands out more tasks or answers you. Pick 1 to 10
  rounds of tasks per message, or no limit. A simple question gets only the leader's answer.
- **Or everyone answers.** Each message goes to the whole team in turn, each AI building on the replies before it.
- **Full access to this PC for the whole team**, on by default: the leader gets its full access mode and the
  others follow it on their own CLI. Off, everyone follows the chat's Permissions mode, with approval cards.
- The leader's tasks show as cards under its reply, each AI's reply starts with the task it got, and a bar above
  the message box shows the round, who works now and who is next, with **End after this reply**.
- The header, the chat list and the empty chat show the whole team with the marks of all its AIs. Exports keep the
  tasks, and Duplicate keeps the team.

Notes

- The AIs of a team never run at the same time, so they do not overwrite each other's files. A member that fails
  (its limit, say) gets an error line and the team goes on with the next one.
- Calling one AI to join the chat, or starting a debate, puts the team aside; Team brings it back, and each AI
  goes on in its own session. **End the team** gives back the permission mode that Full access replaced.
- When the leader's account reaches its limit and the chat moves to another Claude account by itself, the team's
  accounts are skipped, and the leader's check goes on where it was.

## 2.16.0 (2026-12-20)

Added

- **Windows: Agents Web runs as administrator, and so do the AIs.** On an administrator account, Agents Web now
  asks Windows for administrator rights (the UAC prompt) every time it starts. Say yes and the server, and
  every Claude, Codex and Antigravity it starts, run with the full administrator token: Full access really is
  full access, they can install programs, change system settings and run elevated PowerShell. Before this, even
  in Full access, the AIs ran with the limited token and every administrator command failed.
- A chip next to Permissions shows **Administrator** (green) or **No administrator** (amber), and Settings, Voice
  and agents, says whether it is on. The AIs are told too, so they run admin commands directly instead of
  trying `runas` or `Start-Process -Verb RunAs`, which would open a prompt nobody sees.
- Tray menu: **Run as administrator** turns the prompt off or on (it restarts Agents Web). If the prompt is
  refused, Agents Web runs with normal rights and the tray says so.

Notes

- Your browser still opens without administrator rights: the elevated tray asks Explorer to open the page.
- Updates installed by Agents Web keep the administrator rights without a new prompt. Standard (non
  administrator) Windows users are not asked, since that would need another account's password and profile.

## 2.15.0 (2026-12-19)

Added

- **Every part of a reply shows the time it was written**, faint at its right side. A long run (a loop, a night
  of work) is no longer one block with only its start time: each stretch of text after a tool call, or after a
  pause, has its own time, every tool call shows when it ran, and the reply header says when it started and
  when it ended (`22:14 → 05:40`). Hover a time for the full date. Replies written before this version keep
  showing only their start time.
- **Spoken punctuation while dictating**: say "comma", "full stop", "question mark", "new line" (or "vírgula",
  "ponto final", "ponto de interrogação", "nova linha" in Portuguese, and the Spanish words). It can be turned
  off in Settings, Voice and agents. More dictation languages: Português (Portugal), English (UK), Español (México).

Improved

- **Dictation is more accurate and no longer stops by itself.** The browser's recognizer ends after a few
  seconds of silence or about a minute; the microphone now starts again on its own until you press it (or one
  minute passes with nothing heard). On Android phones, Chrome repeated words ("hello hello how hello how
  are you"): each phrase is now taken once. The words go where the cursor is instead of the end of the box,
  the most confident of the recognizer's guesses wins, a sentence starts with a capital letter, and sending
  the message while dictating no longer brings the sent text back. The mic button tooltip shows the language
  it is listening in.
- The Time of a long reply reads `7h 4m` instead of `25440s`.

## 2.14.1 (2026-12-16)

Fixed

- **The page no longer stays blank after a reload in a joined chat.** When the last chat you opened had two AIs
  in it (Call another AI, Join the chat), reloading the page stopped its script before anything was drawn, so the
  list and the chat never showed up. This came in with 2.4.0.

Docs

- **The README has screenshots**: Claude, Codex and Antigravity chats, tool calls with diffs, approvals and
  questions, two AIs in one chat, commands, usage limits, the light theme and the phone layout. They are taken
  from a test copy with demo data.

## 2.14.0 (2026-12-12)

Added

- **Export a chat as PDF, plain text, JSON, HTML or Markdown.** The chat menu in the list now has Export…, the
  chat actions menu (⋯ in the header) has Export chat, and `/export [pdf|txt|json|html|md]` works in the message
  box. PDF opens a clean print page: choose Save as PDF. JSON holds the whole chat as Agents Web stores it.

## 2.13.0 (2026-12-11)

Added

- **Sort the Accounts and Usage tabs.** A Sort menu in each window: Default, Name or AI for both, plus Most room
  left, Most used and Resets soonest in Usage, and Needs sign in first in Accounts. The choice is kept in the
  browser, and the usage panel in the sidebar and the Tokens by model account list follow the Usage order.

Changed

- **Usage is shorter and clearer.** Each limit is one line (name, bar, % used, time to reset; the exact day and
  hour on hover), every account shows the room left under its tightest limit (or Limit reached) at the top, Live
  is a green dot, only the surfaces that used something are listed, and the long Antigravity text folds away.
- **Accounts is shorter.** One line per account with its name, AI, sign in state and email; Rename is a pencil that
  edits in place, Remove is a trash icon, and the sign in folder shows on hover.

## 2.12.0 (2026-12-10)

Added

- **Loops with no wait.** `/loop now <task>` starts the next run as soon as the reply ends, for every AI,
  until the AI says the task is done or you stop it. The loop bar has a **No wait** button that does the same
  for a loop that is already on (if it was waiting, it runs at once), and Settings, Loops has **Start the next
  run right away** for every `/loop` with no interval, instead of the wait the AI picks (up to 60 minutes).

Fixed

- Stopping a Claude loop during a run could bring the loop back when that run scheduled its next one.
- A loop run that is due starts within 5 seconds instead of 15.

## 2.11.0 (2026-12-08)

Added

- **Default model and effort for new chats.** Settings has a new **New chats** section with a model and an
  effort for Claude, Antigravity, Codex and Ollama. Every new chat of that AI starts with them, so you do not
  pick them each time. The chips in a chat still change them for that chat only, and **Default** leaves it to
  the CLI as before. The New chat window shows what each AI will start with and links to the setting.

Changed

- **Antigravity shows its 5-hour session like Claude and Codex.** The bar above the message box now shows
  **5-hour session** with its meter and **Weekly** for the group of models the chat uses (Gemini, or Claude
  and GPT), instead of only the most used limit of each group. The usage panel names the group too.
- The GitHub repository is now `Kxinha/AgentsWeb`. Install commands, the updater and the package metadata use
  the new address. The old one keeps redirecting, so installed copies still update.

## 2.10.0 (2026-12-05)

Added

- **Keep the loop going with another AI.** In Settings, Loops, turn it on and pick the AIs a loop may move to,
  in order, each with its account, model and effort. When a loop run stops at the usage limit, the next AI
  takes the chat over with the whole conversation and the loop runs again right away. The loop bar has an
  **Other AI** button to turn it off or on for that loop, and the chat shows a note saying which AI took over.

Fixed

- **Update checks work when GitHub's API refuses.** GitHub allows 60 API calls an hour per internet address, and
  many homes share one address, so the check often failed with HTTP 403. It now reads the latest release from
  the GitHub website and its SHA256SUMS file, then tries GitLab, before it gives up.
- **Keep only kept the effort of Codex and Ollama.** Switching a chat to Codex dropped the effort you picked.

## 2.9.4 (2026-12-03)

Added

- **Register one MCP server with multiple agents.** Select Claude Code, Antigravity and Codex accounts
  in Connectors to add the same server in one submission. Each account shows its own result and sign-in flow.

## 2.9.3 (2026-12-03)

Fixed

- **Much lower memory use on Linux.** After a few hours the server could hold about 600 MB. The C library
  kept the big buffers of each request (a long chat's JSON, a compressed reply) in per thread memory pools
  that never shrank. Big buffers now go back to the system as soon as they are freed. With 162 real chats,
  the same workload ended at 113 MB instead of 359 MB, with the same speed.
- **Lighter usage refresh.** The token totals of Antigravity, Codex and Ollama no longer read every chat file
  again, once per account, every two minutes. A chat is read again only when it changes, so the totals take
  about 2 ms per account instead of about 110 ms.
- **Fewer Antigravity quota checks.** Each check starts `agy` twice. An idle page now checks at most every
  5 minutes instead of every 2. The end of an Antigravity reply and the **Refresh** button in **Usage** still
  check right away.

## 2.9.2 (2026-12-02)

New

- **Optional local AI with Ollama.** Chat with models you make available on your Ollama service or bring
  Ollama into another chat. Agents Web packages include the integration. Install Ollama and download your
  chosen model separately. The setup dialog checks service and model availability. You can use a smaller
  model on a CPU when there is enough RAM.
- **Setup on Linux and Windows.** The installer explains that agent setup is optional and that Ollama
  and its models are installed separately.

Included from 2.8.1

- **Live Codex usage.** The **5 hours** meter animates during checks and when its percentage changes.
  It uses quota data during replies without sending extra prompts and keeps the last confirmed value
  visible if a check fails.

## 2.8.1 (2026-12-02)

Fixed

- **Live Codex usage.** The **5 hours** limit above the message box animates while checking and when the
  percentage changes. During a reply, the visible tab checks every four seconds and uses quota snapshots
  the Codex session already recorded. It reads the account's quota when needed and refreshes again when the
  reply ends. These checks send no prompts and use no generation tokens.
- **Usage stays readable when a check fails.** The Codex meter keeps the last confirmed value and marks it
  as stale. Codex usage loads independently of the other agents. The meter respects reduced-motion settings.

## 2.8.0 (2026-11-30)

New

- **Connectors.** What `/mcp` does in the terminal, in the page: the MCP servers of every account, with their
  state (connected, needs sign in, failed, off). Sign in to OAuth servers such as Notion from the page, also
  from the phone (paste the address the browser ends on), sign out, remove, and add servers by address and
  headers or by command and environment. **Popular** adds the official Notion server in one click for Claude
  and Codex. Open it from the chat menu, Settings or `/mcp`.
- **Claude in Chrome.** A **Chrome** chip in Claude chats, and `/chrome on` or `/chrome off`, let Claude use your
  own browser through the Claude extension, like `/chrome` in the terminal. The Chrome tab of Connectors shows
  each browser profile with or without the extension and whether a browser is connected, opens the extension or
  reconnect page in a profile, and sets the default for new Claude chats.
- **Models as the CLI lists them.** Claude's Model chip now shows the list `/model` shows in the terminal for
  that account (Default, Opus, Sonnet, Fable, Haiku and the earlier versions), with the same names, instead of
  "Opus (alias)" and fixed model ids. A model the plan cannot use stays in the list and says so ("needs usage
  credits"). The list is read from the CLI without sending a message (no tokens, no MCP servers started, no
  hooks run) and kept for 30 minutes.
- **Default says what it is.** For every AI, Default now names the model and effort it stands for, for example
  "Default (Opus 5.5)" and "Default (Extra high)" in Claude, or "Default (GPT-6.2-Sol)" and "Default (Low)" in
  Codex. They come from the account's own settings (settings.json, config.toml, Antigravity's settings) or
  the model's own default, and replies on Default record the effort they really ran at. The Effort chip lists
  only the levels the chosen model takes, and hides itself for a model that takes none.
- **Readable MCP tool names.** Tool calls and approvals show "Chrome · navigate" or "Notion · search" instead of
  `mcp__claude-in-chrome__navigate`.

## 2.7.0 (2026-11-30)

New

- **Effort for Antigravity.** Antigravity's model list no longer repeats every model once per level
  ("Gemini 4 Neon (Low)", "(Medium)", "(High)"...). Its Model chip lists each model once, and an Effort chip next
  to it picks the level, like for Claude and Codex. Change it at any point of a conversation: the next reply
  uses the new level. Switching models keeps the level you picked, or the nearest one the new model has.
  `/effort high` works in Antigravity chats too, and `/effort default` goes back to Antigravity's own default.
- **Effort next to the model.** For every AI the Effort chip now sits right after the Model chip, so it shows
  on the phone without scrolling the chip row. The same model and effort pickers are in Call another AI.

## 2.6.0 (2026-11-30)

Better on the phone

- **Cleaner chat header.** Once a chat has messages, the agent tabs step aside on small screens and the title
  gets the room. Starting a chat with another agent, Duplicate and Delete live in the chat menu (the dots
  button). Buttons are bigger on touch screens, and the send button says **Queue** while a reply is running.
- **Full access stands out.** The permission chip turns amber when the AI may act without asking.
- **New chat.** Tap anywhere on an account row to start; whether the account is signed in shows next to its
  name.
- **Search.** A clear button, late answers for older words never replace the current list, and a search that
  failed on a network blip runs again.

Fixed

- **Attachments stay with their chat.** A file you attach in one chat no longer goes along with a message you
  send in another. Each chat keeps its own pending files, even while they upload.
- **A slow send keeps what you type next.** When the server answers late, only the text and files that were
  sent get cleared, not what you typed after pressing Send or the draft of a chat you switched to.
- **Deleting a chat with its files keeps shared files.** A fork, or a message waiting in another chat's queue,
  can use the same file. Those files now stay. A chat file damaged by a crash still protects the files it
  names and no longer stops other files from being freed.
- **Safer deletes.** A chat that starts a reply while it is being deleted keeps its CLI sessions, a queued
  message whose send fails goes back to the queue, and a file locked by another program no longer turns a
  finished delete into an error.
- **Installs and updates come from Kxinha/Agents-Web** (and kxinha/agents-web on GitLab). The old account
  names only worked through redirects that could stop at any time.

## 2.5.0 (2026-11-27)

New

- **Terminal keys in the message box.** Up and Down bring back messages you sent before (this chat first, then
  any chat), Shift+Tab switches the permission mode of the chat (for Claude Full access, Accept edits, Plan and
  Ask, and the matching modes of Antigravity and Codex), and Esc twice stops the reply that is running. These
  are the same keys as in the CLIs.
- **@ file mentions.** Type `@` and a list of the files in the chat's folder opens, filtered as you type (from
  `git ls-files` in a repository, so ignored files stay out). Enter or Tab writes `@path` in the message, so the
  AI knows exactly which file you mean.
- **`!` runs a shell command.** A message that starts with `!` runs in the chat's folder instead of going to
  the AI, like `!` in Claude Code and Codex. The command and its output show in the chat as a terminal card with
  the exit code, and the AI gets them with your next message (the other AI of a joined chat too). Commands stop
  after 2 minutes, a long output keeps its start and its end, and a program left running in the background
  does not hold the page.
- **Codex sees pictures.** Images you attach in a Codex chat go to Codex as real images (`codex exec --image`),
  not only as file paths.

Faster

- **Compressed transfers.** The page and the API answers go out gzipped when the browser accepts it. The page
  is about 83 KB instead of 262 KB, and a long chat less than a third of its size. It matters most on the
  phone.
- **Light chats.** Long tool inputs and outputs are cut in the chat download, and a tool card loads its whole
  call when you open it. The biggest chat here went from 1.1 MB to 0.44 MB over the wire.
- **Tool cards built when opened.** Past tool calls build their input and output only when you open them. The
  biggest chat here dropped from about 53,600 page elements to about 3,100 and opens in 63 ms instead of 157 ms.

## 2.4.0 (2026-11-26)

New

- **Codex (OpenAI) is the third AI.** Start a Codex chat next to Claude Code and Antigravity. It runs the Codex
  CLI you already use (`codex exec`), with its models, the effort levels each model offers and three
  permission modes (Full access, Edit in the folder, Read only). Codex can join any chat with **Call another
  AI**, and every joined pair (Claude and Codex, Antigravity and Codex) gets its own mixed colors and both
  marks. The sidebar filter has a Codex tab.
- **Codex sign in from any device.** Accounts, **Sign in with a code** shows a link and a one-time code: open
  the link on the phone or the PC, type the code and the page notices by itself when you are in. **Browser on
  the PC** is there too. Extra Codex accounts get their own `CODEX_HOME`, so logins never mix.
- **Real Codex limits.** Usage and the sidebar show the 5 hour and weekly limits of your ChatGPT plan, read from
  the Codex CLI itself (`codex app-server`, which opens no turn and spends nothing), plus credits when the
  plan has them.
- **Slash commands in the message box.** Type `/` and a command list opens, as in the terminal: arrows to pick,
  Enter runs, Tab completes, Esc closes. Each AI gets its own list. Agents Web runs `/clear`, `/compact` (for
  Antigravity and Codex), `/loop`, `/model`, `/effort`, `/usage` and `/new` itself. Claude chats also list the
  Claude Code commands and skills your CLI reports (`/compact`, `/context`, `/init`, `/review`, your own
  skills...), and Antigravity chats list the commands of `agy /help`. Saved prompts sit in the same list.
- **`/loop`, work that goes on while you are away.** `/loop 30m run the tests and fix what fails` runs the
  task now and again every 30 minutes, and `/loop <task>` lets the AI choose when to run next (1 to 60
  minutes, longer when nothing changes) and stop by itself when the task is done. In Claude chats it is the
  Claude Code `/loop`, and Agents Web keeps its wakeups and scheduled jobs alive after the CLI exits, so they
  no longer die with the session. A bar above the message box shows the run, the mode and the next run, with
  **Run now** and **Stop loop**, and the chat list marks chats with a loop. A loop survives a restart of the
  service and ends with `/loop stop`, after 7 days, or after 3 failed runs in a row, with a note saying why.
- **`/clear` and `/compact` you can see.** `/clear` starts a fresh session in the same chat, and a line in the
  chat marks where the AI forgot everything before it. `/compact` shows a card with the context size before
  and after (Claude), or folds the summary a fresh Antigravity or Codex session starts from.
- **Codex look.** Dark teal and cyan theme with a slow animated background: drifting glows, a faint dot grid,
  floating code symbols and a large Codex mark that spins faster while a reply is being written. A light
  version follows the Light theme.
- **Smoother page.** New messages slide in, dialogs fade in over a blurred backdrop, notices slide up, and the
  open chat has an accent bar in the list.

Changed

- **Void is true black.** Every surface is now `#000` (sidebar, header, messages, box, menus, dialogs), the glow
  of the planet is gone, the stars are fewer and fainter, and only the mascot of the chat's own AI (both in a
  joined chat) drifts at the side.
- **Fewer tokens.** The Rich replies hint is shorter (about 140 tokens, was about 250) and asks for a preview
  only when a chart really helps. Claude chats compact by themselves at 300k tokens of context by default;
  Settings, **Tokens**, **Compact Claude chats at** picks 150k, 200k, 300k, 500k or the CLI default. A **Big
  context** chip with `/compact` appears in the token bar above 150k, because every message re-reads the whole
  context.
- Settings has a **Codex** section for the permission mode of new Codex chats.

## 2.3.1 (2026-11-19)

Fixed

- Opening an old link to a chat that was deleted (the browser may still suggest it while you type the address)
  showed a raw "No such file or directory" error over an empty page. Now it says "This chat no longer exists"
  and opens your most recent chat. The same happens when you click a chat that was just deleted on another
  device.

## 2.3.0 (2026-11-19)

New

- **Void theme.** Settings, Theme, **Void**: pitch black everywhere (sidebar, header, menus, dialogs), with a
  quiet starfield, the curve of a planet glowing just above the message box, and Clawd and the Antigravity mark
  drifting in the empty space at each side of the chat. They move a little more while a reply is being written.
  On a phone Clawd stands on the planet next to the token counter.
- **Smooth scrolling.** The mouse wheel now glides through the chat instead of jumping, and the jump to latest
  button slides down. Touchpads, code blocks and tool output keep their own scrolling. You can turn it off in
  Settings, and it follows the system "reduce motion" setting.
- **Auto scroll setting.** Scroll up to read and the page stays where you are while the reply goes on, with a
  dot on the jump to latest button when new text arrives. Turn **Auto scroll** off in Settings and the page
  never moves by itself. Replies also appear more smoothly, a few letters at a time instead of in chunks.
- **Debates with no limit.** Next to 2 to 10 rounds there is **No limit, until you stop it**. The two AIs go on
  until you press Stop or **End after this reply**.
- **Keep only the other AI.** In a chat with two AIs, **Keep only** (in the header and in Call another AI) lets
  the chat go on with the other AI alone. It becomes the chat's own AI, with its theme, and the one that had the
  chat can come back later with Call another AI. The new AI reads what it missed by itself.
- **Remove** (it was Leave) takes the other AI out and the chat's own AI goes on alone.

Changed

- **Call another AI has nothing to fill in.** The other AI reads the whole conversation by itself, so the dialog
  is just who, the model and how it takes part.
- **Debates are plain conversations.** Neither AI is told it is a debate or given debate rules: each one just
  gets the other's reply, as in a normal chat.
- The chat settings row slides sideways with the mouse wheel and fades at the edge when more is hidden, so
  **Keep only** and **Remove** are easy to reach on narrow windows.

## 2.2.0 (2026-11-19)

New

- **Call another AI.** A new button in the chat header brings a second AI into the conversation you are in:
  Antigravity into a Claude chat, Claude into an Antigravity chat, or another Claude account. Pick who, the
  model, the effort (for Claude) and how it takes part. It reads the chat so far and answers right there, under
  its own name.
- **Join the chat, the two AIs as a team.** With **Join the chat** (the default), every message you send goes
  to both: the chat's own AI answers first and the other one answers right after, with that reply in front of
  it, building on it, fixing what is wrong and adding what is missing instead of repeating it. The page takes a
  joined theme with both marks side by side and a mixed accent color, the box says "Message Claude and
  Antigravity", and the header shows both AIs, with the guest's model and effort and a **Leave** button. If the
  other AI cannot answer (its account was removed, for example) it leaves the chat with a note and your queued
  messages go on.
- **Every reply says who wrote it.** Replies carry the model and effort that wrote them, and in chats with two
  AIs each one has its own color line (orange for Claude, blue to purple for Antigravity).
- **One reply.** The other AI answers once, about the last reply or about what you ask it, and your message to
  it shows "You to Antigravity". The chat's own AI gets that answer with your next message.
- **Debates.** Choose Debate and 2 to 10 rounds, and the two AIs take turns by themselves, answering each
  other's points, while you watch. A bar above the message box shows "Debate with Antigravity, reply 3 of 6"
  and has **End after this reply**. Stop ends it at once, and a message you send in the middle waits for the
  current reply, goes to the chat's own AI, and then the debate goes on. You get one notification at the end,
  not one per turn.
- Each AI keeps its own session, so the other one only gets what it has not seen yet. It never gets more
  freedom than the chat: a chat in Plan mode calls the other AI in Plan mode too. Edit, Retry and Fork keep
  working in chats with another AI, and deleting a chat with its sessions also deletes the other AI's sessions.

## 2.0.0 (2026-11-16)

New

- **Packages for every big Linux family.** Each release now has a `.deb` (Debian, Ubuntu and derivatives), an
  `.rpm` (Fedora, RHEL, AlmaLinux, Rocky, openSUSE), a pacman package (Arch and derivatives) and an AppImage with
  its own Python for anything else, all with a prebuilt tray icon. `install.sh --package` picks and installs
  the right package for you.
- **Windows 10 and 11.** `AgentsWeb-Setup-<version>.exe` installs for your user without administrator rights,
  with its own Python, a tray icon (Open, Pair phone, Restart, Start on login, Quit), a Start menu entry and an
  entry in Apps. In PowerShell, `irm https://raw.githubusercontent.com/Kxinha/Agents-Web/main/install.ps1 | iex`
  downloads it, checks its SHA256 and installs it.
- **Automatic updates.** Agents Web looks for a new release two minutes after it starts and then twice a day.
  The per user install, the AppImage and Windows install it by themselves when no reply has run for 10 minutes;
  the service restarts and an open page reloads. Packages show a notice and install with one click and your
  password. Settings, Updates, has Install, Notify or Off, says how this copy was installed, and shows the error
  of a failed update. A green dot on Settings marks a new release.
- **Every download is checked.** Updates and both installers refuse a file whose SHA256 does not match the
  release's `SHA256SUMS` (or GitHub's own digest), and refuse to install when there is no sum at all.
- **One line installer for more distributions.** `install.sh` was for Arch and Fedora. It now also knows Debian,
  Ubuntu, RHEL, AlmaLinux, Rocky and openSUSE, and downloads the release file with the prebuilt tray icon, so it
  no longer needs gcc or the libsystemd headers.
- **Releases are built and tested by CI.** The files are built in the official distribution containers. Each one
  is installed, used, updated from an older build and removed on 9 Linux distributions (20 combinations) and on
  Windows Server 2022 and 2025, and a passing `v*` tag is published with its `SHA256SUMS`.
- `agents-web update` now runs the same checked update as the page, with sudo for packages.

## 1.8.0 (2026-11-15)

New

- **Switch account at the limit.** Settings, Claude accounts. When a reply stops because the account reached its
  usage limit, the chat moves by itself to the Claude account with the most room left and goes on with
  "Continue where you left off.". The reply shows a note ("EmpresaGabriel reached its limit, so the chat moved
  to Kxinha") and the message sent for you is tagged "automatic". It stops when every account is at its limit.
  Off by default; the limit card has a "Switch by itself next time" button to turn it on.
- **One memory for all accounts.** Claude Code keeps its memory per login, so a chat on a second account did not
  see what Claude learned on the first one. Now every Claude account reads and writes the memory of the main
  account (the first one, your `~/.claude`) for the same project. The memories the other accounts already had
  are merged in once, with a backup of the old index. On by default; Settings, Claude accounts, turns it off.
- **Model and effort stay the same after a move.** A chat that used the account's default model or effort gets
  them pinned when it changes account, so it does not suddenly run on the other account's defaults. The toast
  says what was kept.
- **A better limit card.** It reads fresh usage for each account, puts the accounts with the most room first,
  marks the ones that are full and says how big the conversation is (the next account reads all of it again).
- `tests/e2e_contas.py`: an end to end check of account moves with the real `claude` CLI and two of your own
  accounts (round trip, tool calls, an edited branch, a fork, `claude --resume` in a terminal and the shared
  memory). Run it by hand; it costs about 15 short Haiku replies.

Fixes

- Moving a chat to another account is now all or nothing. Before, an error halfway (a full disk, a permission
  problem) could leave part of the session on each account. Now every file is moved or nothing is, and the
  chat says the move failed and stays where it was.
- "Continue on <account>" replaced the text you were typing with "Continue where you left off.". Now it sends
  that line and leaves your draft and attachments alone.
- The limit card used the limits saved at the end of the last reply, which could be hours old. Now it uses the
  same fresh numbers as the Usage panel.
- The limit card had no inner padding, because a rule of the Usage panel matched it too.
- A model pinned after a move showed its raw id in the Model chip.
- `POST /api/chats/<id>/conta` answers 400 with a clear message instead of 500 when the move fails, and returns
  `fixado` with the model and effort it pinned.

## 1.7.0 (2026-11-15)

New

- **Hide the chat list.** The button next to the logo (or Ctrl+B) folds the sidebar into a thin icon rail, so
  the chat gets the whole window. The rail has New chat, Search, Chats (opens the list over the chat), usage,
  accounts, phone and Settings. A badge counts chats that wait for you, and a small ring shows the session
  limit of the account in use. The choice is remembered.
- **Light theme.** Settings, Appearance, Theme: Dark, Light or System (follows the desktop). Both the Claude and
  the Antigravity look have a light version, and html previews in replies follow it.
- **Chat width and text size.** Normal, Wide or Full width for the conversation, and four text sizes.
- **Syntax highlighting** in code blocks (JavaScript/TypeScript, Python, shell, C/C++/Java, Go, Rust, SQL, JSON,
  CSS, HTML/XML, YAML/TOML/INI, diff and Lua), without any library. Code blocks also get a Wrap button for long
  lines and show their line count.
- **Grouped tool calls.** Three or more tool calls in a row fold into one line with the tool names, the lines
  added and removed and any failures. During a reply the group stays open until the agent starts writing text.
- **Saved prompts.** The new button in the message box (or "/" at the start of a message) lists your prompts;
  arrows and Enter pick one. Save the current message as a prompt in one click, and rename, reorder or delete
  them in "Manage prompts". The first three show up as cards in an empty chat. Stored on the PC, so the phone
  sees them too.
- **Image viewer.** Click an image in a reply or an attachment to see it large; Escape closes it.
- **Keyboard shortcuts.** Ctrl+B (chat list), Ctrl+Shift+O (new chat), Alt+Up and Alt+Down (previous and next
  chat), Ctrl+, (Settings), "/" to focus the message box and "?" or Ctrl+/ for the list of shortcuts.
- **Recent chats** on the start screen, to pick up where you left off.
- **Times in the chat list**: each chat shows when it last changed (5m, 3h, Mon, 12 Nov).
- **Copy on your own messages**, and long messages you sent fold after 14 lines with Show more.
- New endpoint `POST /api/prompts`; `GET /api/estado` returns the prompts.

Changes

- Copy buttons say "Copied" in place instead of only showing a toast, and copying also works over plain http
  on the phone.
- On phones the stats bar above the message box is one row that scrolls sideways, instead of taking two or
  three lines.
- The Settings dialog has an Appearance section and a link to Manage prompts.

Fixes

- The glow behind the Antigravity theme did not pulse and drew a faint red frame, because the dictation button
  had an animation with the same name.

## 1.6.0 (2026-11-15)

New

- **Smart titles.** A new chat gets a short title written by Claude Haiku, like "Ryzen 9950X3D compatibility"
  instead of the first 60 characters of your message. It appears about 2 seconds after you send, while the
  reply is still coming in. Very short first messages ("hi", only a file) are named after the reply. The
  Claude Code session gets the same name, so `claude --resume` shows it too. Costs about 800 tokens per chat
  and can be turned off in Settings.
- **Name old chats.** Settings, Old chat titles, gives a title to every chat still named after its first
  message (up to 100 at a time, with progress). Titles you typed yourself are never touched.
- **Name it with AI** in the chat menu, for any single chat.
- Without smart titles the first message still becomes a tidier title: links turn into their last path part,
  the first letter is a capital, and the cut falls between words with an ellipsis.

Changes

- Empty "New chat" entries no longer pile up. A chat you open and leave without a message is removed, "New
  chat" reuses the empty chat you are in, and leftovers from other devices are removed after a week. Chats
  with changed settings, pinned chats and chats with a draft are always kept.
- The sidebar no longer shows `~` for chats in your home folder.

## 1.5.0 (2026-11-15)

New

- **Continue on another account.** When a Claude reply stops because the account reached its usage limit,
  a card offers "Continue on <account>" for every other Claude account, with how much of its 5-hour limit
  is used. One click moves the conversation and Claude picks up where it stopped.
- The Account chip of a Claude chat now works after the first message too. The CLI session (transcript,
  subagents, file history) moves to the config folder of the new account, where `claude --resume` finds
  it. A session another chat of the old account still uses is copied instead of moved.
- New endpoint `POST /api/chats/<id>/conta`.

## 1.4.1 (2026-11-15)

Fixes

- "Update now" could stop halfway when the tray runs inside a systemd unit (for example one started with
  `systemd-run`). Stopping the tray ended the unit, and systemd killed the installer with it. The update now
  runs in a unit of its own (`agents-web-update-<time>`), and the restarted tray lives on in it. Without
  systemd it runs in its own session as before.

## 1.4.0 (2026-11-15)

New

- **Approvals in the page (Claude).** Claude chats now talk to the CLI over stdio, so a permission prompt
  becomes a card in the chat instead of a silent denial. Allow, deny with a note for Claude, or "Always allow
  <tool> here" for the rest of that chat. The header shows the tools a chat always allows, and one click makes
  Claude ask again.
- **Questions and plans.** When Claude asks a question (AskUserQuestion), the card shows its options and a
  field for your own answer. In "Plan first, then approve" mode the plan is shown in full, and you approve it
  with edits accepted automatically or with Claude asking before each change, or send it back with a note.
- **Diffs.** Edits and new files show a colored diff with line numbers, both on the approval card and in the
  finished tool call, with a +/− count in the tool summary.
- **Edit, retry and fork (Claude).** Edit a message you sent or send it again, and the reply below it is
  replaced. Fork any reply into a new chat that continues from there. The original conversation stays in
  Claude Code untouched, because each of these branches the CLI session (`--resume-session-at`,
  `--fork-session`).
- **Export as Markdown** from the chat menu in the sidebar.
- **Updates from the page.** Settings, Updates, checks GitHub (or GitLab, for installs from the mirror) when you
  click, shows the release notes and installs the new version. The page reloads by itself.
- **Installable app.** A web app manifest and icons, so "Add to home screen" and "Install app" give a proper
  icon and a window of its own.
- Stop is now a clean interrupt of the CLI, with a kill only if it does not answer within 4 seconds.
- `AGENTS_WEB_CONFIG_DIR` and `AGENTS_WEB_DATA_DIR` run a second, separate instance (for tests, or to try a
  version).

Changes

- The permission modes have clearer names. "Manual" is now "Ask before each action" and works, because
  prompts reach the page.
- The root relay socket of an instance on another port is `agents-web-pk-<port>.sock`, so a second instance
  never touches the socket of the main one.
- `agents-web update` uses the GitLab installer when the app was installed from GitLab.

Notes

- Edit, retry and fork work on replies made with 1.4.0 or later. Older messages do not have the reference
  the CLI needs to branch.
- Antigravity chats keep their permission modes as before. The agy CLI has no stdio prompt in print mode.

## 1.3.1 (2026-11-15)

Fixes

- A chat whose account was removed in Accounts no longer runs silently with the default Claude login. Sending
  now says so and how to fix it.
- Revoking a paired device removes exactly that device. Before, the id was matched as a prefix.
- An `X-Token` header or PIN with non-ASCII characters got a 500 error instead of being refused.
- Two runs saving the same file at once (for example the usage limits) could mix their writes. Every write
  now has its own temporary file.
- Connections from a phone that went away mid stream are closed after 5 idle minutes instead of keeping a
  thread forever.
- Folders without read permission give a clear error in the folder picker instead of a 500.
- Paths were shown with `~` when they only began with the same letters as the home folder
  (`/home/ann2` looked like `~2`).
- `--uninstall --purge` deleted the wrong folders when `XDG_CONFIG_HOME` or `XDG_DATA_HOME` were set, and
  left the "Start on login" entry behind.
- Errors from the Accounts, Mobile, duplicate and folder buttons now show up instead of failing silently.

Improvements

- Unsent text is kept per chat, also after a reload.
- Ctrl+K (Cmd+K) jumps to the search box, Escape clears it.
- A button jumps back to the latest message when you scrolled up.
- "Last seen" of paired devices survives a restart.
- The tray keeps the log of the previous run as `server.log.1`.
- End to end tests (`tests/`) with a fake Claude CLI, and GitHub Actions for the tests, the tray build and
  `shellcheck`.

## 1.3.0 (2026-11-14)

First public release.

- Web interface for the Claude Code CLI and the Antigravity CLI, with streaming replies, thinking, tool
  calls and their output, a message queue, stop, search and per chat model, effort and permission mode.
- Several Claude accounts, each with its own `CLAUDE_CONFIG_DIR`, and a terminal sign-in from the page.
- Session and weekly usage limits and tokens per model.
- Terminal sessions of both CLIs in the sidebar (open, continue, rename, delete).
- Pinned chats and a resizable, compact sidebar.
- Rich replies with themed live previews of html and svg blocks and inline files.
- Phone pairing with a PIN or QR code, https on the same port with a name constrained local CA,
  dictation and notifications.
- Root approvals from the browser for `pkexec`.
- Tray icon (StatusNotifierItem), `agents-web` launcher, and a curl installer for Arch Linux and Fedora.
