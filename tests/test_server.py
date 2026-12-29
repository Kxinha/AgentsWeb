#!/usr/bin/env python3
# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later

"""End to end tests for src/server.py (Python standard library only).

Each run starts the real server in a throwaway HOME, on a free port, with a fake `claude` binary
that speaks the stream-json protocol. Nothing touches your real chats, logins or quota.

    python3 -m unittest discover -s tests -v
"""
import gzip
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
DEBATE_MAX = 10   # the server's cap on counted debates (rounds)
import textwrap
import time
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# AGENTS_WEB_TEST_SERVER tests an installed copy instead (the package tests in CI use it)
SERVIDOR = Path(os.environ.get("AGENTS_WEB_TEST_SERVER") or RAIZ / "src" / "server.py")
SID = "0b6f3c2e-6d55-4f3e-9a51-1f2e3d4c5b6a"

# A tiny stand-in for the Claude Code CLI. It logs its argv and what it reads on stdin, then answers in
# stream-json, with the same control protocol as `claude -p --input-format stream-json
# --permission-prompt-tool stdio` (permission requests, questions, plans, interrupt).
FAKE_CLAUDE = textwrap.dedent(f"""\
    #!{sys.executable}
    import json, os, sys, time
    args = sys.argv[1:]
    H = os.environ["HOME"]
    def log(nome, d):
        with open(H + "/" + nome, "a") as f:
            f.write(json.dumps(d) + "\\n")
    if "--no-session-persistence" in args and "--input-format" in args:
        # the page reading /model's list: control requests only, never a message (models per config folder:
        # a file "modelos.json" there replaces the list, "sem-modelos" makes the CLI fail like a signed out one)
        pasta = os.environ.get("CLAUDE_CONFIG_DIR") or H + "/.claude"
        log("claude-modelos.jsonl", {{"conta": os.environ.get("CLAUDE_CONFIG_DIR", ""), "args": args}})
        if os.path.exists(pasta + "/sem-modelos"):
            sys.exit(1)
        ms = [{{"value": "default", "resolvedModel": "claude-fake-opus-9", "displayName": "Default (recommended)",
               "description": "Fake Opus 9 \u00b7 Best for everyday tasks", "supportsEffort": True,
               "supportedEffortLevels": ["low", "medium", "high", "xhigh", "max"]}},
              {{"value": "opus", "resolvedModel": "claude-fake-opus-9", "displayName": "Fake Opus 9",
               "description": "For complex work", "supportsEffort": True,
               "supportedEffortLevels": ["low", "medium", "high", "xhigh", "max"]}},
              {{"value": "sonnet", "resolvedModel": "claude-fake-sonnet-9", "displayName": "Fake Sonnet 9",
               "description": "Efficient", "supportsEffort": True, "supportedEffortLevels": ["low", "medium", "high"]}},
              {{"value": "claude-fake-haiku-1", "resolvedModel": "claude-fake-haiku-1", "displayName": "Fake Haiku 1",
               "description": "Fastest"}},
              {{"value": "claude-fake-pago", "resolvedModel": "claude-fake-pago", "displayName": "Fake Paid 1",
               "description": "Needs credits", "supportsEffort": True, "supportedEffortLevels": ["low", "high"]}}]
        if os.path.exists(pasta + "/modelos.json"):
            ms = json.load(open(pasta + "/modelos.json"))
        efeito = {{"claude-fake-opus-9": "xhigh", "claude-fake-sonnet-9": "medium"}}
        real = {{m["value"]: m["resolvedModel"] for m in ms}}
        atual = "default"
        for linha in sys.stdin:
            d = json.loads(linha)
            r = d.get("request") or {{}}
            resp = {{}}
            if r.get("subtype") == "initialize":
                resp = {{"models": ms, "account": {{}}}}
            elif r.get("subtype") == "set_model" and r.get("model") == "claude-fake-pago":
                print(json.dumps({{"type": "control_response", "response": {{"subtype": "error", "request_id": d["request_id"],
                    "error": "API error: 429 Usage credits are required for this model \u00b7 model not changed"}}}}), flush=True)
                continue
            elif r.get("subtype") == "set_model":
                atual = r.get("model") or "default"
            elif r.get("subtype") == "get_settings":
                resp = {{"applied": {{"model": real[atual], "effort": efeito.get(real[atual])}}}}
            print(json.dumps({{"type": "control_response", "response": {{"subtype": "success",
                                "request_id": d["request_id"], "response": resp}}}}), flush=True)
        sys.exit(0)
    if "--no-session-persistence" in args:   # the short call that names a chat
        entrada = sys.stdin.read()
        log("claude-titulo.jsonl", {{"args": args, "stdin": entrada, "conta": os.environ.get("CLAUDE_CONFIG_DIR", "")}})
        if "no title" in entrada:
            print(json.dumps({{"is_error": True, "result": "error"}}))
        else:
            print(json.dumps({{"type": "result", "is_error": False, "result": '"Fake title."'}}))
        sys.exit(0)
    if args[:1] == ["mcp"]:
        os.execv(sys.executable, [sys.executable, os.path.dirname(os.path.abspath(__file__)) + "/fake-mcp", "claude"] + args[1:])
    log("claude-args.jsonl", args)
    log("claude-env.jsonl", {{"conta": os.environ.get("CLAUDE_CONFIG_DIR", "")}})
    if args[:2] == ["auth", "status"]:
        print(json.dumps({{"loggedIn": True, "email": "test@example.invalid", "subscriptionType": "pro"}}))
        sys.exit(0)
    def ler():
        l = sys.stdin.readline()
        if not l:
            return None
        d = json.loads(l)
        log("claude-stdin.jsonl", d)
        return d
    def out(d):
        print(json.dumps(d))
        sys.stdout.flush()
    def ate_fechar():
        while ler() is not None:
            pass
    def interrompido(d):
        if d.get("type") == "control_request" and d["request"].get("subtype") == "interrupt":
            out({{"type": "control_response", "response": {{"subtype": "success", "request_id": d["request_id"]}}}})
            out({{"type": "result", "subtype": "error_during_execution", "is_error": True, "session_id": "{SID}"}})
            ate_fechar()
            sys.exit(0)
    def pede(nome, entrada, rid):
        out({{"type": "control_request", "request_id": rid, "request": {{"subtype": "can_use_tool",
             "tool_name": nome, "display_name": nome, "input": entrada, "tool_use_id": "tu-" + rid}}}})
        while True:
            d = ler()
            if d is None:
                sys.exit(5)
            interrompido(d)
            if d.get("type") == "control_response" and d["response"].get("request_id") == rid:
                return d["response"]["response"]
    c = ((ler() or {{}}).get("message") or {{}}).get("content")
    if isinstance(c, list):
        c = "\\n".join(b.get("text", "") for b in c if isinstance(b, dict))
    prompt = c or ""
    with open(H + "/claude-args.jsonl") as f:
        n = len(f.read().splitlines())
    out({{"type": "system", "subtype": "init", "session_id": "{SID}", "model": "claude-fake-1",
         "permissionMode": "bypassPermissions", "slash_commands": ["compact", "context", "loop", "fakeskill", "doctor"],
         "terminal_slash_commands": ["doctor"], "skills": ["fakeskill", "loop"]}})
    if prompt.strip() == "/compact":
        out({{"type": "system", "subtype": "status", "status": "compacting", "session_id": "{SID}"}})
        out({{"type": "system", "subtype": "compact_boundary", "session_id": "{SID}",
             "compact_metadata": {{"trigger": "manual", "pre_tokens": 19553, "post_tokens": 5815}}}})
        out({{"type": "user", "message": {{"role": "user", "content": "<local-command-stdout>Compacted </local-command-stdout>"}}}})
        out({{"type": "result", "subtype": "success", "is_error": False, "result": "", "num_turns": 0, "session_id": "{SID}"}})
        ate_fechar()
        sys.exit(0)
    if prompt.strip() == "/context":
        out({{"type": "user", "message": {{"role": "user", "content": "<local-command-stdout>## Context Usage 11.9k</local-command-stdout>"}}}})
        out({{"type": "result", "subtype": "success", "is_error": False, "result": "", "num_turns": 0, "session_id": "{SID}"}})
        ate_fechar()
        sys.exit(0)
    if prompt.startswith("schedule wakeup") or prompt.startswith("cron create") or prompt.startswith("cron delete"):
        if prompt.startswith("schedule wakeup"):
            nome, e, res = "ScheduleWakeup", {{"delaySeconds": 120, "prompt": "/loop check the build", "reason": "waiting"}}, "Next wakeup scheduled"
        elif prompt.startswith("cron create"):
            nome, e, res = "CronCreate", {{"cron": "*/5 * * * *", "prompt": "run the tests", "recurring": True}}, "Scheduled recurring job 4355afb5 (Every 5 minutes)."
        else:
            nome, e, res = "CronDelete", {{"id": "4355afb5"}}, "Cancelled job 4355afb5."
        out({{"type": "assistant", "message": {{"id": "m0", "content": [{{"type": "tool_use", "id": "tw1", "name": nome, "input": e}}]}}}})
        out({{"type": "user", "message": {{"content": [{{"type": "tool_result", "tool_use_id": "tw1", "content": res}}]}}}})
    if os.path.exists((os.environ.get("CLAUDE_CONFIG_DIR") or H + "/.claude") + "/limitado"):
        # an account at its usage limit, as the real CLI reports it
        out({{"type": "rate_limit_event", "rate_limit_info": {{"status": "rejected", "rateLimitType": "five_hour",
             "resetsAt": int(time.time()) + 3600}}}})
        out({{"type": "result", "subtype": "success", "is_error": True, "session_id": "{SID}",
             "result": "You've hit your 5-hour limit · resets 5am (UTC)"}})
        ate_fechar()
        sys.exit(0)
    if "slow" in prompt:
        time.sleep(1.5)
    if "hang" in prompt:
        while True:
            d = ler()
            if d is None:
                sys.exit(5)
            interrompido(d)
    # (a loop run: the task, not the note in front of it, which names the stop marker)
    reply = "echo: " + prompt.strip().splitlines()[-1 if prompt.startswith("[Agents Web loop") else 0]
    if "your team finished round" in prompt:
        if os.path.exists(H + "/team-more") and "finished round 1" in prompt:
            reply = "One more fix.\\n<<task Codex>>\\nfix the bug\\n<<end>>"
        else:
            reply = "All checked, done."
    elif "team plan" in prompt and "lead a team" in prompt:
        reply = ("Here is the plan.\\n<<task Codex>>\\nwrite the tests\\n<<end>>\\n<<task gemini>>\\nwrite the docs\\n"
                 "<<task Nobody>>\\nlost task\\n<<end>>\\n<<task codex>>\\nand run them\\n<<end>>")
    if prompt.startswith("ask tool"):
        r = pede("Bash", {{"command": "ls /"}}, "r1")
        reply = "tool " + r["behavior"] + (": " + r["message"] if r.get("message") else "")
    elif prompt.startswith("ask question"):
        r = pede("AskUserQuestion", {{"questions": [{{"question": "Pick a color?", "header": "Color",
                 "options": [{{"label": "Red", "description": "warm"}}, {{"label": "Blue", "description": "cool"}}],
                 "multiSelect": False}}]}}, "r2")
        reply = ("answers " + json.dumps(r["updatedInput"]["answers"])) if r["behavior"] == "allow" else "no answer"
    elif prompt.startswith("ask plan"):
        r = pede("ExitPlanMode", {{"plan": "# Plan\\n\\n1. Do it"}}, "r3")
        reply = "plan " + r["behavior"] + " " + json.dumps(r.get("updatedPermissions") or [])
    elif prompt.startswith("ask edit "):
        alvo = prompt.split(" ", 2)[2].strip()
        e = {{"file_path": alvo, "old_string": "beta", "new_string": "BETA"}}
        out({{"type": "assistant", "message": {{"id": "m0", "content": [{{"type": "tool_use", "id": "tu1",
             "name": "Edit", "input": e}}]}}}})
        r = pede("Edit", e, "r4")
        if r["behavior"] == "allow":
            with open(alvo) as f:
                orig = f.read()
            with open(alvo, "w") as f:
                f.write(orig.replace("beta", "BETA", 1))
            out({{"type": "user", "message": {{"content": [{{"type": "tool_result", "tool_use_id": "tu1",
                 "content": "The file has been updated."}}]}}, "tool_use_result": {{"filePath": alvo,
                 "oldString": "beta", "newString": "BETA", "originalFile": orig, "structuredPatch": [
                 {{"oldStart": 1, "oldLines": 3, "newStart": 1, "newLines": 3,
                   "lines": [" alpha", "-beta", "+BETA", " gamma"]}}]}}}})
            reply = "edited"
        else:
            out({{"type": "user", "message": {{"content": [{{"type": "tool_result", "tool_use_id": "tu1",
                 "content": r.get("message", ""), "is_error": True}}]}}}})
            reply = "edit denied"
    out({{"type": "stream_event", "event": {{"type": "content_block_delta",
         "delta": {{"type": "text_delta", "text": reply}}}}}})
    out({{"type": "assistant", "uuid": "uuid-" + str(n), "message": {{"id": "msg1",
         "content": [{{"type": "text", "text": reply}}], "usage": {{"input_tokens": 7, "output_tokens": 3}}}}}})
    out({{"type": "result", "usage": {{"input_tokens": 7, "output_tokens": 3}}, "total_cost_usd": 0.001,
         "num_turns": 1, "session_id": "{SID}"}})
    ate_fechar()  # like the real CLI, which exits once its stdin closes
""")


# A tiny stand-in for the Antigravity CLI (`agy --output-format stream-json -p <prompt>`): it logs its argv
# and answers with the last line of the prompt, always in the same conversation.
FAKE_AGY = textwrap.dedent(f"""\
    #!{sys.executable}
    import json, os, sys
    args = sys.argv[1:]
    if args[:1] == ["mcp"]:
        os.execv(sys.executable, [sys.executable, os.path.dirname(os.path.abspath(__file__)) + "/fake-mcp", "agy"] + args[1:])
    if args == ["models"]:   # its model ids end with the effort level, like the real one
        print("Fetching available models...")
        for line in ["gemini-fake-pro-low\tGemini Fake Pro (Low)", "gemini-fake-pro-high\tGemini Fake Pro (High)",
                     "gemini-fake-pro-xhigh\tGemini Fake Pro (XHigh)", "gemini-fake-flash-low\tGemini Fake Flash (Low)",
                     "gemini-fake-flash-high\tGemini Fake Flash (High)", "fake-orchestrator\tOrchestrator (Neon)"]:
            print(line)
        sys.exit(0)
    with open(os.environ["HOME"] + "/agy-args.jsonl", "a") as f:
        f.write(json.dumps(args) + "\\n")
    prompt = args[args.index("-p") + 1] if "-p" in args else ""
    linhas = [l for l in prompt.strip().splitlines() if l.strip()]
    reply = "agy: " + (linhas[-1] if linhas else "")
    def out(d):
        print(json.dumps(d))
        sys.stdout.flush()
    out({{"event": "init", "conversation_id": "agy-conv-1", "init": {{"model": "gemini-fake"}}}})
    out({{"event": "step_update", "step_update": {{"step_type": "agent_response", "text_delta": reply,
         "state": "DONE", "usage": {{"input_tokens": 5, "output_tokens": 2}}}}}})
    out({{"event": "result", "result": {{"status": "SUCCESS", "response": reply, "conversation_id": "agy-conv-1",
         "usage": {{"input_tokens": 5, "output_tokens": 2}}, "num_turns": 1}}}})
""")


# A tiny stand-in for the Codex CLI: `codex exec --json [...] [resume <id>] -` with the prompt on stdin,
# plus the read-only commands Agents Web uses (login status, debug models, app-server).
FAKE_CODEX = textwrap.dedent(f"""\
    #!{sys.executable}
    import json, os, sys
    from datetime import datetime, timezone
    from pathlib import Path
    import time
    args = sys.argv[1:]
    if args[:1] == ["mcp"]:
        os.execv(sys.executable, [sys.executable, os.path.dirname(os.path.abspath(__file__)) + "/fake-mcp", "codex"] + args[1:])
    home = os.environ.get("CODEX_HOME") or os.environ["HOME"] + "/.codex"
    with open(os.environ["HOME"] + "/codex-args.jsonl", "a") as f:
        f.write(json.dumps({{"args": args, "codex_home": os.environ.get("CODEX_HOME", "")}}) + "\\n")
    def out(d):
        print(json.dumps(d))
        sys.stdout.flush()
    if args[:2] == ["login", "status"]:
        print("Logged in using ChatGPT")
        sys.exit(0)
    if args[:2] == ["login", "--device-auth"]:
        if os.path.exists(os.environ["HOME"] + "/codex-login-mudo"):
            sys.exit(1)
        print("\x1b[1mOpen this link:\x1b[0m https://auth.example.invalid/codex/device.")
        print("Enter this one-time code: ABCD-12345")
        sys.stdout.flush()
        sys.exit(0)
    if args[:2] == ["debug", "models"]:
        out({{"models": [
            {{"slug": "gpt-fake-1", "display_name": "GPT Fake 1", "visibility": "list", "priority": 1,
              "default_reasoning_level": "medium",
              "supported_reasoning_levels": [{{"effort": "low"}}, {{"effort": "medium"}}, {{"effort": "high"}}]}},
            {{"slug": "gpt-hidden", "display_name": "Hidden", "visibility": "hide", "priority": 2}}]}})
        sys.exit(0)
    if args[:1] == ["app-server"]:
        for linha in sys.stdin:
            d = json.loads(linha)
            if d.get("method") == "initialize":
                out({{"id": d["id"], "result": {{"userAgent": "fake"}}}})
                # the real server also sends requests and notifications of its own, with ids of its own
                out({{"id": 7, "method": "account/chatgptAuthTokens/refresh", "params": {{}}}})
                out({{"method": "account/updated", "params": {{}}}})
            elif d.get("method") == "account/rateLimits/read":
                if os.path.exists(home + "/rate-limits-offline"):
                    out({{"id": d["id"], "error": {{"message": "Usage endpoint offline"}}}})
                    continue
                pct = 12
                if os.path.exists(home + "/rate-limits-percent"):
                    with open(home + "/rate-limits-percent") as f:
                        pct = int(f.read())
                out({{"id": d["id"], "result": {{"ordinaryUsageAllowed": True, "rateLimits": {{
                    "limitId": "codex", "planType": "plus",
                    "primary": {{"usedPercent": pct, "windowDurationMins": 300, "resetsAt": 1900000000}},
                    "secondary": {{"usedPercent": 40, "windowDurationMins": 10080, "resetsAt": 1900500000}}}}}}}})
            elif d.get("method") == "account/read":
                out({{"id": d["id"], "result": {{"account": {{"type": "chatgpt", "email": "fake@example.com",
                                                              "planType": "plus"}}}}}})
        sys.exit(0)
    if args[:1] != ["exec"]:
        sys.exit(2)
    prompt = sys.stdin.read()
    with open(os.environ["HOME"] + "/codex-prompts.jsonl", "a") as f:
        f.write(json.dumps(prompt) + "\\n")
    tid = args[args.index("resume") + 1] if "resume" in args else "019a0000-0000-7000-8000-00000000c0de"
    linhas = [l for l in prompt.strip().splitlines() if l.strip()]
    ultima = linhas[-1] if linhas else ""
    out({{"type": "thread.started", "thread_id": tid}})
    out({{"type": "turn.started"}})
    if ultima == "quota stream":
        p = Path(home) / "sessions" / ("rollout-test-" + tid + ".jsonl")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({{"timestamp": datetime.now(timezone.utc).isoformat(), "type": "event_msg",
                     "payload": {{"type": "token_count", "rate_limits": {{"limit_id": "codex",
                     "primary": {{"used_percent": 37, "window_minutes": 300, "resets_at": 1900000000}},
                     "secondary": {{"used_percent": 41, "window_minutes": 10080, "resets_at": 1900500000}}}}}}}}) + "\\n")
        for _ in range(100):
            if (Path(home) / "quota-stream-finish").exists():
                break
            time.sleep(.05)
    if "fail" in ultima:
        out({{"type": "error", "message": "Reconnecting... 1/5"}})
        out({{"type": "turn.failed", "error": {{"message": "the fake model failed"}}}})
        sys.exit(1)
    out({{"type": "item.completed", "item": {{"id": "item_0", "type": "reasoning", "text": "**Thinking** about it"}}}})
    if "slow" in ultima:
        import time
        time.sleep(3)
    if "run" in ultima:
        out({{"type": "item.started", "item": {{"id": "item_1", "type": "command_execution", "command": "bash -lc ls",
             "aggregated_output": "", "exit_code": None, "status": "in_progress"}}}})
        out({{"type": "item.completed", "item": {{"id": "item_1", "type": "command_execution", "command": "bash -lc ls",
             "aggregated_output": "a.txt\\n", "exit_code": 0, "status": "completed"}}}})
    reply = "codex: " + ultima
    if "stop the loop" in ultima:
        reply += "\\n<<loop stop>>"
    elif "loop again" in ultima:
        reply += "\\n<<loop next=5>>"
    out({{"type": "item.completed", "item": {{"id": "item_2", "type": "agent_message", "text": reply}}}})
    out({{"type": "turn.completed", "usage": {{"input_tokens": 1200, "cached_input_tokens": 1000, "output_tokens": 30,
         "reasoning_output_tokens": 10}}}})
""")


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# `claude|codex|agy mcp ...`: the fakes hand these to one stand-in that keeps the servers in a JSON file per AI and
# config folder, prints them the way each CLI does, and signs in like the real ones: only from a terminal, with an
# authorization link whose redirect_uri is a localhost port it listens on (code "good" signs in).
FAKE_MCP = textwrap.dedent(f"""\
    #!{sys.executable}
    import json, os, sys, threading, time, http.server, urllib.parse
    ag, args = sys.argv[1], sys.argv[2:]
    H = os.environ["HOME"]
    pasta = os.environ.get("CLAUDE_CONFIG_DIR") or os.environ.get("CODEX_HOME") or "padrao"
    with open(H + "/mcp-args.jsonl", "a") as f:
        f.write(json.dumps({{"ag": ag, "args": args, "pasta": pasta, "browser": os.environ.get("BROWSER", "")}}) + "\\n")
    if ag == "agy":
        arq = H + "/.gemini/config/mcp_config.json"
    else:
        arq = H + "/mcp-" + ag + "-" + os.path.basename(pasta) + ".json"
    def ler():
        try:
            d = json.load(open(arq))
        except (OSError, ValueError):
            d = {{}}
        return d.get("mcpServers", {{}}) if ag == "agy" else d
    def grava(d):
        os.makedirs(os.path.dirname(arq), exist_ok=True)
        json.dump({{"mcpServers": d}} if ag == "agy" else d, open(arq, "w"))
    sv = ler()
    def sair(msg, cod=1):
        print(msg)
        sys.exit(cod)
    def entrar(nome):
        if not sys.stdin.isatty():
            sair("Error: this command needs an interactive terminal")
        fim = {{}}
        class Volta(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                fim["code"] = (q.get("code") or [""])[0]
                self.send_response(200 if fim["code"] == "good" else 400)
                self.end_headers()
                self.wfile.write(b"done")
                threading.Thread(target=srv.shutdown).start()
            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), Volta)
        porta = srv.server_address[1]
        url = ("https://auth.example.invalid/authorize?client_id=fake&redirect_uri=" +
               urllib.parse.quote(f"http://localhost:{{porta}}/callback", safe="") + "&state=s1")
        print("Authenticating with " + nome + "...")
        # in two writes, cut inside the link and its escape: the reader must wait for the whole of it
        linha = "Open this URL: \\x1b]8;;" + url + "\\x07" + url + "\\x1b]8;;\\x07\\n"
        corte = linha.rindex("redirect_uri=") + 20
        sys.stdout.write(linha[:corte])
        sys.stdout.flush()
        time.sleep(0.3)
        sys.stdout.write(linha[corte:])
        sys.stdout.flush()
        t = threading.Timer(60, srv.shutdown)
        t.start()
        srv.serve_forever()
        t.cancel()
        if fim.get("code") != "good":
            sair("Authentication failed: invalid code")
        d = ler()
        d[nome]["auth"] = True
        grava(d)
        sair("Successfully authenticated with " + nome, 0)
    cmd, resto = args[0], args[1:]
    if cmd == "list":
        if ag == "claude":
            print("Checking MCP server health...")
            print()
            for n, x in sv.items():
                alvo = x["url"] + " (HTTP)" if x.get("url") else " ".join([x["command"]] + x["args"])
                st = "\u2714 Connected" if x.get("auth") or not x.get("url") else "! Needs authentication"
                print(f"{{n}}: {{alvo}} - {{st}}")
            print("claude.ai Gmail: https://gmail.mcp.example.invalid/mcp - ! Needs authentication")
        elif ag == "codex":
            print(json.dumps([{{"name": n, "enabled": True,
                                "transport": {{"type": "streamable_http", "url": x["url"]}} if x.get("url") else
                                {{"type": "stdio", "command": x["command"], "args": x["args"]}},
                                "auth_status": ("o_auth" if x.get("auth") else "not_logged_in") if x.get("url")
                                else "unsupported"}} for n, x in sv.items()]))
        sys.exit(0)
    if cmd == "add":
        cab, env, pos, i = [], {{}}, [], 0
        while i < len(resto):
            a = resto[i]
            if a == "--":
                pos += resto[i + 1:]
                break
            if a in ("-H", "--header"):
                cab.append(resto[i + 1]); i += 2; continue
            if a in ("-e", "--env"):
                k, v = resto[i + 1].split("=", 1); env[k] = v; i += 2; continue
            if a in ("-s", "-t", "--url", "--transport", "--scope"):
                if a == "--url":
                    pos.append(resto[i + 1])
                i += 2; continue
            pos.append(a); i += 1
        nome = pos[0]
        if nome in sv:
            sair(f"MCP server {{nome}} already exists")
        if len(pos) > 1 and pos[1].startswith("http") and "--" not in resto:
            x = {{"url": pos[1], "headers": cab}}
            if ag == "agy":
                x = {{"serverUrl": pos[1], "headers": cab}}
        else:
            x = {{"command": pos[1], "args": pos[2:], "env": env}}
        sv[nome] = x
        grava(sv)
        print(f"Added MCP server {{nome}}")
        if ag == "codex" and x.get("url"):
            entrar(nome)   # Codex signs in to an OAuth server right away
        sys.exit(0)
    nome = resto[0] if resto else ""
    if nome not in sv:
        sair(f"No MCP server found with name: {{nome}}")
    if cmd == "remove":
        del sv[nome]
    elif cmd == "logout":
        sv[nome]["auth"] = False
    elif cmd in ("enable", "disable") and ag == "agy":
        sv[nome]["disabled"] = cmd == "disable"
    elif cmd == "login":
        entrar(nome)
    else:
        sair("unknown command")
    grava(sv)
    print("ok")
""")


class Servidor:
    """The real server, started in a temporary HOME."""

    def __init__(self, preparar=None, env_extra=None):
        self.tmp = Path(tempfile.mkdtemp(prefix="agents-web-test-"))
        self.home = self.tmp / "home"
        binarios = self.home / ".local/bin"
        binarios.mkdir(parents=True)
        if preparar:
            preparar(self.home)
        fake = binarios / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        agy = binarios / "agy"
        agy.write_text(FAKE_AGY)
        agy.chmod(0o755)
        codex = binarios / "codex"
        codex.write_text(FAKE_CODEX)
        codex.chmod(0o755)
        mcp = binarios / "fake-mcp"
        mcp.write_text(FAKE_MCP)
        mcp.chmod(0o755)
        run = self.tmp / "run"
        run.mkdir(mode=0o700)
        self.porta = porta_livre()
        env = {"HOME": str(self.home), "PATH": f"{binarios}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(run),
               "AGENTS_WEB_PORT": str(self.porta), "LANG": "C.UTF-8",
               "OLLAMA_HOST": "http://127.0.0.1:1",
               # never ask GitHub for releases: an installed copy under test would really update itself
               "AGENTS_WEB_RELEASES_API": (self.tmp / "no-release.json").as_uri()}
        if env_extra:
            env.update(env_extra)
        self.log = open(self.tmp / "server.log", "w")
        self.proc = subprocess.Popen([sys.executable, "-I", "-u", str(SERVIDOR)], env=env, cwd=str(self.tmp),
                                     stdout=self.log, stderr=subprocess.STDOUT)
        fim = time.time() + 30
        while time.time() < fim:
            try:
                if self.pedir("GET", "/saude")[0] == 200:
                    break
            except OSError:
                time.sleep(0.1)
        else:
            self.parar()
            raise RuntimeError("server did not start:\n" + (self.tmp / "server.log").read_text())
        self.token = json.loads((self.home / ".config/agents-web/config.json").read_text())["token"]

    def pedir(self, metodo, caminho, corpo=None, cab=None, tls=False):
        if tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            c = http.client.HTTPSConnection("127.0.0.1", self.porta, timeout=20, context=ctx)
        else:
            c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=20)
        try:
            h = dict(cab or {})
            if isinstance(corpo, (dict, list)):
                corpo = json.dumps(corpo).encode()
                h.setdefault("Content-Type", "application/json")
            c.request(metodo, caminho, body=corpo, headers=h)
            r = c.getresponse()
            return r.status, r.read(), dict(r.getheaders())
        finally:
            c.close()

    def api(self, caminho, corpo=None, esperado=200):
        st, b, _ = self.pedir("POST" if corpo is not None else "GET", caminho, corpo, {"X-Token": self.token})
        if st != esperado:
            raise AssertionError(f"{caminho}: HTTP {st} (expected {esperado}): {b[:300]!r}")
        return json.loads(b or b"null")

    def eventos(self, cid, limite=20):
        """Read the Server Sent Events of a running reply until it ends."""
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=limite)
        try:
            c.request("GET", f"/api/chats/{cid}/eventos?desde=0", headers={"X-Token": self.token})
            r = c.getresponse()
            if r.status == 404:
                return []
            out = []
            for linha in r:
                if linha.startswith(b"data: "):
                    ev = json.loads(linha[6:])
                    out.append(ev)
                    if ev["t"] == "fim":
                        return out
            return out
        finally:
            c.close()

    def espera_parado(self, cid, limite=20):
        fim = time.time() + limite
        while time.time() < fim:
            c = self.api(f"/api/chats/{cid}")
            if not c["rodando"]:
                return c
            time.sleep(0.1)
        raise AssertionError("the reply never ended")

    def espera_pedido(self, cid, limite=15):
        """Follow the event stream until the run asks for something, and return that request."""
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=limite)
        fim = time.time() + limite
        try:
            c.request("GET", f"/api/chats/{cid}/eventos?desde=0", headers={"X-Token": self.token})
            r = c.getresponse()
            for linha in r:
                if time.time() > fim:
                    break
                if linha.startswith(b"data: "):
                    ev = json.loads(linha[6:])
                    if ev["t"] == "pedido" and ev["estado"] == "pendente":
                        return ev
                    if ev["t"] == "fim":
                        raise AssertionError("the run ended without a request")
            raise AssertionError("no request")
        finally:
            c.close()

    def stdin_claude(self):
        p = self.home / "claude-stdin.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def args_agy(self):
        p = self.home / "agy-args.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def args_claude(self):
        p = self.home / "claude-args.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def execucoes(self):
        """(argv, CLAUDE_CONFIG_DIR) of every chat run of the fake CLI, oldest first."""
        p = self.home / "claude-env.jsonl"
        envs = [json.loads(l)["conta"] for l in p.read_text().splitlines()] if p.exists() else []
        return [(a, e) for a, e in zip(self.args_claude(), envs) if a[:2] != ["auth", "status"]]

    def dir_conta(self, cid):
        return self.home / ".claude" if cid == "claude1" else self.home / ".config/agents-web/contas" / cid

    def parar(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()
        shutil.rmtree(self.tmp, ignore_errors=True)


@unittest.skipUnless(shutil.which("setpriv"), "needs setpriv (util-linux)")
class TestLimpeza(unittest.TestCase):
    def test_chats_vazios_antigos_somem(self):
        velho = time.time() - 8 * 86400
        casos = {"vazio_velho": {"atualizado": velho}, "vazio_novo": {"atualizado": time.time() - 3600},
                 "ajustado": {"atualizado": velho, "ajustado": True}, "sem_data": {},
                 "com_msg": {"atualizado": velho, "mensagens": [{"papel": "usuario", "texto": "x"}]},
                 "com_fila": {"atualizado": velho, "fila": [{"texto": "x"}]}}
        def preparar(home):
            d = home / ".local/share/agents-web/chats"
            d.mkdir(parents=True)
            for nome, extra in casos.items():
                c = {"id": nome, "titulo": "New chat", "agente": "claude", "conta": "claude1", "cwd": str(home),
                     "sessao": "", "mensagens": [], **extra}
                (d / f"{nome}.json").write_text(json.dumps(c))
        s = Servidor(preparar)
        try:
            fim = time.time() + 5
            d = s.home / ".local/share/agents-web/chats"
            while (d / "vazio_velho.json").exists() and time.time() < fim:
                time.sleep(0.1)
            self.assertEqual(sorted(p.stem for p in d.glob("*.json")),
                             sorted(set(casos) - {"vazio_velho"}))
        finally:
            s.parar()


class TestServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Servidor()

    @classmethod
    def tearDownClass(cls):
        cls.s.parar()

    def novo_chat(self, **kw):
        return self.s.api("/api/chats", {"agente": "claude", **kw})

    def test_modelo_e_esforco_padrao_dos_chats_novos(self):
        try:
            p = self.s.api("/api/preferencias", {"novos": {
                "claude": {"modelo": "opus", "effort": "low"},
                "agy": {"modelo": "gemini-fake-pro-low", "effort": "high"},   # agy: the effort lives in the id
                "codex": {"modelo": "", "effort": "bogus"},                   # nothing valid: no entry
                "nope": {"modelo": "x"}}})
            self.assertEqual(p["novos"], {"claude": {"modelo": "opus", "effort": "low"},
                                          "agy": {"modelo": "gemini-fake-pro-low", "effort": ""}})
            self.assertEqual(self.s.api("/api/estado")["padrao"]["novos"]["claude"]["modelo"], "opus")
            c = self.novo_chat()
            self.assertEqual((c["modelo"], c["effort"]), ("opus", "low"))
            self.assertFalse(c.get("ajustado"))   # still an empty chat that may be thrown away
            a = self.s.api("/api/chats", {"agente": "agy", "conta": "google"})
            self.assertEqual((a["modelo"], a["effort"]), ("gemini-fake-pro-low", ""))
            # a chat made with its own model, or for a terminal session, keeps what it was given
            d = self.novo_chat(modelo="", effort="")
            self.assertEqual((d["modelo"], d["effort"]), ("", ""))
            e = self.novo_chat(sessao="0f5a7f6e-0000-4000-8000-000000000000")
            self.assertEqual((e["modelo"], e["effort"]), ("", ""))
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hello"})
            self.s.espera_parado(c["id"])
            args = self.s.args_claude()[-1]
            self.assertEqual(args[args.index("--model") + 1], "opus")
            self.assertEqual(args[args.index("--effort") + 1], "low")
            # Default again: the entry goes away and new chats leave it to the CLI
            p = self.s.api("/api/preferencias", {"novos": {"claude": {"modelo": "", "effort": ""}}})
            self.assertNotIn("claude", p["novos"])
            self.assertEqual(self.novo_chat()["modelo"], "")
            for x in (c, a, d, e):
                self.s.api(f"/api/chats/{x['id']}/apagar", {})
        finally:
            self.s.api("/api/preferencias", {"novos": {"claude": {}, "agy": {}}})

    # ---------------------------------------------------------------- access
    def test_pagina_no_pc_tem_token_e_csp(self):
        st, corpo, cab = self.s.pedir("GET", "/", cab={"Host": f"127.0.0.1:{self.s.porta}"})
        self.assertEqual(st, 200)
        self.assertIn(self.s.token.encode(), corpo)
        self.assertNotIn(b"__TOKEN__", corpo)
        self.assertIn("frame-ancestors 'none'", cab["Content-Security-Policy"])

    def test_api_sem_token(self):
        st, _, _ = self.s.pedir("GET", "/api/estado")
        self.assertEqual(st, 401)

    def test_token_errado_e_nao_ascii(self):
        for tok in ("errado", "çãø-ñ", "x" * 500):
            st, _, _ = self.s.pedir("GET", "/api/estado", cab={"X-Token": tok.encode("utf-8").decode("latin-1")})
            self.assertEqual(st, 401, tok)

    def test_host_estranho_bloqueado(self):
        # DNS rebinding: a website pointing its own name at this PC
        st, _, _ = self.s.pedir("GET", "/", cab={"Host": "evil.example.com"})
        self.assertEqual(st, 403)

    def test_estado(self):
        e = self.s.api("/api/estado")
        self.assertEqual(e["home"], str(self.s.home))
        self.assertTrue(any(c["id"] == "claude1" for c in e["contas"]))

    def test_https_na_mesma_porta(self):
        if not shutil.which("openssl"):
            self.skipTest("needs openssl")
        st, corpo, _ = self.s.pedir("GET", "/", tls=True)
        self.assertEqual(st, 200)
        self.assertIn(self.s.token.encode(), corpo)
        ca = self.s.home / ".config/agents-web/tls/ca.crt"
        txt = subprocess.run(["openssl", "x509", "-in", str(ca), "-noout", "-text"], capture_output=True, text=True).stdout
        self.assertIn("Name Constraints: critical", txt)

    def test_revogar_dispositivo_desconhecido(self):
        self.s.api("/api/celular/revogar", {"id": ""}, esperado=400)
        self.s.api("/api/celular/revogar", {"id": "a"}, esperado=400)

    # ---------------------------------------------------------------- chats and runs
    def test_conversa_completa_e_resume(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hello there"})
        evs = self.s.eventos(c["id"])
        tipos = [e["t"] for e in evs]
        self.assertIn("sistema", tipos)
        self.assertIn("texto", tipos)
        self.assertEqual(tipos[-1], "fim")
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["sessao"], SID)
        self.assertIn(chat["titulo"], ("Hello there", "Fake title"))  # the smart title may already be in
        resp = chat["mensagens"][-1]
        self.assertEqual(resp["papel"], "assistente")
        self.assertEqual(resp["texto"], "echo: hello there")
        self.assertEqual(resp["uso"]["entrada"], 7)
        self.assertEqual(chat["totais"]["total"], 10)
        self.assertTrue(resp["uuid"].startswith("uuid-"))
        # the prompt goes in as a stream-json user message, with permission requests on stdio
        args = self.s.args_claude()[-1]
        self.assertEqual(args[args.index("--input-format") + 1], "stream-json")
        self.assertEqual(args[args.index("--permission-prompt-tool") + 1], "stdio")
        self.assertIn({"type": "user", "message": {"role": "user", "content": "hello there"},
                       "parent_tool_use_id": None, "session_id": ""}, self.s.stdin_claude())
        # the second message resumes the CLI session
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "again"})
        self.s.espera_parado(c["id"])
        ultimo = self.s.args_claude()[-1]
        self.assertIn("--resume", ultimo)
        self.assertEqual(ultimo[ultimo.index("--resume") + 1], SID)
        self.assertIn("--permission-mode", ultimo)

    def test_fila(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "slow one"})
        r = self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "queued two"})
        self.assertEqual(r.get("fila"), 1)
        fim = time.time() + 20
        while time.time() < fim:
            chat = self.s.api(f"/api/chats/{c['id']}")
            if len(chat["mensagens"]) == 4 and not chat["rodando"]:
                break
            time.sleep(0.1)
        textos = [m["texto"] for m in chat["mensagens"]]
        self.assertEqual(textos, ["slow one", "echo: slow one", "queued two", "echo: queued two"])
        self.assertEqual(chat.get("fila"), [])

    def test_parar(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hang please"})
        time.sleep(0.5)
        self.s.api(f"/api/chats/{c['id']}/parar", {})
        chat = self.s.espera_parado(c["id"], 15)
        self.assertEqual(chat["mensagens"][-1]["erro"], "(stopped)")
        # a clean interrupt on stdin, not a kill
        self.assertTrue(any(d.get("type") == "control_request" and d["request"]["subtype"] == "interrupt"
                            for d in self.s.stdin_claude()))

    def test_mensagem_vazia(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "   "}, esperado=400)

    def test_config_e_pasta_invalida(self):
        c = self.novo_chat()
        r = self.s.api(f"/api/chats/{c['id']}/config", {"titulo": "Renamed", "effort": "high"})
        self.assertEqual((r["titulo"], r["effort"]), ("Renamed", "high"))
        self.s.api(f"/api/chats/{c['id']}/config", {"cwd": "/does/not/exist"}, esperado=400)

    def test_conta_removida_nao_usa_login_padrao(self):
        nova = self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Extra Test"})
        c = self.novo_chat(conta=nova["id"])
        self.s.api("/api/contas/editar", {"id": nova["id"], "remover": True})
        antes = len(self.s.args_claude())
        r = self.s.pedir("POST", f"/api/chats/{c['id']}/enviar", {"texto": "hi"}, {"X-Token": self.s.token})
        self.assertEqual(r[0], 400)
        self.assertIn(b"removed", r[1])
        self.assertEqual(len(self.s.args_claude()), antes)

    def test_chat_que_nao_existe(self):
        r = self.s.api("/api/chats/ffffffffffff", esperado=404)
        self.assertEqual(r["erro"], "this chat no longer exists")
        self.assertEqual(r["sumiu"], "ffffffffffff")   # the page forgets that chat, whatever asked for it
        self.s.api("/api/chats/ffffffffffff/enviar", {"texto": "hi"}, esperado=404)

    def test_busca_duplicar_apagar(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "zebra unicorn"})
        self.s.espera_parado(c["id"])
        achados = self.s.api("/api/busca?q=" + urllib.parse.quote("UNICÓRN"))
        self.assertTrue(any(x["id"] == c["id"] for x in achados), "search ignores case and accents")
        d = self.s.api(f"/api/chats/{c['id']}/duplicar", {})
        self.assertEqual(d["mensagens"], [])
        r = self.s.api("/api/chats/apagar", {"ids": [c["id"], d["id"]]})
        self.assertEqual(r["apagados"], 2)
        self.s.api(f"/api/chats/{c['id']}", esperado=404)
        self.s.api("/api/chats/apagar", {"ids": ["../../etc"]}, esperado=400)

    def test_apagar_com_arquivos_mantem_os_de_outros_chats(self):
        """Deleting a chat with its files keeps the ones a fork or a queued message of another chat still uses."""
        uploads = self.s.home / ".local/share/agents-web/uploads"

        def sobe(nome, dados):
            st, b, _ = self.s.pedir("POST", "/api/upload?nome=" + nome, dados,
                                    {"X-Token": self.s.token, "Content-Type": "application/octet-stream"})
            self.assertEqual(st, 200)
            return json.loads(b)

        def guardado(a):
            return Path(a["caminho"]).exists(), (uploads / (a["id"] + ".json")).exists()

        x, y, z = sobe("x.txt", b"x" * 100), sobe("y.txt", b"y" * 200), sobe("z.txt", b"z" * 400)
        a = self.novo_chat()
        self.s.api(f"/api/chats/{a['id']}/enviar", {"texto": "first file", "anexos": [x["id"]]})
        self.s.espera_parado(a["id"])
        b = self.s.api(f"/api/chats/{a['id']}/bifurcar", {"indice": 1})   # the fork holds x too
        self.s.api(f"/api/chats/{a['id']}/enviar", {"texto": "two more", "anexos": [y["id"], z["id"]]})
        self.s.espera_parado(a["id"])
        # another chat has y in its queue only (the reply it waited for was stopped, so it stays there)
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hang here"})
        r = self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "queued file", "anexos": [y["id"]]})
        self.assertEqual(r["fila"], 1)
        self.s.api(f"/api/chats/{c['id']}/parar", {})
        self.assertEqual(len(self.s.espera_parado(c["id"])["fila"]), 1)

        r = self.s.api("/api/chats/apagar", {"ids": [a["id"]], "arquivos": True})
        self.assertEqual((r["apagados"], r["liberado"]), (1, 400))
        self.assertEqual(guardado(x), (True, True))
        self.assertEqual(guardado(y), (True, True))
        self.assertEqual(guardado(z), (False, False))
        # the queued message still goes with its file
        self.s.api(f"/api/chats/{c['id']}/fila", {"i": 0, "acao": "enviar"})
        chat = self.s.espera_parado(c["id"])
        ultima = [m for m in chat["mensagens"] if m["papel"] == "usuario"][-1]
        self.assertEqual((ultima["texto"], [m["id"] for m in ultima["anexos"]]), ("queued file", [y["id"]]))
        self.assertEqual(chat["mensagens"][-1]["texto"], "echo: queued file")
        # deleting the last chats that use them frees them as well
        r = self.s.api("/api/chats/apagar", {"ids": [b["id"], c["id"]], "arquivos": True})
        self.assertEqual((r["apagados"], r["liberado"]), (2, 300))
        self.assertEqual(guardado(x), (False, False))
        self.assertEqual(guardado(y), (False, False))

    def test_apagar_com_arquivos_e_um_chat_quebrado(self):
        """A chat file cut by a crash keeps the files it names, and does not stop the others from being freed."""
        uploads = self.s.home / ".local/share/agents-web/uploads"
        chats = self.s.home / ".local/share/agents-web/chats"

        def sobe(nome, dados):
            st, b, _ = self.s.pedir("POST", "/api/upload?nome=" + nome, dados,
                                    {"X-Token": self.s.token, "Content-Type": "application/octet-stream"})
            self.assertEqual(st, 200)
            return json.loads(b)

        x, w = sobe("x.txt", b"x" * 100), sobe("w.txt", b"w" * 300)
        a = self.novo_chat()
        self.s.api(f"/api/chats/{a['id']}/enviar", {"texto": "files", "anexos": [x["id"], w["id"]]})
        self.s.espera_parado(a["id"])
        quebrado = chats / "badbadbadbad.tmp-broken.json"
        quebrado.write_text('{"mensagens": [{"anexos": [{"id": "%s"' % x["id"])   # cut mid write
        try:
            r = self.s.api("/api/chats/apagar", {"ids": [a["id"]], "arquivos": True})
        finally:
            quebrado.unlink()
        self.assertEqual((r["apagados"], r["liberado"]), (1, 300))
        self.assertTrue(Path(x["caminho"]).exists())
        self.assertFalse(Path(w["caminho"]).exists())
        self.assertFalse((uploads / (w["id"] + ".json")).exists())

    # ---------------------------------------------------------------- approvals, questions, plans
    def respostas_ctl(self):
        return {d["response"]["request_id"]: d["response"]["response"] for d in self.s.stdin_claude()
                if d.get("type") == "control_response"}

    def test_acesso_total_sem_cartao_nem_excecao_permanente(self):
        c = self.novo_chat(perm="bypassPermissions")
        url = f"/api/chats/{c['id']}"
        self.s.api(url + "/enviar", {"texto": "ask tool"})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["mensagens"][-1]["texto"], "tool allow")
        self.assertNotIn("pedidos", chat["mensagens"][-1])
        self.assertFalse(chat.get("permitidos"))
        self.assertEqual(self.respostas_ctl()["r1"], {"behavior": "allow", "updatedInput": {"command": "ls /"}})
        self.s.api(url + "/enviar", {"texto": "ask plan"})
        plano = self.s.espera_pedido(c["id"])
        self.assertEqual(plano["tipo"], "plano")
        self.s.api("/api/pedido", {"id": plano["id"], "acao": "negar"})
        self.s.espera_parado(c["id"])
        self.s.api(url + "/config", {"perm": "acceptEdits"})
        self.s.api(url + "/enviar", {"texto": "ask tool"})
        pedido = self.s.espera_pedido(c["id"])
        self.assertEqual(pedido["ferramenta"], "Bash")
        self.s.api("/api/pedido", {"id": pedido["id"], "acao": "negar"})
        self.s.espera_parado(c["id"])

    def test_aprovar_negar_e_sempre(self):
        c = self.novo_chat(perm="manual")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "ask tool"})
        p = self.s.espera_pedido(c["id"])
        self.assertEqual((p["tipo"], p["ferramenta"], p["entrada"]), ("ferramenta", "Bash", {"command": "ls /"}))
        self.assertTrue(any(x["id"] == p["id"] for x in self.s.api("/api/estado")["pedidos"]))
        self.s.api("/api/pedido", {"id": p["id"], "acao": "negar", "motivo": "not   now"})
        self.s.api("/api/pedido", {"id": p["id"], "acao": "aprovar"}, esperado=400)  # answered already
        chat = self.s.espera_parado(c["id"])
        m = chat["mensagens"][-1]
        self.assertEqual(m["texto"], "tool deny: The user denied this in the web interface and said: not now")
        self.assertEqual((m["pedidos"][0]["estado"], m["pedidos"][0]["motivo"]), ("negado", "not now"))
        # allow, and remember it for this chat
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "ask tool"})
        p = self.s.espera_pedido(c["id"])
        self.s.api("/api/pedido", {"id": p["id"], "acao": "sempre"})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["mensagens"][-1]["texto"], "tool allow")
        self.assertEqual(chat["permitidos"], ["Bash"])
        # now Bash goes through without a card
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "ask tool"})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["mensagens"][-1]["texto"], "tool allow")
        self.assertNotIn("pedidos", chat["mensagens"][-1])
        r = self.s.api(f"/api/chats/{c['id']}/permitidos", {})
        self.assertEqual(r["permitidos"], [])

    def test_pergunta(self):
        c = self.novo_chat(perm="bypassPermissions")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "ask question"})
        p = self.s.espera_pedido(c["id"])
        self.assertEqual(p["tipo"], "pergunta")
        self.s.api("/api/pedido", {"id": p["id"], "acao": "responder", "respostas": {"Other?": "x"}}, esperado=400)
        self.s.api("/api/pedido", {"id": p["id"], "acao": "responder", "respostas": {"Pick a color?": "Blue\nish"}})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["mensagens"][-1]["texto"], 'answers {"Pick a color?": "Blue ish"}')
        self.assertEqual(chat["mensagens"][-1]["pedidos"][0]["estado"], "respondido")

    def test_plano(self):
        c = self.novo_chat(perm="plan")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "ask plan"})
        p = self.s.espera_pedido(c["id"])
        self.assertEqual((p["tipo"], p["entrada"]["plan"]), ("plano", "# Plan\n\n1. Do it"))
        self.s.api("/api/pedido", {"id": p["id"], "acao": "aprovar", "modo": "acceptEdits"})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["mensagens"][-1]["texto"],
                         'plan allow [{"type": "setMode", "mode": "acceptEdits", "destination": "session"}]')
        self.assertEqual(chat["perm"], "acceptEdits")  # out of plan mode, like the terminal
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "next"})
        self.s.espera_parado(c["id"])
        args = self.s.args_claude()[-1]
        self.assertEqual(args[args.index("--permission-mode") + 1], "acceptEdits")

    def test_edicao_mostra_diff(self):
        alvo = self.s.home / "edit-me.txt"
        alvo.write_text("alpha\nbeta\ngamma\n")
        c = self.novo_chat(perm="manual")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": f"ask edit {alvo}"})
        p = self.s.espera_pedido(c["id"])
        self.assertEqual(p["patch"]["arquivo"], str(alvo))
        linhas = p["patch"]["hunks"][0]["linhas"]
        self.assertIn("-beta", linhas)
        self.assertIn("+BETA", linhas)
        self.s.api("/api/pedido", {"id": p["id"], "acao": "aprovar"})
        chat = self.s.espera_parado(c["id"])
        f = chat["mensagens"][-1]["ferramentas"][0]
        self.assertEqual(f["patch"]["hunks"][0]["linhas"], [" alpha", "-beta", "+BETA", " gamma"])
        self.assertEqual(alvo.read_text(), "alpha\nBETA\ngamma\n")

    def test_parar_com_pedido_aberto_cancela(self):
        c = self.novo_chat(perm="manual")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "ask tool"})
        p = self.s.espera_pedido(c["id"])
        self.s.api(f"/api/chats/{c['id']}/parar", {})
        chat = self.s.espera_parado(c["id"], 15)
        self.assertEqual(chat["mensagens"][-1]["pedidos"][0]["estado"], "cancelado")
        self.s.api("/api/pedido", {"id": p["id"], "acao": "aprovar"}, esperado=400)

    # ---------------------------------------------------------------- edit, retry, fork
    def test_reenviar_e_bifurcar(self):
        c = self.novo_chat()
        for t in ("first", "second"):
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": t})
            chat = self.s.espera_parado(c["id"])
        u1 = chat["mensagens"][1]["uuid"]
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 1}, esperado=400)  # not a user message
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 2, "texto": "second, edited"})
        chat = self.s.espera_parado(c["id"])
        args = self.s.args_claude()[-1]
        self.assertEqual(args[args.index("--resume-session-at") + 1], u1)
        self.assertIn("--fork-session", args)
        self.assertEqual([m["texto"] for m in chat["mensagens"]],
                         ["first", "echo: first", "second, edited", "echo: second, edited"])
        self.assertNotIn("fork", chat)
        self.assertIn(SID, chat["antigas"])
        # after the branch, the chat simply resumes its new session
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "third"})
        self.s.espera_parado(c["id"])
        self.assertNotIn("--fork-session", self.s.args_claude()[-1])
        # retry the first message: a fresh session
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 0, "texto": None})
        chat = self.s.espera_parado(c["id"])
        self.assertNotIn("--resume", self.s.args_claude()[-1])
        self.assertEqual([m["texto"] for m in chat["mensagens"]], ["first", "echo: first"])
        # fork from a reply into a new chat
        n = self.s.api(f"/api/chats/{c['id']}/bifurcar", {"indice": 1})
        self.assertNotEqual(n["id"], c["id"])
        self.assertTrue(n["titulo"].startswith("Fork of"))
        self.assertEqual(len(n["mensagens"]), 2)
        self.s.api(f"/api/chats/{n['id']}/enviar", {"texto": "in the fork"})
        self.s.espera_parado(n["id"])
        args = self.s.args_claude()[-1]
        self.assertEqual(args[args.index("--resume-session-at") + 1], chat["mensagens"][1]["uuid"])
        self.assertIn("--fork-session", args)
        self.s.api(f"/api/chats/{c['id']}/bifurcar", {"indice": 0}, esperado=400)

    # ---------------------------------------------------------------- app
    def espera_titulo(self, cid, esperado, limite=10):
        fim = time.time() + limite
        while time.time() < fim:
            t = self.s.api(f"/api/chats/{cid}")["titulo"]
            if t == esperado:
                return t
            time.sleep(0.1)
        self.fail(f"title stayed {t!r}, expected {esperado!r}")

    def test_titulos(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hello https://example.com/docs/page?x=1 world"})
        self.s.espera_parado(c["id"])
        self.espera_titulo(c["id"], "Fake title")
        chamada = json.loads((self.s.home / "claude-titulo.jsonl").read_text().splitlines()[-1])
        a = chamada["args"]
        self.assertEqual(a[a.index("--model") + 1], "haiku")
        self.assertEqual(a[a.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", a)
        self.assertIn("User: hello https://example.com/docs/page?x=1 world", chamada["stdin"])
        # the main runs never see the title call
        self.assertNotIn("--no-session-persistence", self.s.args_claude()[-1])
        # without smart titles: the first message, tidied
        self.s.api("/api/preferencias", {"titulos": False})
        try:
            c2 = self.novo_chat()
            self.s.api(f"/api/chats/{c2['id']}/enviar", {"texto": "  check https://github.com/a/Agents-Web/  now please "})
            self.assertEqual(self.s.api(f"/api/chats/{c2['id']}")["titulo"], "Check Agents-Web now please")
            longo = "word " * 30
            c3 = self.novo_chat()
            self.s.api(f"/api/chats/{c3['id']}/enviar", {"texto": longo})
            t = self.s.api(f"/api/chats/{c3['id']}")["titulo"]
            self.assertTrue(t.startswith("Word word") and t.endswith("word…") and len(t) <= 61, t)
            self.s.espera_parado(c2["id"]); self.s.espera_parado(c3["id"])
        finally:
            self.s.api("/api/preferencias", {"titulos": True})
        self.s.api("/api/preferencias", {"titulos": False})
        try:
            for texto, esperado in ((".env is not loaded", ".env is not loaded"), ("iPhone build fails", "iPhone build fails"),
                                    ("--force flag broke.", "--force flag broke")):
                cx = self.novo_chat()
                self.s.api(f"/api/chats/{cx['id']}/enviar", {"texto": texto})
                self.assertEqual(self.s.api(f"/api/chats/{cx['id']}")["titulo"], esperado)
                self.s.espera_parado(cx["id"])
        finally:
            self.s.api("/api/preferencias", {"titulos": True})
        # a short first message ("hi") is named once the reply is in
        curto = self.novo_chat()
        n0 = len((self.s.home / "claude-titulo.jsonl").read_text().splitlines())
        self.s.api(f"/api/chats/{curto['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(curto["id"])
        self.espera_titulo(curto["id"], "Fake title")
        chamada = json.loads((self.s.home / "claude-titulo.jsonl").read_text().splitlines()[n0])
        self.assertIn("Assistant: echo: hi", chamada["stdin"])
        # a chat without messages cannot be named; settings mark a chat as chosen, so it is kept
        vazio = self.novo_chat()
        st, _, _ = self.s.pedir("POST", f"/api/chats/{vazio['id']}/titulo", {}, {"X-Token": self.s.token})
        self.assertEqual(st, 400)
        self.assertFalse(next(x for x in self.s.api("/api/estado")["chats"] if x["id"] == vazio["id"])["ajustado"])
        self.s.api(f"/api/chats/{vazio['id']}/config", {"effort": "low"})
        self.assertTrue(next(x for x in self.s.api("/api/estado")["chats"] if x["id"] == vazio["id"])["ajustado"])
        # a failed title call keeps the tidy title; "Name it with AI" retries on demand
        c4 = self.novo_chat()
        self.s.api(f"/api/chats/{c4['id']}/enviar", {"texto": "no title here"})
        self.s.espera_parado(c4["id"])
        time.sleep(0.5)
        self.assertEqual(self.s.api(f"/api/chats/{c4['id']}")["titulo"], "No title here")
        st, _, _ = self.s.pedir("POST", f"/api/chats/{c4['id']}/titulo", {}, {"X-Token": self.s.token})
        self.assertEqual(st, 400)
        self.assertEqual(self.s.api(f"/api/chats/{c2['id']}/titulo", {})["titulo"], "Fake title")
        # renaming by hand wins over a title that arrives later
        r = self.s.api(f"/api/chats/{c3['id']}/config", {"titulo": "Mine"})
        self.assertFalse(r["titulo_auto"])
        # old chats named after their first message get a title in the background
        arq = self.s.home / ".local/share/agents-web/chats" / f"{c4['id']}.json"
        d = json.loads(arq.read_text())
        d.pop("titulo_auto", None)
        d["mensagens"][0]["texto"] = "an old question"
        d["mensagens"][1]["texto"] = "an old answer"
        d["titulo"] = "an old question"
        arq.write_text(json.dumps(d))
        self.s.api("/api/titulos", {})
        fim = time.time() + 10
        while self.s.api("/api/titulos")["rodando"] and time.time() < fim:
            time.sleep(0.1)
        self.assertEqual(self.s.api(f"/api/chats/{c4['id']}")["titulo"], "Fake title")
        self.assertEqual(self.s.api(f"/api/chats/{c3['id']}")["titulo"], "Mine")

    def test_mover_para_outra_conta(self):
        segunda = self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Second Test"})
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hello"})
        self.s.espera_parado(c["id"])
        # a session of its own (the fake CLI always answers with the same id, which other chats share)
        sid = "7e1d2c3b-4a59-4687-9a0b-c1d2e3f4a5b6"
        arq = self.s.home / ".local/share/agents-web/chats" / f"{c['id']}.json"
        d = json.loads(arq.read_text())
        d["sessao"] = sid
        arq.write_text(json.dumps(d))
        org = self.s.home / ".claude/projects/-tmp-x" / f"{sid}.jsonl"
        org.parent.mkdir(parents=True, exist_ok=True)
        org.write_text('{"type":"user"}\n')
        (org.parent / sid / "subagents").mkdir(parents=True)
        r = self.s.api(f"/api/chats/{c['id']}/conta", {"conta": segunda["id"]})
        self.assertEqual(r["conta"], segunda["id"])
        dst = self.s.home / ".config/agents-web/contas" / segunda["id"] / "projects/-tmp-x"
        self.assertEqual((dst / f"{sid}.jsonl").read_text(), '{"type":"user"}\n')
        self.assertTrue((dst / sid / "subagents").is_dir())
        self.assertFalse(org.exists())
        # the next message resumes the same session, now on the other account
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "go on"})
        self.s.espera_parado(c["id"])
        ultimo = self.s.args_claude()[-1]
        self.assertEqual(ultimo[ultimo.index("--resume") + 1], sid)
        # a session another chat of the old account still uses is copied, not moved
        outro = self.novo_chat()
        self.s.api(f"/api/chats/{outro['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(outro["id"])
        comum = self.s.home / ".claude/projects/-tmp-y" / f"{SID}.jsonl"
        comum.parent.mkdir(parents=True, exist_ok=True)
        comum.write_text("{}\n")
        terceiro = self.novo_chat()
        self.s.api(f"/api/chats/{terceiro['id']}/enviar", {"texto": "hey"})
        self.s.espera_parado(terceiro["id"])
        self.s.api(f"/api/chats/{terceiro['id']}/conta", {"conta": segunda["id"]})
        self.assertTrue(comum.exists())
        self.assertTrue((self.s.home / ".config/agents-web/contas" / segunda["id"] / "projects/-tmp-y" / f"{SID}.jsonl").exists())
        # Antigravity chats and unknown accounts are refused
        st, b, _ = self.s.pedir("POST", f"/api/chats/{c['id']}/conta", {"conta": "nope"}, {"X-Token": self.s.token})
        self.assertEqual(st, 400)

    def test_mover_tudo_ou_nada(self):
        seg = self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Atomic"})
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(c["id"])
        atual, velha = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
        arq = self.s.home / ".local/share/agents-web/chats" / f"{c['id']}.json"
        d = json.loads(arq.read_text())
        d["sessao"], d["antigas"] = atual, [velha]
        arq.write_text(json.dumps(d))
        A, B = self.s.dir_conta("claude1"), self.s.dir_conta(seg["id"])
        for sid in (atual, velha):
            (A / "projects/-tmp-at").mkdir(parents=True, exist_ok=True)
            (A / "projects/-tmp-at" / f"{sid}.jsonl").write_text('{"a":1}\n')
        (A / "file-history" / velha).mkdir(parents=True)
        (A / "file-history" / velha / "f@v1").write_text("x")
        B.mkdir(parents=True, exist_ok=True)
        (B / "file-history").write_text("in the way")      # the older branch cannot be copied
        st, corpo, _ = self.s.pedir("POST", f"/api/chats/{c['id']}/conta", {"conta": seg["id"]}, {"X-Token": self.s.token})
        self.assertEqual(st, 400)
        self.assertIn("Nothing changed", json.loads(corpo)["erro"])
        self.assertEqual(self.s.api(f"/api/chats/{c['id']}")["conta"], "claude1")
        self.assertTrue((A / "projects/-tmp-at" / f"{atual}.jsonl").exists())
        self.assertTrue((A / "file-history" / velha / "f@v1").exists())
        self.assertFalse((B / "projects").exists())     # nothing left behind on the other account
        # with the obstacle gone, and copies already on the other account: a longer one is kept, a shorter
        # one is replaced, a different one is replaced and kept as .bak
        (B / "file-history").unlink()
        (B / "projects/-tmp-at").mkdir(parents=True)
        (B / "projects/-tmp-at" / f"{atual}.jsonl").write_text('{"a":1}\n{"b":2}\n')
        (B / "file-history" / velha).mkdir(parents=True)
        (B / "file-history" / velha / "f@v1").write_text("other")
        r = self.s.api(f"/api/chats/{c['id']}/conta", {"conta": seg["id"]})
        self.assertEqual(r["conta"], seg["id"])
        self.assertEqual((B / "projects/-tmp-at" / f"{atual}.jsonl").read_text(), '{"a":1}\n{"b":2}\n')
        self.assertEqual((B / "projects/-tmp-at" / f"{velha}.jsonl").read_text(), '{"a":1}\n')
        self.assertEqual((B / "file-history" / velha / "f@v1").read_text(), "x")
        self.assertEqual([p.read_text() for p in (B / "file-history" / velha).glob("f@v1.aw-*.bak")], ["other"])
        self.assertFalse((A / "projects/-tmp-at" / f"{atual}.jsonl").exists())
        self.assertFalse((A / "file-history" / velha).exists())
        self.assertEqual([p.name for p in (B / "projects/-tmp-at").iterdir() if p.name.startswith(".")], [])

    def test_mover_mantem_modelo_e_esforco(self):
        seg = self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Pinned"})
        A = self.s.dir_conta("claude1")
        A.mkdir(parents=True, exist_ok=True)
        (A / "settings.json").write_text(json.dumps({"modelSettings": {"claude-fake-1": {"effortLevel": "xhigh"}}}))
        try:
            c = self.novo_chat()
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
            self.s.espera_parado(c["id"])
            r = self.s.api(f"/api/chats/{c['id']}/conta", {"conta": seg["id"]})
            self.assertEqual(r["fixado"], {"modelo": "claude-fake-1", "effort": "xhigh"})
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "go on"})
            self.s.espera_parado(c["id"])
            a, conta = self.s.execucoes()[-1]
            self.assertEqual(a[a.index("--model") + 1], "claude-fake-1")
            self.assertEqual(a[a.index("--effort") + 1], "xhigh")
            self.assertEqual(conta, str(self.s.dir_conta(seg["id"])))
            # a chat with its own model and effort is left alone
            c2 = self.novo_chat(modelo="opus", effort="low")
            self.s.api(f"/api/chats/{c2['id']}/enviar", {"texto": "hi"})
            self.s.espera_parado(c2["id"])
            r = self.s.api(f"/api/chats/{c2['id']}/conta", {"conta": seg["id"]})
            self.assertNotIn("fixado", r)
            self.assertEqual((r["modelo"], r["effort"]), ("opus", "low"))
        finally:
            (A / "settings.json").unlink()

    def test_memoria_unica(self):
        seg = self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Memory"})
        A, B = self.s.dir_conta("claude1"), self.s.dir_conta(seg["id"])
        repo = self.s.tmp / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "sub").mkdir()
        nome = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(repo))
        # what the other account remembered on its own, and a file the main account has with other content
        (B / "projects" / nome / "memory").mkdir(parents=True)
        (B / "projects" / nome / "memory/MEMORY.md").write_text("Rules\n- [Tabs](tabs.md) - use tabs\n- [Style](style.md) - x\n")
        (B / "projects" / nome / "memory/tabs.md").write_text("tabs")
        (B / "projects" / nome / "memory/style.md").write_text("style B")
        (A / "projects" / nome / "memory").mkdir(parents=True)
        (A / "projects" / nome / "memory/MEMORY.md").write_text("- [Style](style.md) - main\n")
        (A / "projects" / nome / "memory/style.md").write_text("style A")
        c = self.s.api("/api/chats", {"agente": "claude", "conta": seg["id"], "cwd": str(repo / "sub")})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(c["id"])
        a, _ = self.s.execucoes()[-1]
        ajuste = json.loads(a[a.index("--settings") + 1])
        self.assertEqual(ajuste, {"autoMemoryDirectory": str(A / "projects" / nome / "memory"), "autoCompactWindow": 300000})
        m = A / "projects" / nome / "memory"
        self.assertEqual((m / "tabs.md").read_text(), "tabs")
        self.assertEqual((m / "style.md").read_text(), "style A")
        self.assertEqual((m / f"style-{seg['id']}.md").read_text(), "style B")
        idx = (m / "MEMORY.md").read_text()
        self.assertIn("- [Tabs](tabs.md) - use tabs", idx)
        self.assertIn(f"- [Style](style-{seg['id']}.md) - x", idx)
        self.assertIn("- [Style](style.md) - main", idx)
        self.assertTrue((B / "projects" / nome / "memory/tabs.md").exists())   # the originals stay
        # merged once: later runs add nothing twice
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "again"})
        self.s.espera_parado(c["id"])
        self.assertEqual((m / "MEMORY.md").read_text(), idx)
        # a linked git worktree shares the memory of its main checkout
        wt = self.s.tmp / "wt"
        wt.mkdir()
        (wt / ".git").write_text(f"gitdir: {repo}/.git/worktrees/wt\n")
        c2 = self.s.api("/api/chats", {"agente": "claude", "conta": seg["id"], "cwd": str(wt)})
        self.s.api(f"/api/chats/{c2['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(c2["id"])
        a, _ = self.s.execucoes()[-1]
        self.assertEqual(json.loads(a[a.index("--settings") + 1])["autoMemoryDirectory"], str(m))
        # the main account uses its own folder, which is the shared one
        c3 = self.s.api("/api/chats", {"agente": "claude", "conta": "claude1", "cwd": str(repo)})
        self.s.api(f"/api/chats/{c3['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(c3["id"])
        a = self.s.execucoes()[-1][0]
        self.assertNotIn("autoMemoryDirectory", json.loads(a[a.index("--settings") + 1]) if "--settings" in a else {})
        # turned off: each account keeps its own memory
        self.s.api("/api/preferencias", {"memoria_unica": False})
        try:
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
            self.s.espera_parado(c["id"])
            a = self.s.execucoes()[-1][0]
            self.assertNotIn("autoMemoryDirectory", json.loads(a[a.index("--settings") + 1]) if "--settings" in a else {})
        finally:
            self.s.api("/api/preferencias", {"memoria_unica": True})

    def test_troca_automatica_no_limite(self):
        fora = self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Signed out"})
        reserva = self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Spare"})
        claudes = [x["id"] for x in self.s.api("/api/estado")["contas"] if x["agente"] == "claude"]
        limitado = lambda cid: self.s.dir_conta(cid) / "limitado"
        login = lambda cid: self.s.dir_conta(cid) / ".credentials.json"
        for cid in claudes:
            if cid != fora["id"]:
                # signed in, with an expired token so the usage lookup stays offline
                self.s.dir_conta(cid).mkdir(parents=True, exist_ok=True)
                login(cid).write_text(json.dumps({"claudeAiOauth": {"accessToken": "x", "expiresAt": 1000}}))
        limitado("claude1").write_text("")
        try:
            # off: the reply ends with the limit error and the chat stays where it was
            c = self.novo_chat()
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "work"})
            c = self.s.espera_parado(c["id"])
            self.assertEqual(c["conta"], "claude1")
            self.assertIn("5-hour limit", c["mensagens"][-1]["erro"])
            # on: it moves to a free account and goes on by itself
            self.s.api("/api/preferencias", {"troca_auto": True})
            for cid in claudes:      # only the spare account has room left (and one that is signed out)
                if cid not in ("claude1", reserva["id"], fora["id"]):
                    self.s.dir_conta(cid).mkdir(parents=True, exist_ok=True)
                    limitado(cid).write_text("")
            c = self.novo_chat()
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "work"})
            time.sleep(0.3)
            c = self.s.espera_parado(c["id"])
            self.assertEqual(c["conta"], reserva["id"])
            ms = c["mensagens"]
            # accounts that turn out to be at their limit too are each tried once on the way
            trocas = [m["troca"] for m in ms if m.get("troca")]
            self.assertEqual(trocas[0]["de"], "claude1")
            self.assertEqual(trocas[-1]["para"], reserva["id"])
            self.assertEqual(len({t["de"] for t in trocas}), len(trocas))
            self.assertNotIn(fora["id"], [t["para"] for t in trocas])
            self.assertTrue(all(m.get("auto") for m in ms[2::2]))
            self.assertEqual(ms[-2]["texto"], "Continue where you left off.")
            self.assertEqual(ms[-1]["texto"], "echo: Continue where you left off.")
            self.assertFalse(ms[-1].get("erro"))
            self.assertEqual(self.s.execucoes()[-1][1], str(self.s.dir_conta(reserva["id"])))
            # every account at its limit: each one is tried once, then it stops with the error
            limitado(reserva["id"]).write_text("")
            antes = len(self.s.execucoes())
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "more"})
            time.sleep(0.3)
            fim = time.time() + 30
            while self.s.api(f"/api/chats/{c['id']}")["rodando"] and time.time() < fim:
                time.sleep(0.2)
            c = self.s.api(f"/api/chats/{c['id']}")
            self.assertFalse(c["rodando"])
            self.assertIn("5-hour limit", c["mensagens"][-1]["erro"])
            self.assertLessEqual(len(self.s.execucoes()) - antes, len(claudes))
        finally:
            self.s.api("/api/preferencias", {"troca_auto": False})
            for cid in claudes:
                limitado(cid).unlink(missing_ok=True)
                login(cid).unlink(missing_ok=True)

    def test_manifesto_e_icones(self):
        st, b, cab = self.s.pedir("GET", "/manifest.webmanifest")
        self.assertEqual(st, 200)
        m = json.loads(b)
        self.assertEqual((m["name"], m["display"], m["start_url"]), ("Agents", "standalone", "/"))
        for nome, ini in (("/icon-192.png", b"\x89PNG"), ("/icon-512.png", b"\x89PNG"), ("/icon.svg", b"<")):
            st, b, _ = self.s.pedir("GET", nome)
            self.assertEqual((st, b[:len(ini)]), (200, ini), nome)

    def test_atualizar_fora_da_instalacao(self):
        # a checkout is not an installed copy, so it never updates itself, and an installed copy (the package
        # tests in CI) finds no release here
        r = self.s.pedir("POST", "/api/atualizar", {}, {"X-Token": self.s.token})
        self.assertEqual(r[0], 400)

    # ---------------------------------------------------------------- files
    def test_pastas(self):
        base = self.s.home / "Projects"
        base.mkdir(exist_ok=True)
        r = self.s.api("/api/pastas/criar", {"base": str(base), "nome": "novo"})
        self.assertTrue(Path(r["caminho"]).is_dir())
        for ruim in ("..", "a/b", "", "."):
            self.s.api("/api/pastas/criar", {"base": str(base), "nome": ruim}, esperado=400)
        lista = self.s.api("/api/pastas?de=" + urllib.parse.quote(str(base)))
        self.assertIn("novo", lista["subs"])

    def test_upload_e_download(self):
        dados = os.urandom(4096)
        st, b, _ = self.s.pedir("POST", "/api/upload?nome=" + urllib.parse.quote("../../evil name.bin"), dados,
                                {"X-Token": self.s.token, "Content-Type": "application/octet-stream"})
        self.assertEqual(st, 200)
        a = json.loads(b)
        self.assertNotIn("/", a["nome"])
        self.assertTrue(a["caminho"].startswith(str(self.s.home / ".local/share/agents-web/uploads")))
        st, b, _ = self.s.pedir("GET", f"/api/arquivo?id={a['id']}&t={self.s.token}")
        self.assertEqual((st, b), (200, dados))

    def test_links_assinados(self):
        pasta = self.s.home / "Pictures/shots/2026"
        (pasta / "sub").mkdir(parents=True)
        (pasta / ".secret").mkdir()
        (pasta / "a.png").write_bytes(b"\x89PNG fake")
        (pasta / "sub/b.png").write_bytes(b"\x89PNG other")
        (pasta / ".secret/c.png").write_bytes(b"\x89PNG hidden")
        r = self.s.api("/api/assinar", {"caminhos": [str(pasta / "a.png"), "/etc/passwd", "relative.png"]})
        self.assertEqual(list(r), [str(pasta / "a.png")])
        url = r[str(pasta / "a.png")]["url"]
        self.assertEqual(self.s.pedir("GET", url)[0], 200)
        sig = url.split("/")[2]
        # the signature covers the folder and its visible subfolders, nothing else
        self.assertEqual(self.s.pedir("GET", f"/f/{sig}{urllib.parse.quote(str(pasta / 'sub/b.png'))}")[0], 200)
        self.assertEqual(self.s.pedir("GET", f"/f/{sig}{urllib.parse.quote(str(pasta / '.secret/c.png'))}")[0], 404)
        self.assertEqual(self.s.pedir("GET", f"/f/{sig}{urllib.parse.quote(str(pasta))}/../../../../etc/passwd")[0], 404)
        self.assertEqual(self.s.pedir("GET", f"/f/{'0' * 32}{urllib.parse.quote(str(pasta / 'a.png'))}")[0], 404)
        # ranges, for video seeking
        st, b, cab = self.s.pedir("GET", url, cab={"Range": "bytes=1-3"})
        self.assertEqual((st, b), (206, b"PNG"))

    def test_prompts_salvos(self):
        r = self.s.api("/api/prompts", {"prompts": [
            {"nome": "  Code   review ", "texto": "Review the code in this folder"},
            {"nome": "", "texto": "Summarize\nthe log"},
            {"nome": "blank", "texto": "   "},
        ]})["prompts"]
        self.assertEqual([p["nome"] for p in r], ["Code review", "Summarize the log"])
        self.assertTrue(all(len(p["id"]) == 8 for p in r))
        self.assertEqual(self.s.api("/api/estado")["prompts"], r)
        # ids survive an edit, duplicates get a new one
        r2 = self.s.api("/api/prompts", {"prompts": [r[1], {**r[1], "nome": "copy"}]})["prompts"]
        self.assertEqual(r2[0]["id"], r[1]["id"])
        self.assertNotEqual(r2[1]["id"], r[1]["id"])
        self.s.api("/api/prompts", {"prompts": [{"texto": "x" * 20001}]}, esperado=400)
        self.s.api("/api/prompts", {"prompts": "nope"}, esperado=400)
        self.s.api("/api/prompts", {"prompts": [{"texto": "y"}] * 201}, esperado=400)
        self.assertEqual(self.s.api("/api/estado")["prompts"], r2)
        self.s.api("/api/prompts", {"prompts": []})
        self.assertEqual(self.s.api("/api/estado")["prompts"], [])

    def test_preview_isolado(self):
        r = self.s.api("/api/preview", {"codigo": "<h1>hi</h1><script>1</script>", "tipo": "html"})
        st, corpo, cab = self.s.pedir("GET", r["url"])
        self.assertEqual(st, 200)
        self.assertIn(b"<h1>hi</h1>", corpo)
        self.assertTrue(cab["Content-Security-Policy"].startswith("sandbox"))
        self.assertNotIn("allow-same-origin", cab["Content-Security-Policy"])


    # ---------------------------------------------------------------- Call another AI
    def espera_n(self, cid, n, limite=30):
        fim = time.time() + limite
        while time.time() < fim:
            c = self.s.api(f"/api/chats/{cid}")
            if len(c["mensagens"]) >= n and not c["rodando"]:
                return c
            time.sleep(0.1)
        raise AssertionError(f"expected {n} messages: {[m.get('texto') for m in c['mensagens']]}")

    def ultimo_prompt_claude(self):
        return [d for d in self.s.stdin_claude() if d.get("type") == "user"][-1]["message"]["content"]

    def test_chamar_outra_ia_uma_vez(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "what is a monad"})
        self.s.espera_parado(c["id"])
        antes = len(self.s.args_agy())
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google", "texto": "is that right?"})
        chat = self.espera_n(c["id"], 4)
        pedido, resp = chat["mensagens"][2], chat["mensagens"][3]
        self.assertEqual(pedido["para"], "Antigravity")
        self.assertEqual(resp["convidado"], {"agente": "agy", "conta": "google", "nome": "Antigravity"})
        self.assertEqual(resp["texto"], "agy: is that right?")
        # its own session, kept apart from the chat's Claude session
        self.assertEqual(chat["sessao"], SID)
        self.assertEqual(chat["convidado"]["sessao"], "agy-conv-1")
        self.assertIn("agy-conv-1", chat.get("sids_conv"))
        args = self.s.args_agy()[antes]
        self.assertNotIn("--conversation", args)
        prompt = args[args.index("-p") + 1]
        self.assertIn("### User\nwhat is a monad", prompt)
        self.assertIn("### Claude\necho: what is a monad", prompt)
        self.assertNotIn("### User (to", prompt)   # the request itself comes after the conversation
        self.assertTrue(prompt.rstrip().endswith("The user asks you:\nis that right?"))
        # Claude gets the other AI's reply with your next message, on its own session
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "thanks both"})
        self.espera_n(c["id"], 6)
        dado = self.ultimo_prompt_claude()
        self.assertIn("called Antigravity into this chat", dado)
        self.assertIn("### User (to Antigravity)\nis that right?", dado)
        self.assertIn("### Antigravity\nagy: is that right?", dado)
        self.assertTrue(dado.endswith("The user's new message:\nthanks both"))
        ultimo = self.s.args_claude()[-1]
        self.assertEqual(ultimo[ultimo.index("--resume") + 1], SID)
        # the next Claude message carries nothing extra
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "plain"})
        self.espera_n(c["id"], 8)
        self.assertEqual(self.ultimo_prompt_claude(), "plain")
        # called again: resumes its conversation and only gets what it has not seen
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google"})
        chat = self.espera_n(c["id"], 9)
        args = self.s.args_agy()[-1]
        self.assertEqual(args[args.index("--conversation") + 1], "agy-conv-1")
        prompt = args[args.index("-p") + 1]
        self.assertNotIn("what is a monad", prompt)
        self.assertIn("### User\nthanks both", prompt)
        self.assertIn("Give your own view", prompt)
        self.assertNotIn("para", chat["mensagens"][-1])   # no request of yours this time
        # not listed again as a terminal conversation
        self.assertFalse(any(x.get("sid") == "agy-conv-1" for x in self.s.api("/api/cli/lista")))

    def test_debate_vai_e_volta_e_para_sozinho(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "tabs or spaces"})
        self.s.espera_parado(c["id"])
        n_claude = len(self.s.args_claude())
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google", "rodadas": 2})
        self.espera_n(c["id"], 6, 40)
        time.sleep(0.5)
        chat = self.s.api(f"/api/chats/{c['id']}")
        quem = [("agy" if m.get("convidado") else "claude") if m["papel"] == "assistente" else "voce"
                for m in chat["mensagens"]]
        self.assertEqual(quem, ["voce", "claude", "agy", "claude", "agy", "claude"])
        self.assertTrue(all(m.get("debate") for m in chat["mensagens"][2:]))
        self.assertNotIn("debate", chat)   # 4 replies done, it ended by itself
        self.assertFalse(chat["rodando"])
        self.assertEqual(len(self.s.args_claude()) - n_claude, 2)
        # Claude's debate turns: no message of yours, only the other AI's reply goes in
        dado = self.ultimo_prompt_claude()
        self.assertIn("### Antigravity\nagy:", dado)
        self.assertTrue(dado.endswith("</conversation>"))
        # nothing tells either of them it is a debate
        p1 = self.s.args_agy()[-2]
        p2 = self.s.args_agy()[-1]
        for t in (dado, p1[p1.index("-p") + 1], p2[p2.index("-p") + 1]):
            for x in ("debate", "back and forth", "disagree", "reply 1 of", "Talk to"):
                self.assertNotIn(x, t)
        self.assertIn("Give your own view", p1[p1.index("-p") + 1])   # its first turn, like One reply
        self.assertNotIn("Give your own view", p2[p2.index("-p") + 1])
        self.assertIn("### Claude\necho:", p2[p2.index("-p") + 1])
        self.assertEqual(p2[p2.index("--conversation") + 1], "agy-conv-1")

    def test_debate_sem_limite_ate_voce_parar(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "vim or emacs"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google", "modo": "debate",
                                                       "sem_limite": True})
        self.assertEqual(self.s.api(f"/api/chats/{c['id']}")["debate"]["total"], 0)
        # past the 10 round cap of a counted debate
        self.espera_n_vivo(c["id"], 2 + DEBATE_MAX * 2 + 2, 90)
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertEqual(chat["debate"]["total"], 0)
        self.assertGreaterEqual(chat["debate"]["feitas"], DEBATE_MAX * 2)
        self.s.api(f"/api/chats/{c['id']}/debate", {})   # End after this reply
        self.s.espera_parado(c["id"])
        time.sleep(0.6)
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertNotIn("debate", chat)
        self.assertFalse(chat["rodando"])
        n = len(chat["mensagens"])
        time.sleep(0.8)
        self.assertEqual(len(self.s.api(f"/api/chats/{c['id']}")["mensagens"]), n)

    def espera_n_vivo(self, cid, n, limite=30):
        """At least n messages, while the chat may still be running."""
        fim = time.time() + limite
        while time.time() < fim:
            c = self.s.api(f"/api/chats/{cid}")
            if len(c["mensagens"]) >= n:
                return c
            time.sleep(0.1)
        raise AssertionError(f"expected {n} messages, got {len(c['mensagens'])}")

    # ---------------------------------------------------------------- Keep only
    def test_ficar_so_com_a_outra_ia(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "one"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google", "modo": "uma"})
        self.espera_n(c["id"], 3)
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "two"})
        self.espera_n(c["id"], 5)   # Claude alone again: Antigravity has not seen "two" nor its reply
        r = self.s.api(f"/api/chats/{c['id']}/assumir", {})
        self.assertEqual((r["agente"], r["conta"], r["sessao"]), ("agy", "google", "agy-conv-1"))
        self.assertFalse(r["duo"])
        self.assertEqual(r["convidado"]["agente"], "claude")
        self.assertEqual(r["convidado"]["conta"], "claude1")
        self.assertEqual(r["convidado"]["sessao"], SID)
        self.assertEqual(r["convidado"]["nome"], "Claude")
        self.assertEqual(r["ponte"], 3)
        quem = [(m.get("convidado") or {}).get("agente", "eu") for m in r["mensagens"] if m["papel"] == "assistente"]
        self.assertEqual(quem, ["claude", "eu", "claude"])
        self.assertTrue(all(m.get("anfitriao") for m in r["mensagens"] if m.get("convidado")))
        # Claude's session is a guest's now: still deleted with the chat, still not listed as a terminal one
        self.assertIn(SID, r["sids_conv"])
        self.assertEqual(r["contas_conv"][SID], "claude1")
        self.assertNotIn("agy-conv-1", r["sids_conv"])
        self.assertFalse(any(x.get("sid") in (SID, "agy-conv-1") for x in self.s.api("/api/cli/lista")))
        # its next message carries what it missed, once
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "three"})
        self.espera_n(c["id"], 7)
        args = self.s.args_agy()[-1]
        self.assertEqual(args[args.index("--conversation") + 1], "agy-conv-1")
        dado = args[args.index("-p") + 1]
        self.assertIn("you were the second AI in this chat, next to Claude", dado)
        self.assertIn("### User\ntwo", dado)
        self.assertIn("### Claude\necho: ", dado)   # Claude's reply to "two" (the fake echoes the first line)
        self.assertNotIn("### User\none", dado)   # it had seen that already
        self.assertTrue(dado.endswith("The user's new message:\nthree"))
        self.assertNotIn("ponte", self.s.api(f"/api/chats/{c['id']}"))
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "four"})
        self.espera_n(c["id"], 9)
        args = self.s.args_agy()[-1]
        self.assertEqual(args[args.index("-p") + 1], "four")
        # Claude comes back as the guest, where it left off
        n = len(self.s.args_claude())
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "claude", "conta": "claude1", "modo": "uma"})
        chat = self.espera_n(c["id"], 10)
        self.assertEqual(len(self.s.args_claude()), n + 1)
        self.assertEqual(self.s.args_claude()[-1][self.s.args_claude()[-1].index("--resume") + 1], SID)
        dado = self.ultimo_prompt_claude()
        self.assertIn("### User\nthree", dado)
        self.assertNotIn("### User\ntwo", dado)
        self.assertEqual(chat["mensagens"][-1]["convidado"]["agente"], "claude")
        self.assertNotIn("anfitriao", chat["mensagens"][-1])

    def test_ficar_so_com_uma_ia_que_nao_estava_no_chat(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hello there"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/assumir", {"agente": "agy", "conta": "claude1"}, esperado=400)
        self.s.api(f"/api/chats/{c['id']}/assumir", {"agente": "claude", "conta": "claude1"}, esperado=400)
        r = self.s.api(f"/api/chats/{c['id']}/assumir", {"agente": "agy", "conta": "google", "modelo": "gemini-x"})
        self.assertEqual((r["agente"], r["sessao"], r["modelo"], r["ponte"]), ("agy", "", "gemini-x", 0))
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "go on"})
        self.espera_n(c["id"], 4)
        args = self.s.args_agy()[-1]
        self.assertNotIn("--conversation", args)
        self.assertEqual(args[args.index("--model") + 1], "gemini-x")
        dado = args[args.index("-p") + 1]
        self.assertIn("the user was chatting with Claude in a web interface", dado)
        self.assertIn("### User\nhello there", dado)
        self.assertIn("### Claude\necho: hello there", dado)
        self.assertTrue(dado.endswith("The user's new message:\ngo on"))

    def test_ficar_so_com_a_outra_e_editar_a_primeira_mensagem(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "alpha"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "claude", "conta": "claude1", "modo": "uma",
                                                       "modelo": "claude-other"})
        chat = self.espera_n(c["id"], 3)
        uuid_conv = chat["mensagens"][2]["uuid"]
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "beta"})
        self.espera_n(c["id"], 5)
        r = self.s.api(f"/api/chats/{c['id']}/assumir", {})
        self.assertEqual(r["modelo"], "claude-other")
        self.assertTrue(r["mensagens"][2].get("sem_ramo"))
        self.assertNotIn("uuid", r["mensagens"][2])
        self.assertEqual(r["assumiu"], {"em": 5, "uuid": uuid_conv, "ponte": 3})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "gamma"})
        chat = self.espera_n(c["id"], 7)
        # a reply from its time as the guest cannot be branched from
        self.s.api(f"/api/chats/{c['id']}/bifurcar", {"indice": 2}, esperado=400)
        # editing the first message after the switch branches where it stood, and passes the missed part again
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 5, "texto": "gamma 2"})
        chat = self.espera_n(c["id"], 7)
        ultimo = self.s.args_claude()[-1]
        self.assertEqual(ultimo[ultimo.index("--resume-session-at") + 1], uuid_conv)
        self.assertEqual(ultimo[ultimo.index("--model") + 1], "claude-other")
        dado = self.ultimo_prompt_claude()
        self.assertIn("### User\nbeta", dado)
        self.assertTrue(dado.endswith("gamma 2"))
        self.assertNotIn("ponte", chat)
        # editing a message from before the switch starts it again with the chat up to there
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 3, "texto": "beta 2"})
        chat = self.espera_n(c["id"], 5)
        ultimo = self.s.args_claude()[-1]
        self.assertNotIn("--resume", ultimo)
        self.assertEqual(ultimo[ultimo.index("--model") + 1], "claude-other")
        dado = self.ultimo_prompt_claude()
        self.assertIn("now goes on with you", dado)
        self.assertIn("### User\nalpha", dado)
        self.assertTrue(dado.endswith("beta 2"))
        self.assertNotIn("ponte", chat)
        self.assertEqual(chat["assumiu"]["em"], 3)
        # its new reply is a normal branch point again
        self.s.api(f"/api/chats/{c['id']}/bifurcar", {"indice": 4})
        self.s.api(f"/api/chats/{c['id']}/bifurcar", {"indice": 1}, esperado=400)

    def test_ficar_so_com_a_outra_nao_apaga_a_sessao_de_um_fork(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "alpha"})
        self.s.espera_parado(c["id"])
        sid = self.s.api(f"/api/chats/{c['id']}")["sessao"]
        f = self.s.api(f"/api/chats/{c['id']}/bifurcar", {"indice": 1})
        self.assertEqual(f["sessao"], sid)
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "claude", "conta": "claude1", "modo": "uma",
                                                       "modelo": "claude-other"})
        self.espera_n(c["id"], 3)
        self.s.api(f"/api/chats/{c['id']}/assumir", {"agente": "claude", "conta": "nope"}, esperado=400)
        r = self.s.api(f"/api/chats/{c['id']}/assumir", {})
        self.assertIn(sid, r["sids_conv"])
        arq = self.s.dir_conta("claude1") / "projects/-tmp-x" / f"{sid}.jsonl"
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text('{"type":"user"}\n')
        self.s.api("/api/chats/apagar", {"ids": [c["id"]], "sessoes": True})
        self.assertTrue(arq.exists())   # the fork still continues from it

    def test_debate_parar_encerra(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "first"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "claude", "conta": "claude1",
                                                       "texto": "hang here", "rodadas": 3})
        time.sleep(0.6)
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertTrue(chat["rodando"])
        self.assertEqual(chat["vivo"]["nome"], "Claude (guest)")
        self.assertEqual(chat["debate"], {"total": 6, "feitas": 0})
        self.s.api(f"/api/chats/{c['id']}/parar", {})
        self.s.espera_parado(c["id"])
        time.sleep(0.5)
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertNotIn("debate", chat)
        self.assertIn("(stopped)", chat["mensagens"][-1]["erro"])
        self.assertEqual(len(chat["mensagens"]), 4)
        self.assertEqual(chat["sessao"], SID)

    def test_encerrar_debate_depois_da_resposta(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "first"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "claude", "conta": "claude1",
                                                       "texto": "slow please", "rodadas": 5})
        self.s.api(f"/api/chats/{c['id']}/debate", {})
        self.s.espera_parado(c["id"])
        time.sleep(0.5)
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertEqual(len(chat["mensagens"]), 4)
        self.assertTrue(chat["mensagens"][-1]["texto"].startswith("echo: "))
        self.assertNotIn("debate", chat)

    def test_editar_depois_do_convidado(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "one"})
        self.s.espera_parado(c["id"])
        uuid1 = self.s.api(f"/api/chats/{c['id']}")["mensagens"][1]["uuid"]
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google", "texto": "hi agy"})
        self.espera_n(c["id"], 4)
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "two"})
        self.espera_n(c["id"], 6)
        # your request to the other AI cannot be edited, it is called again instead
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 2, "texto": "x"}, esperado=400)
        # editing "two" branches Claude at its own last reply, skipping the other AI's part
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 4, "texto": "two again"})
        self.espera_n(c["id"], 6)
        ultimo = self.s.args_claude()[-1]
        self.assertEqual(ultimo[ultimo.index("--resume-session-at") + 1], uuid1)
        dado = self.ultimo_prompt_claude()
        self.assertIn("### Antigravity\nagy: hi agy", dado)
        self.assertTrue(dado.endswith("two again"))

    def test_chamar_validacoes(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy"}, esperado=400)       # empty chat
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "x", "texto": "a"}, esperado=400)
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "claude1", "texto": "a"}, esperado=400)

    def test_convidado_nao_tem_mais_permissao_que_o_chat(self):
        c = self.novo_chat(perm="plan")
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google", "texto": "look around"})
        chat = self.espera_n(c["id"], 2)
        args = self.s.args_agy()[-1]
        self.assertEqual(args[args.index("--mode") + 1], "plan")
        self.assertNotIn("--dangerously-skip-permissions", args)
        # a chat started by calling the other AI gets a title too
        self.assertNotIn(chat["titulo"], ("New chat", "Novo chat"))
        c2 = self.novo_chat()
        self.s.api(f"/api/chats/{c2['id']}/convidar", {"agente": "agy", "conta": "google", "texto": "hello"})
        self.espera_n(c2["id"], 2)
        args = self.s.args_agy()[-1]
        self.assertIn("--dangerously-skip-permissions", args)

    # ---------------------------------------------------------------- duo chats
    def test_duo_as_duas_respondem_cada_mensagem(self):
        c = self.novo_chat(effort="high")
        r = self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google", "modo": "junto",
                                                           "modelo": "gemini-3.8-flash-low"})
        self.assertFalse(r["rodando"])   # joining an empty chat waits for your message
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertTrue(chat["duo"])
        self.assertEqual(chat["mensagens"], [])
        self.assertEqual(next(x for x in self.s.api("/api/estado")["chats"] if x["id"] == c["id"])["duo"], "agy")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "plan a trip"})
        chat = self.espera_n(c["id"], 3)
        quem = [m["papel"] + ("/" + m["convidado"]["agente"] if m.get("convidado") else "") for m in chat["mensagens"]]
        self.assertEqual(quem, ["usuario", "assistente", "assistente/agy"])
        host, conv = chat["mensagens"][1], chat["mensagens"][2]
        self.assertTrue(conv.get("duo"))
        self.assertEqual(host["effort"], "high")
        self.assertEqual(conv["effort"], "low")
        # Claude knows it has a teammate; the other AI gets the message and Claude's reply, and works on top of it
        self.assertIn("Antigravity is in this chat with you as a team", self.ultimo_prompt_claude())
        self.assertTrue(self.ultimo_prompt_claude().endswith("The user's new message:\nplan a trip"))
        args = self.s.args_agy()[-1]
        self.assertEqual(args[args.index("--model") + 1], "gemini-3.8-flash-low")
        prompt = args[args.index("-p") + 1]
        self.assertIn("### User\nplan a trip", prompt)
        self.assertIn("### Claude\necho:", prompt)
        self.assertIn("You and Claude are a team", prompt)
        self.assertNotIn("Give your own view", prompt)
        # next message: Claude gets the other AI's reply first, the other AI only what is new
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "cheaper please"})
        chat = self.espera_n(c["id"], 6)
        self.assertEqual(len(chat["mensagens"]), 6)
        self.assertIn("### Antigravity\nagy:", self.ultimo_prompt_claude())
        args = self.s.args_agy()[-1]
        prompt = args[args.index("-p") + 1]
        self.assertEqual(args[args.index("--conversation") + 1], "agy-conv-1")
        self.assertNotIn("plan a trip", prompt)
        self.assertIn("### User\ncheaper please", prompt)
        # leaving: Claude alone again
        n = len(self.s.args_agy())
        chat = self.s.api(f"/api/chats/{c['id']}/convidado", {"sair": True})
        self.assertFalse(chat["duo"])
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "solo"})
        chat = self.espera_n(c["id"], 8)
        time.sleep(0.5)
        self.assertEqual(len(self.s.api(f"/api/chats/{c['id']}")["mensagens"]), 8)
        self.assertEqual(len(self.s.args_agy()), n)

    def test_duo_fila_espera_as_duas(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "agy", "conta": "google", "modo": "junto"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "slow first"})
        r = self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "second"})
        self.assertEqual(r.get("fila"), 1)
        chat = self.espera_n(c["id"], 6, 40)
        quem = [("agy" if m.get("convidado") else "claude") if m["papel"] == "assistente" else m["texto"]
                for m in chat["mensagens"]]
        self.assertEqual(quem, ["slow first", "claude", "agy", "second", "claude", "agy"])

    def test_duo_com_texto_e_ajustes(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(c["id"])
        r = self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "claude", "conta": "claude1", "modo": "junto",
                                                           "texto": "say hello", "effort": "low"})
        self.assertTrue(r["rodando"])
        chat = self.espera_n(c["id"], 4)
        self.assertEqual(chat["mensagens"][-1]["effort"], "low")
        ultimo = self.s.args_claude()[-1]
        self.assertEqual(ultimo[ultimo.index("--effort") + 1], "low")
        chat = self.s.api(f"/api/chats/{c['id']}/convidado", {"effort": "max", "modelo": "haiku"})
        self.assertEqual((chat["convidado"]["effort"], chat["convidado"]["modelo"]), ("max", "haiku"))
        self.assertEqual(chat["convidado"]["nome"], "Claude (haiku)")
        self.s.api(f"/api/chats/{c['id']}/convidado", {"effort": "nope"})
        self.assertEqual(self.s.api(f"/api/chats/{c['id']}")["convidado"]["effort"], "")

    def test_duo_convidado_que_nao_pode_responder_libera_a_fila(self):
        self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Duo Gone"})
        cid_conta = next(x["id"] for x in self.s.api("/api/estado")["contas"] if x["nome"] == "Duo Gone")
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "claude", "conta": cid_conta, "modo": "junto"})
        self.s.api("/api/contas/editar", {"id": cid_conta, "remover": True})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "slow one"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "two"})
        chat = self.espera_n(c["id"], 5, 30)
        quem = [m["papel"] + ("/erro" if m.get("erro") else "") for m in chat["mensagens"]]
        self.assertEqual(quem, ["usuario", "assistente", "assistente/erro", "usuario", "assistente"])
        self.assertIn("could not answer", chat["mensagens"][2]["erro"])
        self.assertFalse(chat["duo"])
        # joining with an account that is gone is refused at once
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "claude", "conta": cid_conta, "modo": "junto"},
                   esperado=400)


    # ---------------------------------------------------------------- team (2.17)
    def equipe(self, cid, **kw):
        corpo = {"membros": [{"agente": "codex", "conta": "openai"}, {"agente": "agy", "conta": "google"}], **kw}
        return self.s.api(f"/api/chats/{cid}/equipe", corpo)

    def prompts_claude(self):
        return [d["message"]["content"] for d in self.s.stdin_claude() if d.get("type") == "user"]

    def test_equipe_lider_divide_confere_e_termina(self):
        c = self.novo_chat(perm="plan")
        chat = self.equipe(c["id"], modo="lider", rodadas=3, acesso_total=True)
        eq = chat["equipe"]
        self.assertEqual((eq["ativa"], eq["modo"], eq["rodadas"]), (True, "lider", 3))
        # full access for the whole team: the leader's mode, mirrored on each CLI
        self.assertEqual(chat["perm"], "bypassPermissions")
        self.assertEqual([(m["agente"], m["perm"], m["nome"]) for m in eq["membros"]],
                         [("codex", "full", "Codex"), ("agy", "skip", "Antigravity")])
        self.assertEqual(next(x for x in self.s.api("/api/estado")["chats"] if x["id"] == c["id"])["equipe"],
                         ["codex", "agy"])
        n_codex, n_agy, n_claude = len(self.prompts_codex()), len(self.s.args_agy()), len(self.prompts_claude())
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "team plan for the app"})
        chat = self.espera_n(c["id"], 5, 40)
        ms = chat["mensagens"]
        quem = [m["papel"] + ("/" + m["convidado"]["agente"] if m.get("convidado") else "") for m in ms]
        self.assertEqual(quem, ["usuario", "assistente", "assistente/codex", "assistente/agy", "assistente"])
        lider = ms[1]
        self.assertEqual(lider["texto"], "Here is the plan.")   # the blocks come out of the text
        self.assertEqual([(t["m"], t["nome"], t["texto"]) for t in lider["tarefas"]],
                         [(0, "Codex", "write the tests\n\nand run them"), (1, "Antigravity", "write the docs"),
                          (-1, "Nobody", "lost task")])
        self.assertEqual((ms[2]["equipe"], ms[2]["tarefa"]), ("membro", "write the tests\n\nand run them"))
        self.assertEqual((ms[3]["equipe"], ms[3]["tarefa"]), ("membro", "write the docs"))
        self.assertEqual(ms[4]["equipe"], "revisao")
        self.assertEqual(ms[4]["texto"], "All checked, done.")
        self.assertNotIn("turno", chat["equipe"])
        # the leader knows its team and how to hand out work
        p0 = self.prompts_claude()[n_claude]
        self.assertIn("lead a team of AIs in this chat: Codex (OpenAI), Antigravity (Google)", p0)
        self.assertIn("NAME is one of: Codex, Antigravity", p0)
        self.assertTrue(p0.endswith("The user's new message:\nteam plan for the app"))
        # each member gets the chat, the leader's plan and its own task
        pc = self.prompts_codex()[n_codex]
        self.assertIn("You are Codex", pc)
        self.assertIn("### Claude\nHere is the plan.", pc)
        self.assertIn("[Tasks it gave the team]\n- Codex: write the tests", pc)
        self.assertIn("Claude leads the team and gave you this task:]\nwrite the tests\n\nand run them", pc)
        args = self.s.args_agy()[n_agy]
        self.assertIn("--dangerously-skip-permissions", args)
        pa = args[args.index("-p") + 1]
        self.assertIn("### Codex\ncodex:", pa)   # it reads what the member before it did
        self.assertIn("gave you this task:]\nwrite the docs", pa)
        # the leader gets the reports and checks the work
        p1 = self.prompts_claude()[n_claude + 1]
        self.assertIn("what your team wrote since your last reply", p1)
        self.assertIn("### Codex\ncodex:", p1)
        self.assertIn("### Antigravity\nagy:", p1)
        self.assertIn("your team finished round 1 of 3", p1)
        self.assertNotIn("last round", p1)
        # a simple message with no tasks: only the leader answers
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "thanks"})
        chat = self.espera_n(c["id"], 7)
        time.sleep(0.4)
        self.assertEqual(len(self.s.api(f"/api/chats/{c['id']}")["mensagens"]), 7)
        self.assertEqual(len(self.prompts_codex()), n_codex + 1)

    def test_equipe_mais_rodadas_ate_o_limite(self):
        (self.s.home / "team-more").write_text("1")
        try:
            c = self.novo_chat()
            self.equipe(c["id"], rodadas=2)
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "team plan two rounds"})
            chat = self.espera_n(c["id"], 7, 40)
            ms = chat["mensagens"]
            quem = [(m.get("convidado") or {}).get("agente") or m.get("equipe") or m["papel"] for m in ms]
            self.assertEqual(quem, ["usuario", "assistente", "codex", "agy", "revisao", "codex", "revisao"])
            self.assertEqual(ms[5]["tarefa"], "fix the bug")
            self.assertIn("finished round 2 of 2. Check their work", self.prompts_claude()[-1])
            self.assertIn("That was the last round", self.prompts_claude()[-1])
            # one round only: tasks handed out in the check do not run
            c = self.novo_chat()
            self.equipe(c["id"], rodadas=1)
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "team plan one round"})
            chat = self.espera_n(c["id"], 5, 40)
            time.sleep(0.5)
            chat = self.s.api(f"/api/chats/{c['id']}")
            self.assertEqual(len(chat["mensagens"]), 5)
            self.assertEqual(chat["mensagens"][4]["tarefas"][0]["texto"], "fix the bug")
            self.assertNotIn("turno", chat["equipe"])
        finally:
            (self.s.home / "team-more").unlink()

    def test_equipe_todos_respondem_em_vez(self):
        c = self.novo_chat()
        self.equipe(c["id"], modo="vez")
        n_codex = len(self.execs_codex())
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "team plan ideas"})
        chat = self.espera_n(c["id"], 4, 40)
        quem = [(m.get("convidado") or {}).get("agente") or m["papel"] for m in chat["mensagens"]]
        self.assertEqual(quem, ["usuario", "assistente", "codex", "agy"])
        self.assertNotIn("tarefas", chat["mensagens"][1])   # nobody hands out tasks in this mode
        self.assertIn("you, Claude, work in a team in this chat with Codex (OpenAI), Antigravity (Google)", self.prompts_claude()[-1])
        args = self.s.args_agy()[-1]
        self.assertIn("Claude, Codex answered before you", args[args.index("-p") + 1])
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "more"})
        chat = self.espera_n(c["id"], 8, 40)
        self.assertIn("### Antigravity\nagy:", self.prompts_claude()[-1])
        self.assertIn("resume", self.execs_codex()[-1])   # each member goes on in its own session
        self.assertEqual(len(self.execs_codex()), n_codex + 2)

    def test_equipe_regras_e_sair(self):
        c = self.novo_chat()
        cid = c["id"]
        self.s.api(f"/api/chats/{cid}/equipe", {"membros": []}, esperado=400)
        self.s.api(f"/api/chats/{cid}/equipe", {"membros": [{"agente": "claude", "conta": "claude1"}]}, esperado=400)
        self.s.api(f"/api/chats/{cid}/equipe", {"membros": [{"agente": "codex", "conta": "google"}]}, esperado=400)
        self.s.api(f"/api/chats/{cid}/equipe", {"membros": [{"agente": "agy", "conta": "google"}] * 2}, esperado=400)
        self.s.api(f"/api/chats/{cid}/equipe", {"membros": [{"agente": "agy", "conta": "nope"}]}, esperado=400)
        chat = self.equipe(cid, rodadas=99, modo="??")
        self.assertEqual((chat["equipe"]["rodadas"], chat["equipe"]["modo"]), (10, "lider"))
        self.assertEqual(chat["perm"], "bypassPermissions")
        # model and effort per member; the members follow the leader's access, now and later
        chat = self.s.api(f"/api/chats/{cid}/equipe", {"membros": [{"agente": "codex", "conta": "openai",
                                                                   "modelo": "gpt-fake-1", "effort": "high"}]})
        self.assertEqual([(m["modelo"], m["effort"]) for m in chat["equipe"]["membros"]], [("gpt-fake-1", "high")])
        self.s.api(f"/api/chats/{cid}/config", {"perm": "plan"})
        self.s.api(f"/api/chats/{cid}/enviar", {"texto": "team plan with plan mode"})
        chat = self.espera_n(cid, 4, 40)
        ex = self.execs_codex()[-1]
        self.assertIn('sandbox_mode="read-only"', ex)
        self.assertEqual(ex[ex.index("-m") + 1], "gpt-fake-1")
        self.assertIn('model_reasoning_effort="high"', ex)
        self.assertEqual(chat["equipe"]["membros"][0]["perm"], "read-only")
        # out of the team: the leader alone again
        n = len(self.execs_codex())
        chat = self.s.api(f"/api/chats/{cid}/equipe", {"sair": True})
        self.assertFalse(chat["equipe"]["ativa"])
        self.assertEqual(next(x for x in self.s.api("/api/estado")["chats"] if x["id"] == cid)["equipe"], [])
        self.s.api(f"/api/chats/{cid}/enviar", {"texto": "team plan solo"})
        self.espera_n(cid, 6)
        time.sleep(0.4)
        self.assertEqual(len(self.s.api(f"/api/chats/{cid}")["mensagens"]), 6)
        self.assertEqual(len(self.execs_codex()), n)
        # back again: the member goes on in its session
        self.equipe(cid)
        d = self.s.api(f"/api/chats/{cid}/duplicar", {})
        self.assertEqual([m["agente"] for m in d["equipe"]["membros"]], ["codex", "agy"])
        self.assertEqual([m["sessao"] for m in d["equipe"]["membros"]], ["", ""])
        self.assertTrue(self.s.api(f"/api/chats/{cid}")["equipe"]["membros"][0]["sessao"])

    def test_equipe_acesso_total_liga_e_desliga(self):
        c = self.novo_chat(perm="plan")
        chat = self.equipe(c["id"], acesso_total=True, rodadas=-1)
        self.assertEqual((chat["perm"], chat["equipe"]["rodadas"]), ("bypassPermissions", 1))
        self.assertEqual([m["perm"] for m in chat["equipe"]["membros"]], ["full", "skip"])
        # saving again with it on keeps the mode to go back to; off goes back there, members follow
        self.equipe(c["id"], acesso_total=True)
        chat = self.equipe(c["id"], acesso_total=False)
        self.assertEqual(chat["perm"], "plan")
        self.assertEqual([m["perm"] for m in chat["equipe"]["membros"]], ["read-only", "plan"])
        # a chat that was already in full access before the team: off means a mode that asks
        d = self.novo_chat()
        self.equipe(d["id"], acesso_total=True)
        chat = self.equipe(d["id"], acesso_total=False)
        self.assertEqual(chat["perm"], "acceptEdits")
        self.assertEqual(self.equipe(d["id"], rodadas=0)["equipe"]["rodadas"], 0)   # no limit
        # ending the team gives back the mode Full access replaced
        e = self.novo_chat(perm="acceptEdits")
        self.equipe(e["id"], acesso_total=True)
        chat = self.s.api(f"/api/chats/{e['id']}/equipe", {"sair": True})
        self.assertEqual((chat["perm"], chat["equipe"]["ativa"]), ("acceptEdits", False))
        # the leader cannot move onto the account of one of its members
        self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Team Pal"})
        pal = next(x["id"] for x in self.s.api("/api/estado")["contas"] if x["nome"] == "Team Pal")
        self.s.api(f"/api/chats/{e['id']}/equipe", {"membros": [{"agente": "claude", "conta": pal}]})
        self.s.api(f"/api/chats/{e['id']}/conta", {"conta": pal}, esperado=400)
        self.s.api("/api/contas/editar", {"id": pal, "remover": True})

    def test_equipe_membro_que_falha_nao_para_os_outros(self):
        self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Team Gone"})
        conta = next(x["id"] for x in self.s.api("/api/estado")["contas"] if x["nome"] == "Team Gone")
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/equipe", {"modo": "vez", "membros": [
            {"agente": "claude", "conta": conta}, {"agente": "agy", "conta": "google"}]})
        self.s.api("/api/contas/editar", {"id": conta, "remover": True})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hello team"})
        chat = self.espera_n(c["id"], 4, 40)
        ms = chat["mensagens"]
        self.assertEqual([(m.get("convidado") or {}).get("agente") or m["papel"] for m in ms],
                         ["usuario", "assistente", "claude", "agy"])
        self.assertIn("could not work", ms[2]["erro"])
        self.assertFalse(ms[3].get("erro"))

    def test_equipe_encerrar_depois_desta_resposta(self):
        c = self.novo_chat()
        self.equipe(c["id"])
        n = len(self.execs_codex())
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "team plan slow"})
        time.sleep(0.3)
        self.s.api(f"/api/chats/{c['id']}/equipe", {"encerrar": True})
        chat = self.espera_n(c["id"], 2)
        time.sleep(0.5)
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertEqual(len(chat["mensagens"]), 2)
        self.assertTrue(chat["mensagens"][1]["tarefas"])
        self.assertEqual(len(self.execs_codex()), n)
        self.assertNotIn("encerrar", chat["equipe"])
        # the next message of yours is a fresh turn
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "team plan again"})
        self.espera_n(c["id"], 7, 40)

    def test_equipe_editar_recomeca_os_membros(self):
        c = self.novo_chat()
        self.equipe(c["id"], modo="vez")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "first try"})
        chat = self.espera_n(c["id"], 4, 40)
        self.assertTrue(all(m["sessao"] for m in chat["equipe"]["membros"]))
        n = len(self.execs_codex())
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 0, "texto": "second try"})
        chat = self.espera_n(c["id"], 4, 40)
        self.assertEqual(chat["mensagens"][0]["texto"], "second try")
        self.assertNotIn("resume", self.execs_codex()[n])   # its replies were cut: a fresh session

    def test_equipe_tarefas_do_texto(self):
        tmp = Path(tempfile.mkdtemp(prefix="agents-web-equipe-"))
        try:
            codigo = textwrap.dedent("""
                import sys, json
                sys.path.insert(0, sys.argv[1])
                import server
                server.CFG = {"contas": [{"id": "claude1", "agente": "claude", "nome": "Main"},
                                         {"id": "claude2", "agente": "claude", "nome": "Work Pal"},
                                         {"id": "openai", "agente": "codex", "nome": "GPT"},
                                         {"id": "google", "agente": "agy", "nome": "Antigravity"}], "padrao": {}}
                c = {"agente": "claude", "conta": "claude1", "equipe": {"ativa": True, "membros": [
                    {"agente": "claude", "conta": "claude2"}, {"agente": "codex", "conta": "openai"},
                    {"agente": "agy", "conta": "google"}]}}
                txt = ("Plan:\\n<<TASK Claude (Work Pal)>>\\nbackend\\n<< end >>\\nmiddle words\\n"
                       "<<task openai>>front\\n<<task Antigravity>>\\n\\n<<task GEMINI>>docs")
                print(json.dumps({"nomes": server.nomes_equipe(c), "t": server.tarefas_do_texto(c, txt),
                                  "nada": server.tarefas_do_texto(c, "no tasks <<loop stop>>"),
                                  "claude": server.membro_por_nome(c, "claude"),
                                  "pal": server.membro_por_nome(c, "work pal"),
                                  "lider": server.membro_por_nome(c, "Claude (Main)")}))
            """)
            env = {"HOME": str(tmp), "PATH": "/usr/bin:/bin", "TZ": "UTC"}
            r = subprocess.run([sys.executable, "-c", codigo, str(SERVIDOR.parent)], env=env,
                               capture_output=True, text=True, timeout=60)
            out = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertEqual(out["nomes"], ["Claude (Main)", ["Claude (Work Pal)", "Codex", "Antigravity"]])
            texto, ts = out["t"]
            self.assertEqual(texto, "Plan:\n\nmiddle words")
            # an empty block is skipped, two blocks for one member join, OpenAI and Gemini find their AI
            self.assertEqual([(t["m"], t["nome"], t["texto"]) for t in ts],
                             [(0, "Claude (Work Pal)", "backend"), (1, "Codex", "front"), (2, "Antigravity", "docs")])
            self.assertEqual(out["nada"], ["no tasks <<loop stop>>", []])
            self.assertEqual(out["claude"], -1)   # the leader is a Claude too: its own part stays with it
            self.assertEqual(out["lider"], -1)
            self.assertEqual(out["pal"], 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---------------------------------------------------------------- Codex (2.4.0)
    def args_codex(self):
        p = self.s.home / "codex-args.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def execs_codex(self):
        return [x["args"] for x in self.args_codex() if x["args"][:1] == ["exec"]]

    def prompts_codex(self):
        p = self.s.home / "codex-prompts.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def chat_codex(self, **kw):
        return self.s.api("/api/chats", {"agente": "codex", **kw})

    def test_codex_conversa_ferramentas_e_retomada(self):
        c = self.chat_codex()
        self.assertEqual(c["conta"], "openai")
        self.assertEqual(c["perm"], "full")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "please run it"})
        chat = self.s.espera_parado(c["id"])
        m = chat["mensagens"][-1]
        self.assertEqual(m["texto"], "codex: please run it")
        self.assertIn("Thinking", m["pensamento"])
        self.assertEqual([f["nome"] for f in m["ferramentas"]], ["Bash"])
        self.assertEqual(m["ferramentas"][0]["saida"].strip(), "a.txt")
        self.assertEqual(m["uso"]["entrada"], 200)   # OpenAI counts the cached part inside input_tokens
        self.assertEqual(m["uso"]["cache_l"], 1000)
        self.assertEqual(chat["sessao"], "019a0000-0000-7000-8000-00000000c0de")
        a = self.execs_codex()[-1]
        self.assertEqual(a[:4], ["exec", "--json", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox"])
        self.assertEqual(a[-1], "-")
        self.assertNotIn("resume", a)
        self.assertIn("[Interface note:", self.prompts_codex()[-1])
        # the next message resumes the same thread, without the note
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "second"})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["mensagens"][-1]["texto"], "codex: second")
        a = self.execs_codex()[-1]
        self.assertEqual(a[-3:], ["resume", "019a0000-0000-7000-8000-00000000c0de", "-"])
        self.assertNotIn("[Interface note:", self.prompts_codex()[-1])

    def test_codex_permissao_esforco_e_falha(self):
        c = self.chat_codex(perm="read-only", modelo="gpt-fake-1", effort="high")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "make it fail"})
        chat = self.s.espera_parado(c["id"])
        a = self.execs_codex()[-1]
        for par in (["-m", "gpt-fake-1"], ["-c", 'model_reasoning_effort="high"'], ["-c", 'sandbox_mode="read-only"']):
            i = a.index(par[0], a.index(par[1]) - 1)
            self.assertEqual(a[i:i + 2], par)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", a)
        self.assertEqual(chat["mensagens"][-1]["erro"], "the fake model failed")
        self.assertEqual(chat["mensagens"][-1]["effort"], "high")

    def test_codex_conta_modelos_e_uso(self):
        st = self.s.api("/api/contas/status?forcar=1")
        self.assertTrue(st["openai"]["logado"])
        ms = self.s.api("/api/modelos?agente=codex")
        self.assertEqual([m["id"] for m in ms], ["", "gpt-fake-1"])   # Default first, with what it stands for
        self.assertEqual((ms[0]["modelo"], ms[0]["esforco"]), ("gpt-fake-1", ""))
        self.assertEqual((ms[1]["esforcos"], ms[1]["padrao"]), (["low", "medium", "high"], "medium"))
        uso = self.s.api("/api/uso?forcar=openai")
        lim = uso["limites"]["openai"]
        self.assertEqual([(j["nome"], j["usado"]) for j in lim["janelas"]], [("5 hours", 12), ("Weekly", 40)])
        self.assertEqual(lim["email"], "fake@example.com")
        self.assertEqual(lim["plano"], "plus")
        # a second Codex account gets its own CODEX_HOME
        n = self.s.api("/api/contas/nova", {"agente": "codex", "nome": "Work GPT"})
        c = self.chat_codex(conta=n["id"])
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
        chat = self.s.espera_parado(c["id"])
        self.assertTrue(self.args_codex()[-1]["codex_home"].endswith("/contas/" + n["id"]))
        self.assertEqual(chat["mensagens"][-1]["effort"], "medium")   # the model's own default
        # its config.toml sets its own default effort: Default says so, and replies show it
        cfg = Path(self.args_codex()[-1]["codex_home"]) / "config.toml"
        cfg.write_text('model_reasoning_effort = "high"\n\n[projects]\nmodel_reasoning_effort = "low"\n')
        try:
            ms = self.s.api(f"/api/modelos?agente=codex&conta={n['id']}")
            self.assertEqual((ms[0]["modelo"], ms[0]["esforco"]), ("gpt-fake-1", "high"))
            self.assertEqual(self.s.api("/api/modelos?agente=codex&conta=openai")[0]["esforco"], "")
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "again"})
            self.assertEqual(self.s.espera_parado(c["id"])["mensagens"][-1]["effort"], "high")
            cfg.write_text("model_reasoning_effort = 'low'\n")   # TOML's literal strings too
            self.assertEqual(self.s.api(f"/api/modelos?agente=codex&conta={n['id']}")[0]["esforco"], "low")
        finally:
            cfg.unlink()

    def test_codex_login_com_codigo(self):
        conta = {"id": "openai"}   # the default Codex account
        r = self.s.api("/api/contas/login", {"id": conta["id"], "dispositivo": True})
        self.assertEqual(r, {"url": "https://auth.example.invalid/codex/device", "codigo": "ABCD-12345"})
        (self.s.home / "codex-login-mudo").write_text("")
        try:
            self.s.api("/api/contas/login", {"id": conta["id"], "dispositivo": True}, esperado=400)
        finally:
            (self.s.home / "codex-login-mudo").unlink()
        # both sign in runs are reaped: no zombie stays under the server
        def zumbis():
            out = subprocess.run(["ps", "-o", "stat=", "--ppid", str(self.s.proc.pid)],
                                 capture_output=True, text=True).stdout
            return [l for l in out.split() if l.startswith("Z")]
        for _ in range(40):
            if not zumbis():
                break
            time.sleep(0.1)
        self.assertEqual(zumbis(), [])

    def test_codex_uso_independente_e_ultima_leitura(self):
        conta = self.s.api("/api/contas/nova", {"agente": "codex", "nome": "Usage test"})
        cid = conta["id"]
        url = f"/api/uso/codex?conta={cid}"
        antes = len(self.args_codex())
        inicial = self.s.api(url)
        self.assertEqual(inicial["janelas"][0]["usado"], 12)
        args = self.args_codex()[antes:]
        self.assertEqual([a["args"] for a in args], [["app-server"]])
        pasta = Path(args[0]["codex_home"])
        pct, falha = pasta / "rate-limits-percent", pasta / "rate-limits-offline"
        try:
            pct.write_text("28")
            self.assertEqual(self.s.api(url)["janelas"][0]["usado"], 12)
            falha.touch()
            ultimo = self.s.api(url + "&forcar=1")
            self.assertTrue(ultimo["antigo"])
            self.assertEqual(ultimo["quando"], inicial["quando"])
            self.assertEqual(ultimo["janelas"], inicial["janelas"])
            falha.unlink()
            atual = self.s.api(url + "&forcar=1")
            self.assertEqual(atual["janelas"][0]["usado"], 28)
            self.assertFalse(atual.get("antigo", False))
            geral = self.s.api("/api/uso?sem_codex=1")
            self.assertNotIn(cid, geral["limites"])
            self.assertIn(cid, geral["tokens"])
        finally:
            pct.unlink(missing_ok=True)
            falha.unlink(missing_ok=True)
            self.s.api("/api/contas/editar", {"id": cid, "remover": True})

    def test_codex_uso_durante_resposta_le_a_cota_da_sessao(self):
        conta = self.s.api("/api/contas/nova", {"agente": "codex", "nome": "Usage stream"})
        cid = conta["id"]
        chat = self.chat_codex(conta=cid)
        url = f"/api/uso/codex?conta={cid}"
        self.assertEqual(self.s.api(url)["janelas"][0]["usado"], 12)
        pasta = Path(self.args_codex()[-1]["codex_home"])
        try:
            self.s.api(f"/api/chats/{chat['id']}/enviar", {"texto": "quota stream"})
            fim = time.monotonic() + 3
            while not any(p.stat().st_size for p in (pasta / "sessions").glob("*.jsonl")) and time.monotonic() < fim:
                time.sleep(.02)
            antes = sum(a["args"] == ["app-server"] for a in self.args_codex())
            uso = self.s.api(url)
            self.assertEqual([(j["minutos"], j["usado"]) for j in uso["janelas"]], [(300, 37), (10080, 41)])
            self.assertEqual(sum(a["args"] == ["app-server"] for a in self.args_codex()), antes)
            self.assertTrue(self.s.api(f"/api/chats/{chat['id']}")["rodando"])
        finally:
            (pasta / "quota-stream-finish").touch()
            self.s.espera_parado(chat["id"])
            self.s.api("/api/contas/editar", {"id": cid, "remover": True})

    # ---------------------------------------------------------------- slash commands
    def test_comandos_da_lista(self):
        nomes = lambda ag: [x["nome"] for x in self.s.api(f"/api/comandos?agente={ag}")]
        cx = nomes("codex")
        for n in ("clear", "compact", "loop", "model", "effort", "usage", "new"):
            self.assertIn(n, cx)
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(c["id"])
        cl = self.s.api(f"/api/comandos?chat={c['id']}")
        por = {x["nome"]: x for x in cl}
        self.assertEqual(por["compact"]["fonte"], "cli")
        self.assertEqual(por["fakeskill"]["fonte"], "skill")
        self.assertNotIn("doctor", por)   # works only in the terminal
        self.assertEqual(len([x for x in cl if x["nome"] == "loop"]), 1)

    def test_clear_abre_sessao_nova(self):
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "one"})
        self.s.espera_parado(c["id"])
        r = self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/clear"})
        self.assertIn("cleared", r["aviso"])
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertEqual(chat["sessao"], "")
        self.assertEqual(chat["divisores"][-1], {**chat["divisores"][-1], "i": 2, "tipo": "limpo"})
        self.assertEqual(len(chat["mensagens"]), 2)   # /clear itself is no message
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "two"})
        self.s.espera_parado(c["id"])
        self.assertNotIn("resume", self.execs_codex()[-1])
        self.assertIn("[Interface note:", self.prompts_codex()[-1])

    def test_model_e_effort_pelo_texto(self):
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/model gpt-fake-1"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/effort low"})
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertEqual((chat["modelo"], chat["effort"]), ("gpt-fake-1", "low"))
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/effort turbo"}, esperado=400)
        self.assertEqual(chat["mensagens"], [])

    def test_modelos_do_claude_como_no_model_da_cli(self):
        """Claude's model list is the one /model shows for that account, read from the CLI with control requests
        and no message: Default says which model it is, and each model has its effort levels and the effort it
        runs at when the chat picks none."""
        ms = self.s.api("/api/modelos?agente=claude&conta=claude1&forcar=1")
        self.assertEqual([(m["id"], m["nome"]) for m in ms], [("", "Default"), ("opus", "Fake Opus 9"),
                         ("sonnet", "Fake Sonnet 9"), ("claude-fake-haiku-1", "Fake Haiku 1"),
                         ("claude-fake-pago", "Fake Paid 1")])
        # a model the plan cannot use stays listed, as in /model, and says why
        self.assertEqual((ms[4]["aviso"], ms[4]["esforco"]), ("Usage credits are required for this model", ""))
        d = ms[0]
        self.assertEqual((d["modelo"], d["nome_modelo"], d["esforco"]), ("claude-fake-opus-9", "Fake Opus 9", "xhigh"))
        self.assertEqual((ms[2]["niveis"], ms[2]["esforco"]), (["low", "medium", "high"], "medium"))
        self.assertEqual((ms[3]["niveis"], ms[3]["esforco"]), ([], ""))   # takes no effort
        self.assertNotIn("(alias)", json.dumps(ms))
        self.assertFalse((self.s.home / "claude-args.jsonl").exists() and any(
            "--no-session-persistence" in a for a in self.s.args_claude()))   # never a chat run
        lidos = lambda: [json.loads(l) for l in (self.s.home / "claude-modelos.jsonl").read_text().splitlines()]
        n = len(lidos())
        self.s.api("/api/modelos?agente=claude&conta=claude1")   # kept for a while
        self.assertEqual(len(lidos()), n)
        # it starts no MCP server and runs no hook
        a = lidos()[-1]["args"]
        self.assertIn("--strict-mcp-config", a)
        self.assertEqual(json.loads(a[a.index("--settings") + 1]), {"disableAllHooks": True})
        # a reply on Default records the effort it really ran at
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
        self.assertEqual(self.s.espera_parado(c["id"])["mensagens"][-1]["effort"], "xhigh")
        # a CLI that cannot answer (signed out) keeps the last list it gave, or the CLI's aliases
        pasta = self.s.home / ".claude"
        pasta.mkdir(exist_ok=True)
        (pasta / "sem-modelos").write_text("")
        try:
            self.assertEqual(self.s.api("/api/modelos?agente=claude&forcar=1")[1]["nome"], "Fake Opus 9")
        finally:
            (pasta / "sem-modelos").unlink()
        # an account whose CLI cannot answer gets the aliases and is not asked again for a while (each page
        # load would start one more CLI)
        nova = self.s.api("/api/contas/nova", {"agente": "claude", "nome": "Signed Out"})
        self.s.dir_conta(nova["id"]).mkdir(parents=True, exist_ok=True)
        (self.s.dir_conta(nova["id"]) / "sem-modelos").write_text("")
        for _ in range(3):
            self.assertEqual([m["id"] for m in self.s.api(f"/api/modelos?agente=claude&conta={nova['id']}")],
                             ["", "opus", "sonnet", "haiku"])
        self.assertEqual(sum(Path(x["conta"]) == self.s.dir_conta(nova["id"]) for x in lidos()), 1)

    def test_modelos_e_effort_do_antigravity(self):
        """Antigravity's model ids carry the effort: the list tells each one's family and level, and /effort moves
        the chat to the same family at another level."""
        AGY = self.s.home / ".gemini/antigravity-cli"
        AGY.mkdir(parents=True, exist_ok=True)
        (AGY / "settings.json").write_text(json.dumps({"model": "Gemini Fake Flash (High)"}))
        ms = {m["id"]: m for m in self.s.api("/api/modelos?agente=agy")}
        self.assertEqual({k: ms["gemini-fake-pro-xhigh"].get(k) for k in ("familia", "nome_familia", "nivel")},
                         {"familia": "gemini-fake-pro", "nome_familia": "Gemini Fake Pro", "nivel": "xhigh"})
        self.assertNotIn("nivel", ms["fake-orchestrator"])   # (Neon) is a name, not a level
        self.assertEqual([k for k, m in ms.items() if m.get("padrao")], ["gemini-fake-flash-high"])
        self.assertIn("effort", [x["nome"] for x in self.s.api("/api/comandos?agente=agy")])

        c = self.s.api("/api/chats", {"agente": "agy"})
        u = f"/api/chats/{c['id']}"
        self.s.api(u + "/enviar", {"texto": "/effort low"})   # no model picked: agy's default family
        self.assertEqual(self.s.api(u)["modelo"], "gemini-fake-flash-low")
        self.s.api(u + "/config", {"modelo": "gemini-fake-pro-high"})
        self.s.api(u + "/enviar", {"texto": "/effort xhigh"})
        self.assertEqual(self.s.api(u)["modelo"], "gemini-fake-pro-xhigh")
        r = self.s.api(u + "/enviar", {"texto": "/effort medium"}, esperado=400)
        self.assertIn("low, high, xhigh", r["erro"])
        self.s.api(u + "/enviar", {"texto": "hello"})
        chat = self.s.espera_parado(c["id"])
        args = [json.loads(l) for l in (self.s.home / "agy-args.jsonl").read_text().splitlines()][-1]
        self.assertEqual(args[args.index("--model") + 1], "gemini-fake-pro-xhigh")
        self.assertNotIn("--effort", args)
        self.assertEqual(chat["mensagens"][-1]["effort"], "xhigh")
        self.assertEqual([m["texto"] for m in chat["mensagens"] if m["papel"] == "usuario"], ["hello"])
        self.s.api(u + "/enviar", {"texto": "/effort default"})   # back to agy's own default
        self.assertEqual(self.s.api(u)["modelo"], "")

    def test_compact_codex_resume_numa_sessao_nova(self):
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "remember banana"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/compact"})
        chat = self.s.espera_parado(c["id"])
        self.assertIn("Summarize our whole conversation", self.prompts_codex()[-1])
        self.assertEqual(chat["mensagens"][-2]["texto"], "/compact")
        self.assertTrue(chat["mensagens"][-1]["compacto"]["web"])
        self.assertEqual(chat["sessao"], "")
        self.assertTrue(chat["resumo_ctx"])
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "what now"})
        chat = self.s.espera_parado(c["id"])
        self.assertNotIn("resume", self.execs_codex()[-1])
        self.assertIn("[Summary of this chat so far", self.prompts_codex()[-1])
        self.assertNotIn("resumo_ctx", chat)
        self.assertTrue(chat["sessao"])

    def test_compact_e_context_do_claude(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/compact"})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(self.s.stdin_claude()[-1]["message"]["content"], "/compact")
        self.assertEqual(chat["mensagens"][-1]["compacto"], {"antes": 19553, "depois": 5815, "como": "manual"})
        self.assertEqual(chat["divisores"][-1]["tipo"], "compacto")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/context"})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["mensagens"][-1]["texto"], "## Context Usage 11.9k")
        self.assertTrue(chat["mensagens"][-1]["local"])

    # ---------------------------------------------------------------- loops
    def test_loop_codex_no_ritmo_dele(self):
        c = self.chat_codex()
        r = self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop loop again"})
        self.assertTrue(r["rodando"])
        chat = self.s.espera_parado(c["id"])
        self.assertIn("Agents Web loop, run 1", self.prompts_codex()[-1])
        self.assertEqual(chat["mensagens"][-1]["texto"], "codex: loop again")   # the marker is gone
        lp = chat["loop"]
        self.assertEqual(lp["modo"], "ritmo")
        self.assertAlmostEqual(lp["proximo"], time.time() + 300, delta=15)
        self.assertGreaterEqual(self.s.api("/api/estado")["chats"][0]["loop"], 1)
        # run now (the page's button): run 2 goes out with the same task
        self.s.api(f"/api/chats/{c['id']}/loop", {"agora": True})
        fim = time.time() + 15
        while time.time() < fim and len(self.s.api(f"/api/chats/{c['id']}")["mensagens"]) < 4:
            time.sleep(0.1)
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["mensagens"][-2]["loop"], 2)
        self.assertIn("Agents Web loop, run 2", self.prompts_codex()[-1])
        self.assertEqual(chat["loop"]["voltas"], 2)
        r = self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop stop"})
        self.assertEqual(r["aviso"], "Loop stopped")
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertNotIn("loop", chat)
        self.assertEqual(chat["ultimo_loop"]["voltas"], 2)

    def test_parar_uma_volta_no_ritmo_da_ia_encerra_o_loop(self):
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop slow loop again"})
        time.sleep(0.8)
        self.s.api(f"/api/chats/{c['id']}/parar", {})
        chat = self.s.espera_parado(c["id"], 15)
        self.assertNotIn("loop", chat)   # nothing would ever say when to run again
        self.assertEqual(chat["ultimo_loop"]["motivo"], "you stopped a run")

    def test_frase_com_barra_vai_como_mensagem(self):
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/model is too slow, pick a faster one"})
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(chat["modelo"], "")
        self.assertEqual(chat["mensagens"][-1]["texto"], "codex: /model is too slow, pick a faster one")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/clear the cache folder"})
        chat = self.s.espera_parado(c["id"])
        self.assertTrue(chat["sessao"])   # not cleared: it went to Codex as a message
        self.assertNotIn("divisores", chat)

    def test_comando_do_claude_em_dupla_leva_o_que_a_outra_ia_disse(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "hi"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/convidar", {"agente": "codex", "conta": "openai", "modo": "uma",
                                                       "texto": "your view"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/context"})
        self.s.espera_parado(c["id"])
        enviado = self.s.stdin_claude()[-1]["message"]["content"]
        if isinstance(enviado, list):
            enviado = " ".join(x.get("text", "") for x in enviado)
        self.assertIn("<conversation>", enviado)   # Codex's reply reached Claude, the command went as text
        self.assertIn("/context", enviado)
        # with nothing new from the other AI the command goes to the CLI as it is
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/context"})
        self.s.espera_parado(c["id"])
        self.assertEqual(self.s.stdin_claude()[-1]["message"]["content"], "/context")

    def test_loop_termina_quando_a_ia_diz(self):
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop 10m stop the loop"})
        chat = self.s.espera_parado(c["id"])
        self.assertIn("every 10 minutes", self.prompts_codex()[-1])
        self.assertNotIn("loop", chat)
        self.assertIn("done", chat["ultimo_loop"]["motivo"])

    def test_loop_do_claude_sobrevive_ao_fim_do_cli(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "schedule wakeup please"})
        chat = self.s.espera_parado(c["id"])
        lp = chat["loop"]
        self.assertEqual((lp["modo"], lp["prompt"], lp["fonte"]), ("ritmo", "/loop check the build", "claude"))
        self.assertAlmostEqual(lp["proximo"], time.time() + 120, delta=15)
        self.s.api(f"/api/chats/{c['id']}/loop", {"agora": True})
        fim = time.time() + 15
        while time.time() < fim and len(self.s.api(f"/api/chats/{c['id']}")["mensagens"]) < 4:
            time.sleep(0.1)
        chat = self.s.espera_parado(c["id"])
        self.assertEqual(self.s.stdin_claude()[-1]["message"]["content"], "/loop check the build")
        # that run did not schedule another one: the loop is over
        self.assertNotIn("loop", chat)
        self.assertIn("did not schedule", chat["ultimo_loop"]["motivo"])

    def _espera_msgs(self, cid, n, seg=15):
        fim = time.time() + seg
        while time.time() < fim:
            c = self.s.api(f"/api/chats/{cid}")
            if len(c["mensagens"]) >= n:
                return c
            time.sleep(0.1)
        self.fail(f"fewer than {n} messages after {seg} s")

    def test_loop_seguido_roda_assim_que_a_resposta_acaba(self):
        for c in (self.chat_codex(), self.novo_chat()):
            with self.subTest(c["agente"]):
                self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop now slow work"})
                chat = self._espera_msgs(c["id"], 6, 25)
                ms = chat["mensagens"]
                self.assertEqual([m.get("loop") for m in ms[:5:2]], [1, 2, 3])
                for i in (2, 4):   # no watcher wait between the end of a reply and the next run
                    self.assertLess(ms[i]["ts"] - ms[i - 1]["ts"] - ms[i - 1].get("duracao", 0), 2.5)
                self.assertEqual((chat["loop"]["fonte"], chat["loop"]["seguido"]), ("web", True))
                # stopping during a run ends it for good
                self.assertTrue(self.s.api(f"/api/chats/{c['id']}/loop", {"parar": True})["ok"])
                n = len(self.s.espera_parado(c["id"])["mensagens"])
                time.sleep(6)
                chat = self.s.api(f"/api/chats/{c['id']}")
                self.assertEqual(len(chat["mensagens"]), n)
                self.assertNotIn("loop", chat)
        self.assertIn("back to back", self.prompts_codex()[-1])
        self.assertIn("back to back", self.s.stdin_claude()[-1]["message"]["content"])

    def test_loop_seguido_termina_quando_a_ia_diz(self):
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop now stop the loop"})
        chat = self.s.espera_parado(c["id"])
        self.assertNotIn("loop", chat)
        self.assertEqual(len(chat["mensagens"]), 2)
        self.assertIn("done", chat["ultimo_loop"]["motivo"])
        with self.assertRaises(Exception):
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop now"})

    def test_loop_seguido_no_botao_e_nas_preferencias(self):
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop slow loop again"})
        self.assertGreater(self.s.espera_parado(c["id"])["loop"]["proximo"], time.time() + 200)
        # it was waiting 5 minutes: the button runs it now, and again after that
        self.s.api(f"/api/chats/{c['id']}/loop", {"seguido": True})
        self._espera_msgs(c["id"], 6, 25)
        # off again: the waiting time is back
        self.s.api(f"/api/chats/{c['id']}/loop", {"seguido": False})
        self.assertGreater(self.s.espera_parado(c["id"])["loop"]["proximo"], time.time() + 200)
        self.s.api(f"/api/chats/{c['id']}/loop", {"parar": True})
        self.s.api("/api/preferencias", {"loop_seguido": True})
        try:
            c = self.chat_codex()
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop slow loop again"})
            self._espera_msgs(c["id"], 4, 20)
            self.s.api(f"/api/chats/{c['id']}/loop", {"parar": True})
            self.s.espera_parado(c["id"])
            # Claude's own /loop: its wakeup in 2 minutes goes out at once
            c = self.novo_chat()
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "schedule wakeup please"})
            chat = self._espera_msgs(c["id"], 3, 10)
            self.assertEqual(chat["mensagens"][2]["texto"], "/loop check the build")
            # an interval is yours: it keeps its time
            c = self.chat_codex()
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop 10m work"})
            self.assertGreater(self.s.espera_parado(c["id"])["loop"]["proximo"], time.time() + 500)
        finally:
            self.s.api("/api/preferencias", {"loop_seguido": False})

    def test_parar_o_loop_durante_uma_volta_do_claude_vale(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "schedule wakeup slow"})
        time.sleep(0.5)
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/loop stop"})
        self.assertNotIn("loop", self.s.espera_parado(c["id"]))

    def test_loop_segue_com_outra_ia_no_limite(self):
        limitado = self.s.dir_conta("claude1") / "limitado"
        self.s.api("/api/preferencias", {"troca_auto": False, "loop_reserva": {"ativo": True, "lista": [
            {"agente": "claude", "conta": "claude1", "modelo": "", "effort": "low"},   # the one at its limit: skipped
            {"agente": "codex", "conta": "", "modelo": "gpt-fake-1", "effort": "low"}]}})
        try:
            # this loop is set to wait: it stays on Claude
            c0 = self.novo_chat()
            self.s.api(f"/api/chats/{c0['id']}/enviar", {"texto": "schedule wakeup please"})
            self.s.espera_parado(c0["id"])
            self.assertEqual(self.s.api(f"/api/chats/{c0['id']}/loop", {"reserva": False})["reserva"], False)
            c = self.novo_chat()
            self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "schedule wakeup please"})
            self.assertEqual(self.s.espera_parado(c["id"])["loop"]["fonte"], "claude")
            self.s.dir_conta("claude1").mkdir(parents=True, exist_ok=True)
            limitado.write_text("")
            self.s.api(f"/api/chats/{c0['id']}/loop", {"agora": True})
            self.s.api(f"/api/chats/{c['id']}/loop", {"agora": True})
            fim = time.time() + 40
            while time.time() < fim and self.s.api(f"/api/chats/{c['id']}")["agente"] != "codex":
                time.sleep(0.2)
            fim = time.time() + 40   # then the loop runs again, on Codex, within its 15 s check
            while time.time() < fim and not self.s.api(f"/api/chats/{c['id']}")["mensagens"][-1]["texto"].startswith("codex"):
                time.sleep(0.3)
            chat = self.s.espera_parado(c["id"])
            self.assertEqual((chat["agente"], chat["conta"], chat["modelo"], chat["effort"]),
                             ("codex", "openai", "gpt-fake-1", "low"))
            falhou = next(m for m in chat["mensagens"] if m.get("troca_loop"))
            self.assertIn("5-hour limit", falhou["erro"])
            t = falhou["troca_loop"]
            self.assertEqual((t["de"]["agente"], t["de"]["conta"], t["para"]["agente"], t["para"]["effort"]),
                             ("claude", "claude1", "codex", "low"))
            self.assertIn("GPT Fake 1", t["nome"])
            # Codex got the whole chat and the task without Claude's "/loop", as a web loop run
            p = self.prompts_codex()[-1]
            self.assertIn("<conversation>", p)
            self.assertIn("Agents Web loop, run 2", p)
            self.assertTrue(p.rstrip().endswith("check the build"))
            self.assertNotIn("/loop check", p.split("<conversation>")[0])
            a = self.execs_codex()[-1]
            self.assertIn('model_reasoning_effort="low"', a)
            self.assertEqual(chat["mensagens"][-2]["loop"], 2)
            self.assertEqual(chat["convidado"]["agente"], "claude")   # Claude can come back with Keep only
            # the loop that was set to wait did not move
            c0 = self.s.espera_parado(c0["id"])
            self.assertEqual(c0["agente"], "claude")
            self.assertFalse(any(m.get("troca_loop") for m in c0["mensagens"]))
        finally:
            limitado.unlink(missing_ok=True)
            self.s.api("/api/preferencias", {"loop_reserva": {"ativo": False}})

    def test_loop_cron_do_claude(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "cron create"})
        chat = self.s.espera_parado(c["id"])
        lp = chat["loop"]
        self.assertEqual((lp["modo"], lp["cron"], lp["job"]), ("cron", "*/5 * * * *", "4355afb5"))
        prox = time.localtime(lp["proximo"])
        self.assertEqual(prox.tm_min % 5, 0)
        self.assertLessEqual(lp["proximo"] - time.time(), 301)
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "cron delete"})
        chat = self.s.espera_parado(c["id"])
        self.assertNotIn("loop", chat)


    # ---------------------------------------------------------------- 2.5.0
    def test_gzip_quando_o_navegador_aceita(self):
        st, z, h = self.s.pedir("GET", "/", None, {"Accept-Encoding": "gzip, deflate, br"})
        self.assertEqual((st, h.get("Content-Encoding"), h.get("Vary")), (200, "gzip", "Accept-Encoding"))
        st, cru, h2 = self.s.pedir("GET", "/")
        self.assertNotIn("Content-Encoding", h2)
        self.assertEqual(gzip.decompress(z), cru)
        self.assertEqual(int(h["Content-Length"]), len(z))
        self.assertLess(len(z), len(cru) // 2)
        # JSON from the API too; a tiny answer is not worth it
        c = self.s.api("/api/chats", {"agente": "claude", "titulo": "x"})
        arq = self.s.home / ".local/share/agents-web/chats" / f"{c['id']}.json"
        d = json.loads(arq.read_text())
        d["mensagens"] = [{"papel": "usuario", "texto": "a long message " * 400, "anexos": [], "ts": 1}]
        arq.write_text(json.dumps(d))
        st, z, h = self.s.pedir("GET", f"/api/chats/{c['id']}", None, {"X-Token": self.s.token, "Accept-Encoding": "gzip"})
        st, cru, _ = self.s.pedir("GET", f"/api/chats/{c['id']}", None, {"X-Token": self.s.token})
        self.assertGreater(len(cru), 2048)
        self.assertEqual(h.get("Content-Encoding"), "gzip")
        self.assertEqual(json.loads(gzip.decompress(z))["id"], c["id"])
        st, b, h = self.s.pedir("GET", "/api/nada", None, {"X-Token": self.s.token, "Accept-Encoding": "gzip"})
        self.assertNotIn("Content-Encoding", h)

    def test_arquivos_para_mencao_com_arroba(self):
        proj = self.s.home / "proj-mencao"
        for p in ("src/server.py", "src/web/index.html", "README.md", "docs notes.txt", "node_modules/x/i.js",
                  ".hidden/s.txt", "venv/lib/a.py"):
            (proj / p).parent.mkdir(parents=True, exist_ok=True)
            (proj / p).write_text("x")
        c = self.s.api("/api/chats", {"agente": "claude", "cwd": str(proj)})
        r = self.s.api(f"/api/arquivos?chat={c['id']}&q=")
        self.assertEqual(r["base"], str(proj))
        self.assertEqual(sorted(r["itens"]), ["README.md", "docs notes.txt", "src/server.py", "src/web/index.html"])
        self.assertEqual(self.s.api(f"/api/arquivos?chat={c['id']}&q=index")["itens"], ["src/web/index.html"])
        self.assertEqual(self.s.api(f"/api/arquivos?chat={c['id']}&q=srv")["itens"][0], "src/server.py")
        self.assertEqual(self.s.api(f"/api/arquivos?chat={c['id']}&q=zzz")["itens"], [])
        # in a git repository the list is git's, so .gitignore counts
        if shutil.which("git"):
            repo = self.s.home / "proj-git"
            for p in ("a.py", "build.log", "lib/b.py"):
                (repo / p).parent.mkdir(parents=True, exist_ok=True)
                (repo / p).write_text("x")
            (repo / ".gitignore").write_text("*.log\n")
            subprocess.run(["git", "init", "-q", str(repo)], check=True, env={**os.environ, "HOME": str(self.s.home)})
            c2 = self.s.api("/api/chats", {"agente": "codex", "cwd": str(repo)})
            self.assertEqual(sorted(self.s.api(f"/api/arquivos?chat={c2['id']}&q=")["itens"]), [".gitignore", "a.py", "lib/b.py"])
        # a chat whose folder is gone lists nothing, an unknown chat is a 404
        shutil.rmtree(proj)
        self.assertEqual(self.s.api(f"/api/arquivos?chat={c['id']}&q=")["itens"], [])
        self.s.api("/api/arquivos?chat=0123456789ab&q=", esperado=404)

    def test_chat_leve_e_chamada_inteira(self):
        c = self.s.api("/api/chats", {"agente": "claude"})
        arq = self.s.home / ".local/share/agents-web/chats" / f"{c['id']}.json"
        d = json.loads(arq.read_text())
        grande = "line\n" * 2000
        entrada = json.dumps({"command": "cat big.txt", "content": "y" * 5000})
        todos = json.dumps({"todos": [{"content": "step %d " % i * 20, "status": "pending"} for i in range(40)]})
        d["mensagens"] = [{"papel": "usuario", "texto": "go", "anexos": [], "ts": 1},
                          {"papel": "assistente", "texto": "done", "ts": 2, "ferramentas": [
                              {"id": "t1", "nome": "Bash", "entrada": entrada, "saida": grande, "fim": True},
                              {"id": "t2", "nome": "Read", "entrada": '{"file_path": "/a"}', "saida": "short", "fim": True},
                              {"id": "t3", "nome": "TodoWrite", "entrada": todos, "saida": "ok", "fim": True}]}]
        arq.write_text(json.dumps(d))
        self.assertEqual(self.s.api(f"/api/chats/{c['id']}")["mensagens"][1]["ferramentas"][0]["saida"], grande)
        f1, f2, f3 = self.s.api(f"/api/chats/{c['id']}?leve=1")["mensagens"][1]["ferramentas"]
        self.assertTrue(f3["cortado"])
        self.assertLess(len(f3["entrada"]), len(todos))
        self.assertEqual(len(json.loads(f3["entrada"])["todos"]), 9)   # a list keeps valid JSON too
        self.assertTrue(f1["cortado"])
        self.assertLess(len(f1["saida"]) + len(f1["entrada"]), 2000)
        self.assertEqual(json.loads(f1["entrada"])["command"], "cat big.txt")   # still JSON, for the summary line
        self.assertNotIn("cortado", f2)
        self.assertEqual(f2["saida"], "short")
        r = self.s.api(f"/api/chats/{c['id']}/ferramenta?m=1&id=t1")
        self.assertEqual((r["entrada"], r["saida"]), (entrada, grande))
        self.assertEqual(self.s.api(f"/api/chats/{c['id']}/ferramenta?m=0&id=t1")["saida"], grande)   # index moved
        self.s.api(f"/api/chats/{c['id']}/ferramenta?m=1&id=nope", esperado=400)
        # the light copy is only for the answer: the chat on disk keeps everything
        self.assertEqual(json.loads(arq.read_text())["mensagens"][1]["ferramentas"][0]["saida"], grande)

    def test_codex_recebe_imagens_de_verdade(self):
        def sobe(nome, dados):
            st, b, _ = self.s.pedir("POST", "/api/upload?nome=" + nome, dados,
                                    {"X-Token": self.s.token, "Content-Type": "application/octet-stream"})
            self.assertEqual(st, 200)
            return json.loads(b)
        img = sobe("shot.png", b"\x89PNG\r\n\x1a\n" + os.urandom(64))
        txt = sobe("notes.txt", b"hello")
        c = self.chat_codex()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "what is in the picture", "anexos": [img["id"], txt["id"]]})
        self.s.espera_parado(c["id"])
        a = self.execs_codex()[-1]
        self.assertEqual([x for x in a if x.startswith("--image")], [f"--image={img['caminho']}"])
        self.assertEqual(a[-1], "-")
        self.assertIn(txt["caminho"], self.prompts_codex()[-1])   # other files still go by path
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "and this one", "anexos": [img["id"]]})
        self.s.espera_parado(c["id"])
        self.assertEqual(self.execs_codex()[-1][-4:],
                         ["resume", f"--image={img['caminho']}", "019a0000-0000-7000-8000-00000000c0de", "-"])


    def ultimo_prompt_claude(self):
        for d in reversed(self.s.stdin_claude()):
            if d.get("type") == "user":
                c = d["message"]["content"]
                return c if isinstance(c, str) else "\n".join(b.get("text", "") for b in c)
        return ""

    def test_shell_com_exclamacao(self):
        pasta = self.s.home / "proj-shell"
        pasta.mkdir()
        (pasta / "a.txt").write_text("x")
        c = self.s.api("/api/chats", {"agente": "claude", "cwd": str(pasta)})
        n_args = len(self.s.args_claude())
        self.assertEqual(self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "!ls"}), {"ok": True, "chat": True})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "! echo out; echo err >&2; exit 3"})
        chat = self.s.api(f"/api/chats/{c['id']}")
        m1, m2 = chat["mensagens"]
        self.assertEqual((m1["texto"], m1["shell"]["codigo"], m1["shell"]["cwd"]), ("!ls", 0, str(pasta)))
        self.assertIn("a.txt", m1["shell"]["saida"])
        self.assertEqual(m2["shell"]["codigo"], 3)
        self.assertEqual(m2["shell"]["saida"].split(), ["out", "err"])
        self.assertEqual(chat["titulo"], "New chat")   # the first real message still names the chat
        self.assertEqual(len(self.s.args_claude()), n_args)   # no AI ran
        # the next message takes both results to the AI, once
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "what failed?"})
        self.s.espera_parado(c["id"])
        p = self.ultimo_prompt_claude()
        self.assertIn("$ ls\na.txt\n(exit code 0)", p)
        self.assertIn("(exit code 3)", p)
        self.assertTrue(p.endswith("[The user's new message]\nwhat failed?"))
        self.assertNotIn("shell_pend", self.s.api(f"/api/chats/{c['id']}"))
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "and now?"})
        self.s.espera_parado(c["id"])
        self.assertEqual(self.ultimo_prompt_claude(), "and now?")
        # !! and ! alone are messages, and a raw CLI command leaves the results for the message after it
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "!! not a command"})
        self.s.espera_parado(c["id"])
        self.assertEqual(self.ultimo_prompt_claude(), "!! not a command")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "!pwd"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/fakeskill"})
        self.s.espera_parado(c["id"])
        self.assertEqual(self.ultimo_prompt_claude(), "/fakeskill")
        self.assertTrue(self.s.api(f"/api/chats/{c['id']}").get("shell_pend"))
        # not while the AI is answering
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "slow one"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "!ls"}, esperado=400)
        self.s.espera_parado(c["id"])
        self.assertIn(f"$ pwd\n{pasta}\n(exit code 0)", self.ultimo_prompt_claude())
        # a stopped reply keeps the results for the next message
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "!echo kept"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "slow two"})
        time.sleep(0.4)
        self.s.api(f"/api/chats/{c['id']}/parar", {})
        chat = self.s.espera_parado(c["id"], 15)
        self.assertEqual([x["cmd"] for x in chat.get("shell_pend") or []], ["echo kept"])
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "after the stop"})
        self.s.espera_parado(c["id"])
        self.assertIn("$ echo kept\nkept\n(exit code 0)", self.ultimo_prompt_claude())
        self.assertNotIn("shell_pend", self.s.api(f"/api/chats/{c['id']}"))

    def test_editar_depois_de_um_comando_shell(self):
        c = self.novo_chat()
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "first"})
        chat = self.s.espera_parado(c["id"])
        u1 = chat["mensagens"][1]["uuid"]
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "!true"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "second"})
        self.s.espera_parado(c["id"])
        self.s.api(f"/api/chats/{c['id']}/reenviar", {"indice": 3, "texto": "second, edited"})
        chat = self.s.espera_parado(c["id"])
        args = self.s.args_claude()[-1]
        self.assertEqual(args[args.index("--resume-session-at") + 1], u1)
        self.assertEqual([m["texto"] for m in chat["mensagens"]][-2:], ["second, edited", "echo: second, edited"])

    # ---------------------------------------------------------------- MCP servers and Claude in Chrome
    def mcp_args(self):
        p = self.s.home / "mcp-args.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def espera_login(self, lid, quer, limite=15):
        fim = time.time() + limite
        while time.time() < fim:
            st = self.s.api(f"/api/mcp/login/{lid}")
            if st["estado"] in quer:
                return st
            time.sleep(0.1)
        self.fail(f"sign in stuck at {st}")

    def test_mcp_claude_notion_com_login_colado_do_celular(self):
        """The Notion preset is added with claude mcp add, signs in from a pseudo terminal (the CLI refuses
        otherwise), and the address the phone's browser could not open, pasted in the page, finishes it."""
        r = self.s.api("/api/mcp?conta=claude1&forcar=1")
        self.assertEqual([p["id"] for p in r["presets"]], ["notion"])
        gm = next(x for x in r["servidores"] if x["nome"] == "claude.ai Gmail")
        self.assertEqual((gm["origem"], gm["estado"], gm["remover"], gm["login"]), ("claude.ai", "login", False, False))
        self.s.api("/api/mcp", {"conta": "claude1", "acao": "adicionar", "nome": "notion",
                                "url": "https://mcp.notion.com/mcp"})
        self.assertEqual(self.mcp_args()[-1]["args"], ["add", "-s", "user", "-t", "http", "notion", "https://mcp.notion.com/mcp"])
        n = next(x for x in self.s.api("/api/mcp?conta=claude1")["servidores"] if x["nome"] == "notion")
        self.assertEqual((n["estado"], n["login"], n["remover"]), ("login", True, True))
        lg = self.s.api("/api/mcp", {"conta": "claude1", "acao": "entrar", "nome": "notion"})
        self.assertEqual(lg["estado"], "esperando")
        self.assertTrue(lg["url"].startswith("https://auth.example.invalid/authorize?"))
        self.assertNotIn("\x1b", lg["url"])
        self.assertEqual(self.mcp_args()[-1]["args"], ["login", "notion", "--no-browser"])
        self.assertEqual(self.mcp_args()[-1]["browser"], "true")   # never a browser opened on the PC by itself
        volta = urllib.parse.parse_qs(urllib.parse.urlparse(lg["url"]).query)["redirect_uri"][0]
        for ruim in ("https://evil.example/callback?code=good", volta + "?state=s1",
                     volta.replace("localhost", "evil.example") + "?code=good"):
            e = self.s.api(f"/api/mcp/login/{lg['id']}", {"endereco": ruim}, esperado=400)
            self.assertIn("paste the whole address", e["erro"])
        fim = self.s.api(f"/api/mcp/login/{lg['id']}", {"endereco": volta + "?code=good&state=s1"})
        self.assertEqual(fim["estado"], "ok")
        n = next(x for x in self.s.api("/api/mcp?conta=claude1")["servidores"] if x["nome"] == "notion")
        self.assertEqual(n["estado"], "ok")   # the list is read again after a sign in
        # a wrong code ends in an error the page can show
        self.s.api("/api/mcp", {"conta": "claude1", "acao": "sair", "nome": "notion"})
        lg = self.s.api("/api/mcp", {"conta": "claude1", "acao": "entrar", "nome": "notion"})
        volta = urllib.parse.parse_qs(urllib.parse.urlparse(lg["url"]).query)["redirect_uri"][0]
        fim = self.s.api(f"/api/mcp/login/{lg['id']}", {"endereco": volta + "?code=bad"})
        self.assertEqual(fim["estado"], "erro")
        self.assertIn("invalid code", fim["erro"])
        # a command server with its environment, then removed
        self.s.api("/api/mcp", {"conta": "claude1", "acao": "adicionar", "nome": "files", "comando": "uvx",
                                "args": ["fs-mcp", "--root", "/tmp"], "env": {"API_KEY": "x=1", "bad key": "no"}})
        self.assertEqual(self.mcp_args()[-1]["args"], ["add", "-s", "user", "files", "-e", "API_KEY=x=1", "--", "uvx",
                                                       "fs-mcp", "--root", "/tmp"])
        for nome in ("files", "notion"):
            self.s.api("/api/mcp", {"conta": "claude1", "acao": "remover", "nome": nome})
        self.assertEqual([x["nome"] for x in self.s.api("/api/mcp?conta=claude1")["servidores"]], ["claude.ai Gmail"])
        e = self.s.api("/api/mcp", {"conta": "claude1", "acao": "remover", "nome": "nope"}, esperado=400)
        self.assertIn("No MCP server found", e["erro"])
        for ruim in ({"nome": "a b", "url": "https://x.example"}, {"nome": "ok", "url": "ftp://x"}, {"nome": "ok"},
                     {"nome": "ok", "url": "http://x.example/mcp"}, {"nome": "-s", "url": "https://x.example"}):
            self.s.api("/api/mcp", {"conta": "claude1", "acao": "adicionar", **ruim}, esperado=400)
        for ruim in ("--help", "-s", "a\nb", 5):
            self.s.api("/api/mcp", {"conta": "claude1", "acao": "remover", "nome": ruim}, esperado=400)
        self.s.api("/api/mcp", {"conta": "claude1", "acao": "ligar", "nome": "x"}, esperado=400)   # agy only

    def test_mcp_codex_add_entra_sozinho_e_cancela(self):
        """codex mcp add signs in to an OAuth server by itself: the page gets that sign in, and on the PC the
        browser landing on the callback port ends it."""
        lg = self.s.api("/api/mcp", {"conta": "openai", "acao": "adicionar", "nome": "notion",
                                     "url": "https://mcp.notion.com/mcp"})
        self.assertEqual(lg["estado"], "esperando")
        self.assertEqual(self.mcp_args()[-1]["args"], ["add", "notion", "--url", "https://mcp.notion.com/mcp"])
        volta = urllib.parse.parse_qs(urllib.parse.urlparse(lg["url"]).query)["redirect_uri"][0]
        urllib.request.urlopen(volta.replace("localhost", "127.0.0.1") + "?code=good", timeout=10).read()
        self.espera_login(lg["id"], ("ok",))
        n = self.s.api("/api/mcp?conta=openai")["servidores"]
        self.assertEqual([(x["nome"], x["estado"], x["login"]) for x in n], [("notion", "ok", True)])
        lg = self.s.api("/api/mcp", {"conta": "openai", "acao": "entrar", "nome": "notion"})
        self.s.api(f"/api/mcp/login/{lg['id']}", {"cancelar": True})
        self.assertEqual(self.espera_login(lg["id"], ("erro",))["estado"], "erro")
        self.s.api("/api/mcp", {"conta": "openai", "acao": "adicionar", "nome": "notion2", "url": "https://x.example/mcp",
                                "cabecalhos": ["Authorization: Bearer t"]}, esperado=400)
        self.s.api("/api/mcp", {"conta": "openai", "acao": "remover", "nome": "notion"})
        self.assertEqual(self.s.api("/api/mcp?conta=openai")["servidores"], [])
        self.assertEqual(self.s.api("/api/mcp?conta=openai")["presets"][0]["id"], "notion")

    def test_mcp_antigravity_cabecalhos_e_ligar(self):
        self.assertEqual(self.s.api("/api/mcp?conta=google")["presets"], [])   # no OAuth in agy
        self.s.api("/api/mcp", {"conta": "google", "acao": "adicionar", "nome": "docs", "url": "https://docs.example/mcp",
                                "cabecalhos": ["Authorization: Bearer t", "no colon"]})
        self.assertEqual(self.mcp_args()[-1]["args"], ["add", "-H", "Authorization: Bearer t", "docs", "https://docs.example/mcp"])
        sv = self.s.api("/api/mcp?conta=google")["servidores"]
        self.assertEqual([(x["nome"], x["alvo"], x["ligado"], x["login"]) for x in sv],
                         [("docs", "https://docs.example/mcp", True, False)])
        self.s.api("/api/mcp", {"conta": "google", "acao": "desligar", "nome": "docs"})
        self.assertEqual(self.s.api("/api/mcp?conta=google")["servidores"][0]["estado"], "desligado")
        self.s.api("/api/mcp", {"conta": "google", "acao": "ligar", "nome": "docs"})
        self.assertTrue(self.s.api("/api/mcp?conta=google")["servidores"][0]["ligado"])
        self.s.api("/api/mcp", {"conta": "google", "acao": "entrar", "nome": "docs"}, esperado=400)
        self.s.api("/api/mcp", {"conta": "google", "acao": "remover", "nome": "docs"})
        self.assertEqual(self.s.api("/api/mcp?conta=google")["servidores"], [])

    def test_mcp_e_chrome_pelos_comandos(self):
        """/mcp and /chrome open the page's panel; /chrome on|off is the chat's switch, which puts --chrome
        in the Claude run like the terminal's /chrome."""
        nomes = lambda ag: [x["nome"] for x in self.s.api(f"/api/comandos?agente={ag}")]
        self.assertIn("chrome", nomes("claude"))
        self.assertNotIn("chrome", nomes("codex"))
        self.assertIn("mcp", nomes("agy"))
        c = self.novo_chat()
        u = f"/api/chats/{c['id']}"
        self.assertEqual(self.s.api(u + "/enviar", {"texto": "/mcp"})["abrir"], "mcp")
        self.assertEqual(self.s.api(u + "/enviar", {"texto": "/chrome"})["abrir"], "chrome")
        r = self.s.api(u + "/enviar", {"texto": "/chrome on"})
        self.assertTrue(r["aviso"].startswith("Chrome on"))
        self.assertTrue(self.s.api(u)["chrome"])
        self.s.api(u + "/enviar", {"texto": "hello"})
        self.s.espera_parado(c["id"])
        self.assertIn("--chrome", self.s.args_claude()[-1])
        self.s.api(u + "/enviar", {"texto": "/chrome off"})
        self.s.api(u + "/enviar", {"texto": "again"})
        self.s.espera_parado(c["id"])
        self.assertNotIn("--chrome", self.s.args_claude()[-1])
        self.assertEqual([m["texto"] for m in self.s.api(u)["mensagens"] if m["papel"] == "usuario"], ["hello", "again"])
        # the default in Settings is for chats made from then on: older chats keep what they had
        velho = self.novo_chat()
        try:
            self.s.api("/api/preferencias", {"chrome": True})
            self.s.api(f"/api/chats/{velho['id']}/enviar", {"texto": "old"})
            self.s.espera_parado(velho["id"])
            self.assertNotIn("--chrome", self.s.args_claude()[-1])
            d = self.novo_chat()
            self.assertTrue(d["chrome"])
            self.assertFalse(self.s.api("/api/chats", {"agente": "codex"}).get("chrome"))
            self.s.api(f"/api/chats/{d['id']}/enviar", {"texto": "hi"})
            self.s.espera_parado(d["id"])
            self.assertIn("--chrome", self.s.args_claude()[-1])
            self.s.api("/api/preferencias", {"chrome": False})
            self.assertTrue(self.s.api(f"/api/chats/{d['id']}/duplicar", {})["chrome"])   # same settings
            self.s.api(f"/api/chats/{d['id']}/config", {"chrome": False})
            self.s.api(f"/api/chats/{d['id']}/enviar", {"texto": "hi again"})
            self.s.espera_parado(d["id"])
            self.assertNotIn("--chrome", self.s.args_claude()[-1])
        finally:
            self.s.api("/api/preferencias", {"chrome": False})
        self.assertIn("chrome", self.s.api("/api/estado"))

    def test_chrome_perfis_e_extensao(self):
        base = self.s.home / ".config/google-chrome"
        try:
            (base / "Default/Extensions/fcoeoabgfenejglbffodgkkbkcdhcgfn").mkdir(parents=True)
            (base / "Profile 2").mkdir()
            (base / "Local State").write_text(json.dumps({"profile": {
                "info_cache": {"Default": {"name": "Work"}, "Profile 2": {"name": "Home"}},
                "last_active_profiles": ["Profile 2"]}}))
            # a stand-in browser first on PATH: the test never starts the real one
            nav = self.s.home / ".local/bin/google-chrome-stable"
            nav.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {self.s.home}/navegador.txt\n")
            nav.chmod(0o755)
            r = self.s.api("/api/chrome")
            g = next(n for n in r["navegadores"] if n["id"] == "chrome")
            self.assertEqual(g["perfis"], [{"id": "Default", "nome": "Work", "extensao": True, "aberto": False},
                                           {"id": "Profile 2", "nome": "Home", "extensao": False, "aberto": True}])
            self.assertFalse(g["host"])
            self.assertTrue(g["abre"])
            self.assertIn("chromewebstore.google.com", r["loja"])
            self.s.api("/api/chrome", {"abrir": "loja", "nav": "chrome", "perfil": "Profile 2"})
            txt = self.s.home / "navegador.txt"
            fim = time.time() + 5
            while not txt.exists() and time.time() < fim:
                time.sleep(0.05)
            time.sleep(0.1)
            self.assertEqual(txt.read_text().split("\n")[:2], ["--profile-directory=Profile 2", r["loja"]])
            if not any(shutil.which(x, path="/usr/bin:/bin") for x in ("brave", "brave-browser")):
                e = self.s.api("/api/chrome", {"abrir": "loja", "nav": "brave", "perfil": "Default"}, esperado=400)
                self.assertIn("not installed", e["erro"])
            for ruim in ({"abrir": "https://evil.example", "nav": "chrome", "perfil": "Default"},
                         {"abrir": "loja", "nav": "chrome", "perfil": "../../x"},
                         {"abrir": "loja", "nav": "netscape", "perfil": "Default"}):
                self.s.api("/api/chrome", ruim, esperado=400)
        finally:
            shutil.rmtree(base, ignore_errors=True)
            (self.s.home / ".local/bin/google-chrome-stable").unlink(missing_ok=True)


class TestShell(unittest.TestCase):
    """roda_shell straight from the server module: time out and long output."""

    def test_tempo_e_saida_longa(self):
        tmp = Path(tempfile.mkdtemp(prefix="agents-web-shell-"))
        try:
            codigo = textwrap.dedent("""
                import sys, json, time
                sys.path.insert(0, sys.argv[1])
                import server
                t = time.time()
                a = server.roda_shell("echo start; sleep 30; echo never", sys.argv[2], tempo=1)
                a["levou"] = time.time() - t
                b = server.roda_shell("head -c 3000000 /dev/zero | tr '\\\\0' x; echo; echo END", sys.argv[2])
                t = time.time()
                c = server.roda_shell("echo hi; sleep 4 &", sys.argv[2], tempo=20)
                c["levou"] = time.time() - t
                print(json.dumps({"a": a, "b_len": len(b["saida"]), "b_fim": b["saida"][-4:], "b_cod": b["codigo"],
                                  "b_meio": "bytes left out" in b["saida"], "c": c}))
            """)
            env = {"HOME": str(tmp), "PATH": "/usr/bin:/bin", "TZ": "UTC"}
            r = subprocess.run([sys.executable, "-c", codigo, str(SERVIDOR.parent), str(tmp)], env=env,
                               capture_output=True, text=True, timeout=60)
            out = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertIsNone(out["a"]["codigo"])
            self.assertEqual(out["a"]["tempo_max"], 1)
            self.assertEqual(out["a"]["saida"].strip(), "start")
            self.assertLess(out["a"]["levou"], 10)
            self.assertEqual((out["b_cod"], out["b_fim"], out["b_meio"]), (0, "END\n", True))
            self.assertLess(out["b_len"], 40000)
            # a program left in the background with the pipe open does not hold the answer
            self.assertEqual((out["c"]["codigo"], out["c"]["saida"].strip()), (0, "hi"))
            self.assertLess(out["c"]["levou"], 5)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestPartesHorario(unittest.TestCase):
    """Each stretch of a reply keeps the time it was written: emite marks a new part after a tool call or a
    20 s silence, ajusta_partes moves the marks onto the final (stripped) text at line starts."""

    def test_partes_e_ferramentas(self):
        tmp = Path(tempfile.mkdtemp(prefix="agents-web-partes-"))
        try:
            codigo = textwrap.dedent("""
                import sys, json, threading
                sys.path.insert(0, sys.argv[1])
                import server
                ex = object.__new__(server.Execucao)
                ex.msg = {"texto": "", "ferramentas": []}
                ex.ferr, ex.eventos, ex.cond = {}, [], threading.Condition()
                evs = []
                def texto(s, claude=False):
                    ev = {"t": "texto", "s": s}
                    if not claude:
                        ex.msg["texto"] += s
                    ex.emite(ev)
                    if claude:
                        if ex.msg["texto"] and not ex.msg["texto"].endswith("\\n"):
                            ex.msg["texto"] += "\\n\\n"
                        ex.msg["texto"] += s
                    evs.append(ev)
                texto("  Starting the work.", claude=True)
                texto(" more of the same line", claude=False)
                f = {"id": "t1", "nome": "Bash", "entrada": "{}", "saida": "", "erro": False, "fim": False}
                ex.ferr["t1"] = f
                ex.msg["ferramentas"].append(f)
                ex.emite({"t": "ferramenta", **f})
                texto("Done at night.", claude=True)
                ex._ult_texto -= 30
                texto(" still the same line after a pause")
                cru = ex.msg["texto"]
                final = cru.strip()
                print(json.dumps({"partes": server.ajusta_partes(ex.msg["partes"], cru, final), "final": final,
                                  "f_ts": f.get("ts"), "marcas": [bool(e.get("parte")) for e in evs],
                                  "vazio": server.ajusta_partes([], "", ""),
                                  "ruim": server.ajusta_partes([{"c": "x"}, {"c": 999, "ts": 5}], "ab", "ab"),
                                  "troca": server.ajusta_partes([{"c": 0, "ts": 1}, {"c": 7, "ts": 2}, {"c": 18, "ts": 3}],
                                                                "One.\\n\\n\\nTwo two.\\n\\nGone part", "One.\\n\\nTwo two.")}))
            """)
            env = {"HOME": str(tmp), "PATH": "/usr/bin:/bin", "TZ": "UTC"}
            r = subprocess.run([sys.executable, "-c", codigo, str(SERVIDOR.parent)], env=env,
                               capture_output=True, text=True, timeout=60)
            out = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertEqual(out["marcas"], [True, False, True, True])
            self.assertIsInstance(out["f_ts"], float)
            final, ps = out["final"], out["partes"]
            self.assertEqual(ps[0]["c"], 0)
            self.assertEqual(len(ps), 3)   # the page moves a mark that lands mid line to the next paragraph break
            self.assertTrue(final[ps[1]["c"]:].startswith("Done at night."))
            self.assertTrue(final[ps[2]["c"]:].startswith("still the same line"))
            self.assertEqual(out["vazio"], [])
            self.assertEqual(out["ruim"], [{"c": 0, "ts": 5.0}])
            # the CLI's final answer replaced the streamed text: parts follow their words, a vanished one goes
            self.assertEqual(out["troca"], [{"c": 0, "ts": 1.0}, {"c": 6, "ts": 2.0}])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestCotaAgy(unittest.TestCase):
    """cota_agy, straight from the server module: each group lists its 5-hour session first, named like Claude's."""

    def test_cinco_horas_primeiro(self):
        tmp = Path(tempfile.mkdtemp(prefix="agents-web-agy-"))
        try:
            codigo = textwrap.dedent("""
                import sys, json
                sys.path.insert(0, sys.argv[1])
                import server
                dados = {"/usage": {"description": "info", "groups": [
                    {"name": "Gemini Models", "description": "Models within this group: Gemini 4 Neon, Gemini 4 Carbon",
                     "buckets": [{"id": "w", "name": "Weekly Limit Remaining", "window": "weekly", "remaining_fraction": 0.84,
                                  "reset_time": "2026-12-13T04:43:35Z"},
                                 {"id": "5", "name": "Five Hour Limit Remaining", "window": "5h", "remaining_fraction": 0.5,
                                  "reset_time": "2026-12-09T04:21:57Z"}]},
                    {"name": "Claude and GPT models", "buckets": [
                        {"id": "x", "name": "Weekly Limit Remaining", "window": "weekly", "remaining_fraction": 1},
                        {"id": "y", "name": "Five Hour Limit Remaining", "window": "5h"}]}]},
                    "/credits": {"remaining_credits": 7}}
                server._agy_cmd = lambda conta, cmd: dados[cmd]
                print(json.dumps(server.cota_agy({"id": "google", "agente": "agy"})))
            """)
            env = {"HOME": str(tmp), "PATH": "/usr/bin:/bin", "TZ": "UTC"}
            r = subprocess.run([sys.executable, "-c", codigo, str(SERVIDOR.parent)], env=env, capture_output=True,
                               text=True, timeout=60)
            out = json.loads(r.stdout.strip().splitlines()[-1])
            g = out["grupos"]
            self.assertEqual([x["janela"] for x in g[0]["linhas"]], ["5h", "weekly"])
            self.assertEqual([x["nome"] for x in g[0]["linhas"]], ["5-hour session", "Weekly"])
            self.assertEqual([x["usado"] for x in g[0]["linhas"]], [50.0, 16.0])
            self.assertEqual(g[0]["desc"], "Models within this group: Gemini 4 Neon, Gemini 4 Carbon")
            self.assertEqual([(x["janela"], x["usado"]) for x in g[1]["linhas"]], [("5h", 0.0), ("weekly", 0.0)])
            self.assertEqual(out["creditos"], 7)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestCron(unittest.TestCase):
    """proximo_cron, read straight from the server module (imported in a throwaway HOME)."""

    def test_proximo_cron(self):
        tmp = Path(tempfile.mkdtemp(prefix="agents-web-cron-"))
        try:
            codigo = textwrap.dedent("""
                import sys, time, json
                from datetime import datetime
                sys.path.insert(0, sys.argv[1])
                import server
                base = datetime(2026, 11, 26, 10, 47, 30).timestamp()
                f = lambda e: datetime.fromtimestamp(server.proximo_cron(e, base)).strftime("%Y-%m-%d %H:%M %a")
                out = {e: f(e) for e in ["*/5 * * * *", "0 9 * * 1-5", "30 2 1 * *", "15 */2 * * *", "0 0 29 2 *", "0 8 * * 0"]}
                try:
                    server.proximo_cron("61 * * * *", base)
                except ValueError:
                    out["bad"] = "error"
                print(json.dumps(out))
            """)
            env = {"HOME": str(tmp), "PATH": "/usr/bin:/bin", "TZ": "UTC"}
            r = subprocess.run([sys.executable, "-c", codigo, str(SERVIDOR.parent)], env=env, capture_output=True,
                               text=True, timeout=60)
            out = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertEqual(out["*/5 * * * *"], "2026-11-26 10:50 Thu")
            self.assertEqual(out["0 9 * * 1-5"], "2026-11-27 09:00 Fri")
            self.assertEqual(out["30 2 1 * *"], "2026-12-01 02:30 Tue")
            self.assertEqual(out["15 */2 * * *"], "2026-11-26 12:15 Thu")
            self.assertEqual(out["0 0 29 2 *"], "2028-02-29 00:00 Tue")
            self.assertEqual(out["0 8 * * 0"], "2026-11-29 08:00 Sun")
            self.assertEqual(out["bad"], "error")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestOllama(unittest.TestCase):
    """Local Ollama integration: streaming, thinking, history, /clear, /effort, stop, usage and Call another AI."""

    @classmethod
    def setUpClass(cls):
        import http.server, socketserver, threading
        cls.requisicoes = []
        cls.catalogo = "ready"

        class FakeOllama(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                if self.path == "/api/version":
                    if cls.catalogo == "offline":
                        return self._json(503, {"error": "service offline"})
                    return self._json(200, {"version": "0.40.17"})
                if self.path == "/api/tags":
                    if cls.catalogo == "empty":
                        return self._json(200, {"models": []})
                    if cls.catalogo == "error":
                        return self._json(503, {"error": "model catalog unavailable"})
                    return self._json(200, {"models": [
                        {"name": "qwen3:8b", "model": "qwen3:8b", "size": 5225388164,
                         "details": {"parameter_size": "8.2B", "quantization_level": "Q4_K_M", "context_length": 40960},
                         "capabilities": ["completion", "tools", "thinking"]},
                        {"name": "gemma3:4b", "model": "gemma3:4b", "size": 3300000000,
                         "details": {"parameter_size": "4.3B", "quantization_level": "Q4_K_M", "context_length": 8192},
                         "capabilities": ["completion", "vision"]},
                    ]})
                if self.path == "/api/ps":
                    return self._json(200, {"models": [
                        {"name": "qwen3:8b", "size": 5600000000, "size_vram": 5600000000, "context_length": 8192}
                    ]})
                self._json(404, {"error": "not found"})

            def do_POST(self):
                if self.path != "/api/chat":
                    return self._json(404, {"error": "not found"})
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n).decode())
                cls.requisicoes.append(body)
                ultimo = (body.get("messages") or [{}])[-1].get("content", "")
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()

                def envia(obj):
                    self.wfile.write((json.dumps(obj) + "\n").encode())
                    self.wfile.flush()

                if "SLOW_STREAM" in ultimo:
                    for i in range(40):
                        try:
                            envia({"model": body["model"], "message": {"role": "assistant", "content": f"tick{i} "}, "done": False})
                            time.sleep(0.15)
                        except OSError:
                            return
                    envia({"model": body["model"], "message": {"role": "assistant", "content": ""}, "done": True,
                           "prompt_eval_count": 10, "eval_count": 40})
                    return

                if body.get("think") is not False:
                    envia({"model": body["model"], "message": {"role": "assistant", "content": "", "thinking": "step 1. "}, "done": False})
                    envia({"model": body["model"], "message": {"role": "assistant", "content": "", "thinking": "step 2."}, "done": False})
                envia({"model": body["model"], "message": {"role": "assistant", "content": "local: "}, "done": False})
                envia({"model": body["model"], "message": {"role": "assistant", "content": ultimo[:80]}, "done": False})
                envia({"model": body["model"], "message": {"role": "assistant", "content": ""}, "done": True,
                       "prompt_eval_count": 25, "prompt_eval_cached_count": 10, "eval_count": 12})

        class _Srv(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True

        cls.ollama_porta = porta_livre()
        cls.ollama_srv = _Srv(("127.0.0.1", cls.ollama_porta), FakeOllama)
        threading.Thread(target=cls.ollama_srv.serve_forever, daemon=True).start()
        cls.s = Servidor(env_extra={"OLLAMA_HOST": f"http://127.0.0.1:{cls.ollama_porta}"})

    @classmethod
    def tearDownClass(cls):
        cls.s.parar()
        cls.ollama_srv.shutdown()
        cls.ollama_srv.server_close()

    def test_ollama_modelos_status_e_uso(self):
        st = self.s.api("/api/contas/status?forcar=1")
        self.assertTrue(st["ollama"]["logado"])
        self.assertEqual(st["ollama"]["versao"], "0.40.17")
        ms = self.s.api("/api/modelos?agente=ollama&forcar=1")
        self.assertEqual(ms[0]["id"], "")
        self.assertEqual(ms[0]["modelo"], "qwen3:8b")
        self.assertEqual([m["id"] for m in ms[1:]], ["qwen3:8b", "gemma3:4b"])
        self.assertTrue(ms[1]["thinking"])
        uso = self.s.api("/api/uso?forcar=ollama")
        lim = uso["limites"]["ollama"]
        self.assertTrue(lim["local"])
        self.assertEqual(lim["carregados"][0]["gpu_pct"], 100)

    def test_uso_de_tokens_relido_so_quando_o_chat_muda(self):
        def hoje():
            uso = self.s.api("/api/uso?forcar=ollama")
            linhas = uso["tokens"]["ollama"]["janelas"]["today"]
            return next(({"n": x["n"], "entrada": x["entrada"]} for x in linhas if x["modelo"] == "qwen3:8b"),
                        {"n": 0, "entrada": 0})

        antes = hoje()
        # a title of its own: an automatic one would save the chat again at some point during the test
        c = self.s.api("/api/chats", {"agente": "ollama", "titulo": "Token cache"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "conta os tokens"})
        self.s.eventos(c["id"])
        depois = hoje()
        self.assertEqual(depois["n"], antes["n"] + 1)
        self.assertEqual(depois["entrada"], antes["entrada"] + 15)
        self.assertEqual(hoje(), depois)
        arq = self.s.home / ".local/share/agents-web/chats" / (c["id"] + ".json")
        if os.geteuid() != 0:
            # an unchanged file is not read again: with reading denied (same inode, time and size) it still counts
            arq.chmod(0)
            try:
                self.assertEqual(hoje(), depois)
            finally:
                arq.chmod(0o600)
        # a chat file changed on disk (another device, an edit) is read again
        chat = json.loads(arq.read_text())
        chat["mensagens"][-1]["uso"]["entrada"] += 1000
        arq.write_text(json.dumps(chat))
        self.assertEqual(hoje()["entrada"], depois["entrada"] + 1000)
        # a chat with no timestamps counts as today, a broken one is skipped, a deleted one drops out
        sem_data = {**chat, "id": "f0f0f0f0f0f0", "mensagens": [{**chat["mensagens"][-1], "ts": 0}]}
        sem_data.pop("criado", None)
        (arq.parent / "f0f0f0f0f0f0.json").write_text(json.dumps(sem_data))
        (arq.parent / "0e0e0e0e0e0e.json").write_text("{not json")
        self.assertEqual(hoje()["n"], depois["n"] + 1)
        (arq.parent / "f0f0f0f0f0f0.json").unlink()
        (arq.parent / "0e0e0e0e0e0e.json").unlink()
        self.s.api("/api/chats/apagar", {"ids": [c["id"]]})
        self.assertEqual(hoje(), antes)

    def test_ollama_status_distingue_servico_sem_modelos_e_falha_de_catalogo(self):
        url = "/api/contas/status?conta=ollama&forcar=1"
        try:
            status = self.s.api(url)
            self.assertEqual(list(status), ["ollama"])
            self.assertTrue(status["ollama"]["modelos"])
            type(self).catalogo = "offline"
            s = self.s.api(url)["ollama"]
            self.assertFalse(s["logado"])
            self.assertIn("not reachable", s["erro"])
            type(self).catalogo = "error"
            s = self.s.api(url)["ollama"]
            self.assertTrue(s["logado"])
            self.assertEqual(s["modelos"], [])
            self.assertIn("catalog", s["erro"])
            type(self).catalogo = "empty"
            s = self.s.api(url)["ollama"]
            self.assertTrue(s["logado"])
            self.assertEqual(s["modelos"], [])
            self.assertNotIn("erro", s)
        finally:
            type(self).catalogo = "ready"
            self.s.api(url)

    def test_ollama_chat_streaming_thinking_historico_clear_e_effort(self):
        self.requisicoes.clear()
        c = self.s.api("/api/chats", {"agente": "ollama"})
        self.assertEqual(c["conta"], "ollama")
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "ola qwen"})
        evs = self.s.eventos(c["id"])
        tipos = [e["t"] for e in evs]
        self.assertIn("pensando", tipos)
        self.assertIn("texto", tipos)
        self.assertIn("fim", tipos)
        chat = self.s.api(f"/api/chats/{c['id']}")
        m = chat["mensagens"][-1]
        self.assertEqual(m["modelo"], "qwen3:8b")
        self.assertEqual(m["pensamento"], "step 1. step 2.")
        self.assertEqual(m["texto"], "local: ola qwen")
        self.assertEqual(m["uso"]["entrada"], 15)
        self.assertEqual(m["uso"]["cache_l"], 10)
        self.assertEqual(m["uso"]["saida"], 12)
        # second turn includes prior conversation history
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/effort off"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "segunda pergunta"})
        self.s.eventos(c["id"])
        req2 = self.requisicoes[-1]
        self.assertIs(req2.get("think"), False)
        papeis = [x["role"] for x in req2["messages"]]
        self.assertEqual(papeis, ["system", "user", "assistant", "user"])
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertEqual(chat["mensagens"][-1]["pensamento"], "")
        # /clear starts fresh history
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "/clear"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "depois do clear"})
        self.s.eventos(c["id"])
        req3 = self.requisicoes[-1]
        self.assertEqual([x["role"] for x in req3["messages"]], ["system", "user"])

    def test_ollama_parar_e_convidar(self):
        c = self.s.api("/api/chats", {"agente": "ollama"})
        self.s.api(f"/api/chats/{c['id']}/enviar", {"texto": "SLOW_STREAM"})
        time.sleep(0.35)
        self.s.api(f"/api/chats/{c['id']}/parar", {})
        evs = self.s.eventos(c["id"], limite=10)
        self.assertEqual(evs[-1]["t"], "fim")
        chat = self.s.api(f"/api/chats/{c['id']}")
        self.assertIn("(stopped)", chat["mensagens"][-1]["erro"])
        # Call Ollama into a Claude chat
        cl = self.s.api("/api/chats", {"agente": "claude"})
        self.s.api(f"/api/chats/{cl['id']}/enviar", {"texto": "hello claude"})
        self.s.eventos(cl["id"])
        self.s.api(f"/api/chats/{cl['id']}/convidar", {"agente": "ollama", "conta": "ollama", "modo": "uma"})
        evs2 = self.s.eventos(cl["id"])
        self.assertEqual(evs2[-1]["t"], "fim")
        cl = self.s.api(f"/api/chats/{cl['id']}")
        self.assertEqual(cl["mensagens"][-1]["convidado"]["agente"], "ollama")
        self.assertTrue(cl["mensagens"][-1]["texto"].startswith("local: "))


if __name__ == "__main__":
    unittest.main()
