#!/usr/bin/env python3
# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later

"""End to end check of a Team with the real CLIs: Claude leads, Codex and Antigravity do the tasks it gives them
in a small Python project, then Claude checks the work. Not part of the unit tests (it spends a little usage of
one Claude, one Codex and one Antigravity account, with their cheapest models), so run it by hand:

    python3 tests/e2e_equipe.py [claude account] [codex account] [antigravity account]

Account ids are the ones in ~/.config/agents-web/config.json (default: the first account of each AI).
It starts a separate Agents Web on a free port with its own temporary data, so your chats are not touched,
works in a temporary folder, and deletes the chat with the sessions it made at the end.
"""
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
HOME = Path.home()
CFG_REAL = Path(os.environ.get("AGENTS_WEB_CONFIG_DIR") or HOME / ".config/agents-web") / "config.json"
RES = []
MODELOS = {"claude": ("haiku", "low"), "codex": (os.environ.get("E2E_CODEX_MODEL", "gpt-6.2-sol"), "low"),
           "agy": (os.environ.get("E2E_AGY_MODEL", "gemini-4-neon-low"), "")}


def check(nome, ok, extra=""):
    RES.append((nome, bool(ok)))
    print(("  PASS " if ok else "  FAIL ") + nome + (f"  ({str(extra)[:120]})" if extra else ""), flush=True)


class Instancia:
    def __init__(self, contas):
        self.tmp = Path(tempfile.mkdtemp(prefix="agents-web-e2e-team-"))
        self.proj = self.tmp / "calc"
        self.proj.mkdir()
        (self.proj / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        (self.tmp / "cfg").mkdir()
        (self.tmp / "run").mkdir(mode=0o700)
        cfg = {"contas": contas,
               "padrao": {"cwd": str(self.proj), "perm_claude": "bypassPermissions", "perm_agy": "skip",
                          "perm_codex": "full", "titulos": False, "dica": False, "memoria_unica": False,
                          "atualizar": "nao"}}
        f = self.tmp / "cfg/config.json"
        f.write_text(json.dumps(cfg))
        f.chmod(0o600)
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.porta = s.getsockname()[1]
        s.close()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_CONFIG_DIR"))}
        env.update(AGENTS_WEB_PORT=str(self.porta), AGENTS_WEB_CONFIG_DIR=str(self.tmp / "cfg"),
                   AGENTS_WEB_DATA_DIR=str(self.tmp / "data"), XDG_RUNTIME_DIR=str(self.tmp / "run"),
                   AGENTS_WEB_RELEASES_API=(self.tmp / "no-release.json").as_uri(),
                   PATH=f"{HOME}/.local/bin:{env.get('PATH', '/usr/bin')}")
        self.log = open(self.tmp / "server.log", "w")
        self.proc = subprocess.Popen([sys.executable, "-I", "-u", str(RAIZ / "src/server.py")], env=env,
                                     cwd=str(self.tmp), stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                if self.pedir("GET", "/saude")[0] == 200:
                    break
            except OSError:
                time.sleep(0.1)
        self.token = json.loads(f.read_text())["token"]

    def pedir(self, metodo, caminho, corpo=None, cab=None):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=60)
        c.request(metodo, caminho, json.dumps(corpo) if corpo is not None else None,
                  {"Content-Type": "application/json", **(cab or {})})
        r = c.getresponse()
        return r.status, r.read()

    def api(self, caminho, corpo=None):
        st, b = self.pedir("POST" if corpo is not None else "GET", caminho, corpo, {"X-Token": self.token})
        if st != 200:
            raise RuntimeError(f"{caminho} answered {st}: {b[:300]!r}")
        return json.loads(b)

    def espera_time(self, cid, limite=900):
        """Until nothing runs for a few seconds in a row (the team chains one reply after another)."""
        fim, quieto = time.time() + limite, 0
        while time.time() < fim:
            c = self.api(f"/api/chats/{cid}")
            quieto = 0 if c["rodando"] else quieto + 1
            if quieto >= 6:
                return c
            time.sleep(0.5)
        raise RuntimeError("the team never finished")

    def parar(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()


def main():
    cfg = json.loads(CFG_REAL.read_text())
    pedidas = sys.argv[1:4]
    escolhe = lambda ag, i: next((c for c in cfg["contas"] if c["id"] == pedidas[i]), None) if len(pedidas) > i \
        else next((c for c in cfg["contas"] if c["agente"] == ag), None)
    lider, cx, ag = escolhe("claude", 0), escolhe("codex", 1), escolhe("agy", 2)
    if not (lider and cx and ag):
        sys.exit("needs a Claude, a Codex and an Antigravity account in Agents Web")
    print(f"leader {lider['id']}, members {cx['id']} (Codex) and {ag['id']} (Antigravity)")
    s = Instancia([{**c} for c in (lider, cx, ag)])
    cid, sid_codex = None, ""
    try:
        c = s.api("/api/chats", {"agente": "claude", "conta": lider["id"], "modelo": MODELOS["claude"][0],
                                 "effort": MODELOS["claude"][1], "cwd": str(s.proj)})
        cid = c["id"]
        chat = s.api(f"/api/chats/{cid}/equipe", {
            "modo": "lider", "rodadas": 2, "acesso_total": True,
            "membros": [{"agente": "codex", "conta": cx["id"], "modelo": MODELOS["codex"][0], "effort": MODELOS["codex"][1]},
                        {"agente": "agy", "conta": ag["id"], "modelo": MODELOS["agy"][0]}]})
        check("team made", chat["equipe"]["ativa"] and [m["agente"] for m in chat["equipe"]["membros"]] == ["codex", "agy"])
        pedido = ("This folder has calc.py with add(a, b). Split this between your team, do not do it yourself: "
                  "Codex adds sub(a, b) and mul(a, b) to calc.py, Antigravity writes test_calc.py with unittest tests "
                  "for add, sub and mul. When they are done, run python3 -m unittest in the folder and tell me the "
                  "result in one line.")
        t0 = time.time()
        s.api(f"/api/chats/{cid}/enviar", {"texto": pedido})
        time.sleep(1)
        chat = s.espera_time(cid)
        print(f"  the team took {time.time() - t0:.0f} s")
        sid_codex = chat["equipe"]["membros"][0].get("sessao") or ""
        ms = chat["mensagens"]
        for m in ms:
            quem = (m.get("convidado") or {}).get("nome") or ("You" if m["papel"] == "usuario" else "Claude")
            print(f"   - {quem} [{m.get('equipe', '')}] {(m.get('texto') or '')[:110]!r}"
                  + (f" ERROR {m['erro'][:100]}" if m.get("erro") else "")
                  + (f" tasks: {[t['nome'] for t in m['tarefas']]}" if m.get("tarefas") else ""), flush=True)
        lid = ms[1] if len(ms) > 1 else {}
        nomes = {t["nome"] for t in lid.get("tarefas") or [] if t["m"] >= 0}
        check("the leader handed out tasks to both", nomes == {"Codex", "Antigravity"}, nomes)
        check("no marker left in the leader's text", "<<task" not in (lid.get("texto") or ""))
        feitos = [m for m in ms if m.get("equipe") == "membro"]
        check("Codex did its task", any(m["convidado"]["agente"] == "codex" and not m.get("erro") for m in feitos))
        check("Antigravity did its task", any(m["convidado"]["agente"] == "agy" and not m.get("erro") for m in feitos))
        check("the leader checked the work", any(m.get("equipe") == "revisao" and not m.get("erro") for m in ms))
        check("the turn ended", "turno" not in chat["equipe"])
        codigo = (s.proj / "calc.py").read_text()
        check("calc.py has sub and mul", "def sub" in codigo and "def mul" in codigo)
        check("test_calc.py exists", (s.proj / "test_calc.py").exists())
        r = subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=s.proj, capture_output=True, text=True,
                           timeout=60)
        check("the tests pass", r.returncode == 0 and "OK" in r.stderr, r.stderr.strip().splitlines()[-1:] or "")
    finally:
        try:
            if cid:
                s.api(f"/api/chats/{cid}/apagar", {})
        except Exception as e:
            print("  could not delete the test chat:", e)
        s.parar()
        nome = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(s.proj))
        alvo = (Path(lider["dir"]) if lider.get("dir") else HOME / ".claude") / "projects" / nome
        if alvo.is_dir():
            shutil.rmtree(alvo)
        # Agents Web leaves Codex sessions alone when a chat is deleted: remove the one this test made
        if re.fullmatch(r"[0-9a-f-]{36}", sid_codex):
            casa = Path(cx["dir"]) if cx.get("dir") else HOME / ".codex"
            for f in (casa / "sessions").glob(f"**/rollout-*{sid_codex}.jsonl"):
                f.unlink()
        shutil.rmtree(s.tmp, ignore_errors=True)
    falhas = [n for n, ok in RES if not ok]
    print(f"\n{len(RES) - len(falhas)}/{len(RES)} passed" + (": FAILED " + ", ".join(falhas) if falhas else ""))
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
