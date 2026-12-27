/* Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE. */
/* SPDX-License-Identifier: GPL-3.0-or-later */
/* AgentsWeb.exe: tray icon for Agents Web on Windows 10 and 11.
 * Starts the server with the Python that ships next to it, inside a job object: quitting the tray (or the tray
 * dying in any way) stops the server and every agent it started. Same menu and colors as the Linux tray.
 * Build: x86_64-w64-mingw32-gcc -O2 -municode -mwindows -o AgentsWeb.exe agents-web-tray.c res.o \
 *        -lws2_32 -lshell32 -luser32 -lgdi32 -ladvapi32 -lole32 -loleaut32 -luuid
 * Options: --open opens the page once the service answers (a second launch only opens the page),
 *          --quit stops a running tray and waits for it, --version prints the version,
 *          --replace stops a running tray and takes its place, --admin marks the copy started through UAC.
 * Administrator: on an administrator account the tray asks Windows for the full token (the UAC prompt) every time
 * it starts, so the server and every agent it starts (Claude, Codex, Antigravity) inherit it. "Run as
 * administrator" in the menu turns that off (HKCU\Software\AgentsWeb RunAsAdmin = 0), and so does the environment
 * variable AGENTS_WEB_ADMIN=0. If the prompt is refused it runs with normal rights and says so.
 * https://github.com/Kxinha/AgentsWeb (GPL-3.0-or-later) */
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <shellapi.h>
#include <objbase.h>
#include <shlobj.h>
#include <exdisp.h>
#include <shldisp.h>
#include <servprov.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#define CLASSE L"AgentsWebTray"
#define WM_BANDEJA (WM_APP + 1)
#define RUN_KEY L"Software\\Microsoft\\Windows\\CurrentVersion\\Run"
#define RUN_VALOR L"Agents Web"
#define CHAVE L"Software\\AgentsWeb"
#define MUTEX L"Local\\AgentsWebTray"

enum { INICIANDO, OK, PARADO };
enum { M_ABRIR = 1, M_CEL, M_REINICIA, M_AUTO, M_ADMIN, M_SAIR };

static int PORTA = 47830;
static HWND jan;
static HANDLE job, filho;
static DWORD pid_filho;
static NOTIFYICONDATAW nid;
static UINT msg_barra;
static HICON icone;
static int estado = -1, tarefas, saindo, reinicios, abrir_ao_subir, reiniciando;
static int admin; /* 2 = full administrator token, 1 = administrator account that UAC can elevate, 0 = neither */
static int admin_fixo; /* the full token without UAC (UAC off, built-in Administrator): it cannot be turned off */
static ULONGLONG janela;
static wchar_t base[MAX_PATH], pythonw[MAX_PATH], script[MAX_PATH], arqlog[MAX_PATH], exe[MAX_PATH],
    dados[MAX_PATH], motivo[160];

/* ------------------------------------------------------------ icon (matches data/agents-web.svg, same as Linux) */
#define T 32

static double sdf_rrect(double x, double y, double cx, double cy, double hx, double hy, double r) {
    double dx = fabs(x - cx) - (hx - r), dy = fabs(y - cy) - (hy - r);
    return hypot(fmax(dx, 0.0), fmax(dy, 0.0)) + fmin(fmax(dx, dy), 0.0) - r;
}

static double seg_d2(double px, double py, double ax, double ay, double bx, double by) {
    double vx = bx - ax, vy = by - ay;
    double t = ((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy);
    t = fmin(1.0, fmax(0.0, t));
    double dx = px - (ax + t * vx), dy = py - (ay + t * vy);
    return dx * dx + dy * dy;
}

static HICON desenha(void) {
    int badge = 0;
    double br = 0, bg = 0, bb = 0, dim = 1.0;
    if (estado == OK && tarefas) { badge = 1; br = 0x6f; bg = 0xdb; bb = 0x7f; }
    else if (estado == INICIANDO) { badge = 1; br = 0xe8; bg = 0xc6; bb = 0x6a; }
    else if (estado != OK) { badge = 1; br = 0xff; bg = 0x55; bb = 0x55; dim = 0.55; }

    BITMAPV5HEADER bi = {0};
    bi.bV5Size = sizeof bi; bi.bV5Width = T; bi.bV5Height = -T; bi.bV5Planes = 1; bi.bV5BitCount = 32;
    bi.bV5Compression = BI_BITFIELDS;
    bi.bV5RedMask = 0x00FF0000; bi.bV5GreenMask = 0x0000FF00; bi.bV5BlueMask = 0x000000FF; bi.bV5AlphaMask = 0xFF000000;
    HDC dc = GetDC(NULL);
    unsigned char *p = NULL;
    HBITMAP cor = CreateDIBSection(dc, (BITMAPINFO *)&bi, DIB_RGB_COLORS, (void **)&p, NULL, 0);
    ReleaseDC(NULL, dc);
    if (!cor) return NULL;
    const int ss = 4;
    const double inv = 1.0 / (ss * ss), esc = 64.0 / T, r2 = 1.6 * 1.6;
    for (int y = 0; y < T; y++)
        for (int x = 0; x < T; x++) {
            double sr = 0, sg = 0, sb = 0, sa = 0;
            for (int sy = 0; sy < ss; sy++) {
                double v = (y + (sy + 0.5) / ss) * esc;
                for (int sx = 0; sx < ss; sx++) {
                    double u = (x + (sx + 0.5) / ss) * esc;
                    if (badge) {
                        double bd = hypot(u - 51.0, v - 51.0);
                        if (bd <= 7.8) { sr += br; sg += bg; sb += bb; sa += 1.0; continue; }
                        if (bd <= 11.0) { sr += 20.0; sg += 22.0; sb += 28.0; sa += 1.0; continue; }
                    }
                    if (sdf_rrect(u, v, 32.0, 32.0, 30.0, 30.0, 14.0) > 0.0) continue;
                    double cr, cg, cb;
                    int bolha = sdf_rrect(u, v, 32.0, 31.0, 22.0, 14.0, 5.0) <= 0.0
                        || (u >= 21.0 && v >= 45.0 && 7.0 * (u - 21.0) + 9.0 * (v - 45.0) <= 63.0);
                    if (bolha) {
                        int glifo = seg_d2(u, v, 20.0, 27.0, 26.0, 31.0) <= r2
                            || seg_d2(u, v, 26.0, 31.0, 20.0, 35.0) <= r2
                            || seg_d2(u, v, 30.0, 36.0, 42.0, 36.0) <= r2;
                        if (glifo) { cr = 255.0; cg = 255.0; cb = 255.0; }
                        else { cr = 20.0; cg = 22.0; cb = 28.0; }
                    } else {
                        double t = fmin(1.0, fmax(0.0, ((u - 2.0) + (v - 2.0)) / 120.0));
                        cr = 217.0 * (1.0 - t) + 107.0 * t;
                        cg = 119.0 * (1.0 - t) + 108.0 * t;
                        cb =  87.0 * (1.0 - t) + 255.0 * t;
                    }
                    if (dim < 1.0) {
                        double lum = 0.299 * cr + 0.587 * cg + 0.114 * cb;
                        cr = cr * 0.35 + lum * 0.65 * dim;
                        cg = cg * 0.35 + lum * 0.65 * dim;
                        cb = cb * 0.35 + lum * 0.65 * dim;
                    }
                    sr += cr; sg += cg; sb += cb; sa += 1.0;
                }
            }
            unsigned char *q = p + (y * T + x) * 4; /* BGRA, premultiplied */
            if (sa > 0.0) {
                q[0] = (unsigned char)(sb * inv + 0.5);
                q[1] = (unsigned char)(sg * inv + 0.5);
                q[2] = (unsigned char)(sr * inv + 0.5);
                q[3] = (unsigned char)(sa * inv * 255.0 + 0.5);
            } else {
                q[0] = q[1] = q[2] = q[3] = 0;
            }
        }
    HBITMAP masc = CreateBitmap(T, T, 1, 1, NULL);
    ICONINFO ii = {TRUE, 0, 0, masc, cor};
    HICON h = CreateIconIndirect(&ii);
    DeleteObject(cor); DeleteObject(masc);
    return h;
}

static void texto_estado(wchar_t *buf, size_t n) {
    const wchar_t *adm = admin == 2 ? L" as administrator" : admin == 1 ? L" without administrator" : L"";
    if (estado == OK && tarefas)
        _snwprintf(buf, n, L"Agents Web: running%ls, %d active task%ls", adm, tarefas, tarefas == 1 ? L"" : L"s");
    else if (estado == OK) _snwprintf(buf, n, L"Agents Web: running%ls", adm);
    else if (estado == INICIANDO) _snwprintf(buf, n, L"Agents Web: starting");
    else _snwprintf(buf, n, L"Agents Web: STOPPED%ls%ls", motivo[0] ? L", " : L"", motivo);
    buf[n - 1] = 0;
}

static void muda(int novo, int ntar) {
    if (novo == estado && ntar == tarefas) return;
    estado = novo; tarefas = ntar;
    HICON velho = icone;
    icone = desenha();
    nid.hIcon = icone;
    texto_estado(nid.szTip, sizeof nid.szTip / sizeof nid.szTip[0]);
    Shell_NotifyIconW(NIM_MODIFY, &nid);
    if (velho) DestroyIcon(velho);
}

/* ------------------------------------------------------------ administrator (UAC) */
static int nivel_admin(void) {
    BYTE sid[SECURITY_MAX_SID_SIZE];
    DWORD tam = sizeof sid;
    BOOL membro = FALSE;
    /* the Administrators group counts only in a full (elevated) token: in the filtered one it is deny only */
    int cheio = CreateWellKnownSid(WinBuiltinAdministratorsSid, NULL, sid, &tam)
        && CheckTokenMembership(NULL, sid, &membro) && membro;
    HANDLE t;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &t)) return cheio ? 2 : 0;
    TOKEN_ELEVATION_TYPE tipo = TokenElevationTypeDefault;
    DWORD n;
    int lido = GetTokenInformation(t, TokenElevationType, &tipo, sizeof tipo, &n);
    if (cheio) {
        /* Default = no split token: an administrator in it (UAC off) has the full token whatever this tray does */
        admin_fixo = lido && tipo == TokenElevationTypeDefault;
        CloseHandle(t);
        return 2;
    }
    /* Limited = the filtered half of an administrator: UAC elevates the same user, with the same profile and
     * folders. A standard user would need another account's password, and everything would move to its profile */
    int nivel = lido && tipo == TokenElevationTypeLimited;
    CloseHandle(t);
    return nivel;
}

static int quer_admin(void) {
    wchar_t v[8];
    if (GetEnvironmentVariableW(L"AGENTS_WEB_ADMIN", v, 8) && v[0] == L'0') return 0;
    DWORD d = 1, t = sizeof d;
    if (RegGetValueW(HKEY_CURRENT_USER, CHAVE, L"RunAsAdmin", RRF_RT_REG_DWORD, NULL, &d, &t) != ERROR_SUCCESS) return 1;
    return d != 0;
}

static void grava_admin(DWORD d) {
    RegSetKeyValueW(HKEY_CURRENT_USER, CHAVE, L"RunAsAdmin", REG_DWORD, &d, sizeof d);
}

/* The copy started through UAC or Explorer gets a fresh environment, not this one: AGENTS_WEB_* settings (port,
 * folders, release address) go along on its command line as --env=NAME=VALUE */
static wchar_t *com_env(const wchar_t *args) {
    static wchar_t linha[8192];
    _snwprintf(linha, 8192, L"%ls", args);
    linha[8191] = 0;
    wchar_t *bloco = GetEnvironmentStringsW();
    if (!bloco) return linha;
    for (wchar_t *v = bloco; *v; v += wcslen(v) + 1) {
        size_t usado = wcslen(linha), tam = wcslen(v);
        if (_wcsnicmp(v, L"AGENTS_WEB_", 11) || !_wcsnicmp(v, L"AGENTS_WEB_TRAY=", 16) || wcschr(v, L'"')
            || usado + tam + 12 >= 8192)
            continue;
        _snwprintf(linha + usado, 8192 - usado, L" \"--env=%ls\"", v);
        linha[8191] = 0;
    }
    FreeEnvironmentStringsW(bloco);
    return linha;
}

/* this exe again, with the administrator token: Windows shows the UAC prompt. 0 = refused or failed */
static int roda_como_admin(const wchar_t *args) {
    args = com_env(args);
    SHELLEXECUTEINFOW se = {0};
    se.cbSize = sizeof se;
    se.fMask = SEE_MASK_NOASYNC;
    se.lpVerb = L"runas";
    se.lpFile = exe;
    se.lpParameters = args;
    se.nShow = SW_SHOWNORMAL;
    return ShellExecuteExW(&se);
}

/* An elevated process passes its token to everything it starts, the browser too. Explorer runs with the normal
 * one, so ask it to start the program (the desktop's IShellDispatch2::ShellExecute). 0 = Explorer did not answer */
static int roda_pelo_explorer(const wchar_t *arq, const wchar_t *args) {
    int ok = 0;
    IShellWindows *sw = NULL;
    IDispatch *d = NULL, *dv = NULL, *da = NULL;
    IServiceProvider *sp = NULL;
    IShellBrowser *sb = NULL;
    IShellView *sv = NULL;
    IShellFolderViewDual *fv = NULL;
    IShellDispatch2 *sd = NULL;
    VARIANT loc, raiz, va, vd, vo, vs;
    VariantInit(&loc); VariantInit(&raiz); VariantInit(&va); VariantInit(&vd); VariantInit(&vo); VariantInit(&vs);
    loc.vt = VT_I4; loc.lVal = CSIDL_DESKTOP;
    LONG h = 0;
    if (FAILED(CoCreateInstance(&CLSID_ShellWindows, NULL, CLSCTX_LOCAL_SERVER, &IID_IShellWindows, (void **)&sw))) goto fim;
    if (IShellWindows_FindWindowSW(sw, &loc, &raiz, SWC_DESKTOP, &h, SWFO_NEEDDISPATCH, &d) != S_OK || !d) goto fim;
    if (FAILED(IDispatch_QueryInterface(d, &IID_IServiceProvider, (void **)&sp))) goto fim;
    if (FAILED(IServiceProvider_QueryService(sp, &SID_STopLevelBrowser, &IID_IShellBrowser, (void **)&sb))) goto fim;
    if (FAILED(IShellBrowser_QueryActiveShellView(sb, &sv))) goto fim;
    if (FAILED(IShellView_GetItemObject(sv, SVGIO_BACKGROUND, &IID_IDispatch, (void **)&dv))) goto fim;
    if (FAILED(IDispatch_QueryInterface(dv, &IID_IShellFolderViewDual, (void **)&fv))) goto fim;
    if (FAILED(IShellFolderViewDual_get_Application(fv, &da)) || !da) goto fim;
    if (FAILED(IDispatch_QueryInterface(da, &IID_IShellDispatch2, (void **)&sd))) goto fim;
    BSTR b = SysAllocString(arq);
    if (args) { va.vt = VT_BSTR; va.bstrVal = SysAllocString(args); }
    vs.vt = VT_I4; vs.lVal = SW_SHOWNORMAL;
    ok = b && SUCCEEDED(IShellDispatch2_ShellExecute(sd, b, va, vd, vo, vs));
    SysFreeString(b);
    VariantClear(&va);
fim:
    if (sd) IShellDispatch2_Release(sd);
    if (da) IDispatch_Release(da);
    if (fv) IShellFolderViewDual_Release(fv);
    if (dv) IDispatch_Release(dv);
    if (sv) IShellView_Release(sv);
    if (sb) IShellBrowser_Release(sb);
    if (sp) IServiceProvider_Release(sp);
    if (d) IDispatch_Release(d);
    if (sw) IShellWindows_Release(sw);
    return ok;
}

static void aviso(const wchar_t *titulo, const wchar_t *texto) {
    nid.uFlags |= NIF_INFO;
    wcsncpy(nid.szInfoTitle, titulo, sizeof nid.szInfoTitle / sizeof nid.szInfoTitle[0] - 1);
    wcsncpy(nid.szInfo, texto, sizeof nid.szInfo / sizeof nid.szInfo[0] - 1);
    nid.dwInfoFlags = NIIF_WARNING;
    Shell_NotifyIconW(NIM_MODIFY, &nid);
    nid.uFlags &= ~NIF_INFO; /* or every icon change would show it again */
}

static void abre(const wchar_t *sufixo) {
    wchar_t url[128];
    _snwprintf(url, 128, L"http://127.0.0.1:%d/%ls", PORTA, sufixo);
    url[127] = 0;
    /* the browser must not run as administrator */
    if (admin == 2 && roda_pelo_explorer(url, NULL)) return;
    ShellExecuteW(NULL, L"open", url, NULL, NULL, SW_SHOWNORMAL);
}

/* ------------------------------------------------------------ the server */
static void inicia(void) {
    wchar_t velho[MAX_PATH + 4];
    _snwprintf(velho, MAX_PATH + 4, L"%ls.1", arqlog);
    velho[MAX_PATH + 3] = 0;
    MoveFileExW(arqlog, velho, MOVEFILE_REPLACE_EXISTING); /* keep the log of the previous run (a crash) */
    SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE};
    HANDLE log = CreateFileW(arqlog, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, CREATE_ALWAYS,
                             FILE_ATTRIBUTE_NORMAL, NULL);
    HANDLE nada = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, NULL);
    STARTUPINFOW si = {0};
    si.cb = sizeof si;
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = nada; si.hStdOutput = log; si.hStdError = log;
    PROCESS_INFORMATION pi;
    wchar_t cmd[3 * MAX_PATH];
    _snwprintf(cmd, 3 * MAX_PATH, L"\"%ls\" -X utf8 -u \"%ls\"", pythonw, script);
    cmd[3 * MAX_PATH - 1] = 0;
    wchar_t casa[MAX_PATH];
    if (!GetEnvironmentVariableW(L"USERPROFILE", casa, MAX_PATH)) wcscpy(casa, base);
    BOOL ok = CreateProcessW(pythonw, cmd, NULL, NULL, TRUE, CREATE_SUSPENDED | CREATE_NO_WINDOW, NULL, casa, &si, &pi);
    if (log != INVALID_HANDLE_VALUE) CloseHandle(log);
    if (nada != INVALID_HANDLE_VALUE) CloseHandle(nada);
    if (!ok) {
        _snwprintf(motivo, 160, L"could not start Python (error %lu)", GetLastError());
        muda(PARADO, 0);
        return;
    }
    AssignProcessToJobObject(job, pi.hProcess);
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    filho = pi.hProcess;
    pid_filho = pi.dwProcessId;
    motivo[0] = 0;
    estado = -1;
    muda(INICIANDO, 0);
}

static void mata_servico(void) {
    if (!filho) return;
    /* the server and the agents it started are all in the job */
    TerminateJobObject(job, 1);
    WaitForSingleObject(filho, 5000);
    CloseHandle(filho);
    filho = NULL;
}

static void reinicia(void) {
    reiniciando = 1; mata_servico(); reiniciando = 0;
    reinicios = 0; inicia();
}

static void sair(void);

/* the server downloaded an installer and exited with code 75: run it from here, outside the job, then quit
 * (the installer starts the new tray when it is done) */
static int roda_instalador(void) {
    wchar_t arq[MAX_PATH + 32], caminho[MAX_PATH], cmd[MAX_PATH + 32];
    char buf[MAX_PATH * 3];
    _snwprintf(arq, MAX_PATH + 32, L"%ls\\updates\\setup.txt", dados);
    arq[MAX_PATH + 31] = 0;
    HANDLE f = CreateFileW(arq, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return 0;
    DWORD n = 0;
    BOOL lido = ReadFile(f, buf, sizeof buf - 1, &n, NULL);
    CloseHandle(f);
    DeleteFileW(arq);
    if (!lido || !n) return 0;
    buf[n] = 0;
    if (!MultiByteToWideChar(CP_UTF8, 0, buf, -1, caminho, MAX_PATH)) return 0;
    size_t t = wcslen(caminho);
    if (t < 5 || _wcsicmp(caminho + t - 4, L".exe")) return 0;
    _snwprintf(cmd, MAX_PATH + 32, L"\"%ls\" /S /UPDATE", caminho);
    cmd[MAX_PATH + 31] = 0;
    STARTUPINFOW si = {0};
    si.cb = sizeof si;
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(caminho, cmd, NULL, NULL, FALSE, CREATE_BREAKAWAY_FROM_JOB, NULL, NULL, &si, &pi)
        && !CreateProcessW(caminho, cmd, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi))
        return 0;
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 1;
}

static void vigia_filho(void) {
    if (!filho || WaitForSingleObject(filho, 0) != WAIT_OBJECT_0) return;
    DWORD codigo = 0;
    GetExitCodeProcess(filho, &codigo);
    CloseHandle(filho);
    filho = NULL;
    if (codigo == 75 && !saindo && roda_instalador()) { sair(); return; }
    _snwprintf(motivo, 160, L"exited with code %lu (see server.log)", codigo);
    muda(PARADO, 0);
    if (saindo || reiniciando) return;
    ULONGLONG agora = GetTickCount64();
    if (agora - janela > 60000) { janela = agora; reinicios = 0; }
    if (++reinicios <= 3) inicia(); /* retry 3 times per minute, then stay red */
}

/* ------------------------------------------------------------ health */
static void checa(void) {
    if (!filho) return;
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return;
    DWORD tempo = 1500;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char *)&tempo, sizeof tempo);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (const char *)&tempo, sizeof tempo);
    struct sockaddr_in a = {0};
    a.sin_family = AF_INET; a.sin_port = htons((u_short)PORTA); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    char buf[2048]; int n = 0, ok = 0, ntar = 0;
    if (connect(s, (struct sockaddr *)&a, sizeof a) == 0) {
        const char *req = "GET /saude HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n";
        if (send(s, req, (int)strlen(req), 0) > 0) {
            int r;
            while (n < (int)sizeof buf - 1 && (r = recv(s, buf + n, sizeof buf - 1 - n, 0)) > 0) n += r;
            buf[n] = 0;
            char *corpo = strstr(buf, "\r\n\r\n");
            if (strstr(buf, " 200 ") && corpo && sscanf(corpo + 4, "ok %d", &ntar) == 1) ok = 1;
        }
    }
    closesocket(s);
    if (ok) {
        muda(OK, ntar);
        if (abrir_ao_subir) { abrir_ao_subir = 0; abre(L""); }
    } else if (estado == OK) muda(INICIANDO, 0);
}

/* ------------------------------------------------------------ start on login */
static int no_login(void) {
    HKEY k;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, RUN_KEY, 0, KEY_READ, &k) != ERROR_SUCCESS) return 0;
    int tem = RegQueryValueExW(k, RUN_VALOR, NULL, NULL, NULL, NULL) == ERROR_SUCCESS;
    RegCloseKey(k);
    return tem;
}

static void alterna_login(void) {
    HKEY k;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, RUN_KEY, 0, NULL, 0, KEY_WRITE, NULL, &k, NULL) != ERROR_SUCCESS) return;
    if (no_login()) RegDeleteValueW(k, RUN_VALOR);
    else {
        wchar_t v[MAX_PATH + 3];
        _snwprintf(v, MAX_PATH + 3, L"\"%ls\"", exe);
        v[MAX_PATH + 2] = 0;
        RegSetValueExW(k, RUN_VALOR, 0, REG_SZ, (const BYTE *)v, (DWORD)((wcslen(v) + 1) * sizeof(wchar_t)));
    }
    RegCloseKey(k);
}

/* ------------------------------------------------------------ window, icon and menu */
static void adiciona_icone(void) {
    Shell_NotifyIconW(NIM_ADD, &nid);
    nid.uVersion = NOTIFYICON_VERSION_4;
    Shell_NotifyIconW(NIM_SETVERSION, &nid);
}

static void sair(void) {
    saindo = 1;
    KillTimer(jan, 1);
    mata_servico();
    Shell_NotifyIconW(NIM_DELETE, &nid);
    PostQuitMessage(0);
}

/* a new copy of the tray, with or without the administrator token, takes this one's place (--replace). Agents
 * running now are stopped, like Restart service */
static void alterna_admin(void) {
    if (tarefas && MessageBoxW(jan, L"Agents are working right now. Restarting Agents Web stops them. Continue?",
                               L"Agents Web", MB_YESNO | MB_ICONQUESTION) != IDYES)
        return;
    if (admin == 2) {
        grava_admin(0);
        if (!roda_pelo_explorer(exe, com_env(L"--replace")))
            aviso(L"Agents Web", L"Administrator turned off. It takes effect the next time Agents Web starts.");
        return;
    }
    grava_admin(1);
    if (!roda_como_admin(L"--admin --replace"))
        aviso(L"Agents Web", L"Windows did not give administrator rights. The AIs still run with normal rights.");
}

static void menu(void) {
    HMENU m = CreatePopupMenu();
    wchar_t st[128];
    texto_estado(st, 128);
    AppendMenuW(m, MF_STRING | MF_GRAYED, 0, st);
    AppendMenuW(m, MF_SEPARATOR, 0, NULL);
    AppendMenuW(m, MF_STRING, M_ABRIR, L"Open Agents");
    AppendMenuW(m, MF_STRING | (estado == OK ? 0 : MF_GRAYED), M_CEL, L"Pair phone (QR code)");
    AppendMenuW(m, MF_STRING, M_REINICIA, L"Restart service");
    AppendMenuW(m, MF_SEPARATOR, 0, NULL);
    AppendMenuW(m, MF_STRING | (no_login() ? MF_CHECKED : 0), M_AUTO, L"Start on login");
    if (admin_fixo)
        AppendMenuW(m, MF_STRING | MF_CHECKED | MF_GRAYED, 0, L"Run as administrator (always: Windows UAC is off)");
    else if (admin)
        AppendMenuW(m, MF_STRING | (admin == 2 ? MF_CHECKED : 0), M_ADMIN, L"Run as administrator (the AIs get it too)");
    else
        AppendMenuW(m, MF_STRING | MF_GRAYED, 0, L"Run as administrator (needs an administrator account)");
    AppendMenuW(m, MF_SEPARATOR, 0, NULL);
    AppendMenuW(m, MF_STRING, M_SAIR, L"Quit (stops service and agents)");
    SetMenuDefaultItem(m, M_ABRIR, FALSE);
    POINT pt;
    GetCursorPos(&pt);
    SetForegroundWindow(jan);
    int id = TrackPopupMenu(m, TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_NONOTIFY, pt.x, pt.y, 0, jan, NULL);
    PostMessageW(jan, WM_NULL, 0, 0);
    DestroyMenu(m);
    switch (id) {
    case M_ABRIR: abre(L""); break;
    case M_CEL: abre(L"#celular"); break;
    case M_REINICIA: reinicia(); break;
    case M_AUTO: alterna_login(); break;
    case M_ADMIN: alterna_admin(); break;
    case M_SAIR: sair(); break;
    }
}

static LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (m == msg_barra && msg_barra) { adiciona_icone(); return 0; } /* Explorer restarted */
    switch (m) {
    case WM_BANDEJA:
        switch (LOWORD(l)) {
        case NIN_SELECT: case NIN_KEYSELECT: case WM_LBUTTONUP: abre(L""); break;
        case WM_CONTEXTMENU: case WM_RBUTTONUP: menu(); break;
        }
        return 0;
    case WM_TIMER:
        vigia_filho();
        checa();
        return 0;
    case WM_CLOSE: case WM_ENDSESSION:
        sair();
        return 0;
    }
    return DefWindowProcW(h, m, w, l);
}

static int para_outro(void) {
    HWND outro = FindWindowW(CLASSE, NULL);
    if (!outro) return 0;
    DWORD pid = 0;
    GetWindowThreadProcessId(outro, &pid);
    HANDLE p = OpenProcess(SYNCHRONIZE, FALSE, pid);
    PostMessageW(outro, WM_CLOSE, 0, 0); /* an elevated tray accepts it (ChangeWindowMessageFilterEx) */
    if (p) { WaitForSingleObject(p, 15000); CloseHandle(p); }
    else /* a normal process cannot wait on an elevated one: wait for its window */
        for (int i = 0; i < 150 && IsWindow(outro); i++) Sleep(100);
    return 1;
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE ant, PWSTR linha, int mostra) {
    (void)ant; (void)mostra;
    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    int sair_outro = 0, trocar = 0, via_uac = 0, recusou = 0;
    for (int i = 1; i < argc; i++) {
        if (!wcscmp(argv[i], L"--open")) abrir_ao_subir = 1;
        else if (!wcscmp(argv[i], L"--quit")) sair_outro = 1;
        else if (!wcscmp(argv[i], L"--replace")) trocar = 1;
        else if (!wcscmp(argv[i], L"--admin")) via_uac = 1;
        else if (!wcsncmp(argv[i], L"--env=AGENTS_WEB_", 17)) {
            wchar_t *igual = wcschr(argv[i] + 6, L'=');
            if (igual) { *igual = 0; SetEnvironmentVariableW(argv[i] + 6, igual + 1); }
        }
        else if (!wcscmp(argv[i], L"--version")) {
            if (AttachConsole(ATTACH_PARENT_PROCESS)) { DWORD e; WriteConsoleA(GetStdHandle(STD_OUTPUT_HANDLE), "agents-web-tray 3\n", 18, &e, NULL); }
            return 0;
        }
    }
    (void)linha;
    wchar_t pe[16];
    if (GetEnvironmentVariableW(L"AGENTS_WEB_PORT", pe, 16)) {
        int v = _wtoi(pe);
        if (v > 0 && v < 65536) PORTA = v;
    }

    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    admin = nivel_admin();
    GetModuleFileNameW(NULL, exe, MAX_PATH);
    /* a normal process cannot open the mutex of an elevated tray: access denied also means "running" */
    HANDLE mutex = CreateMutexW(NULL, TRUE, MUTEX);
    DWORD erro = GetLastError();
    if (erro == ERROR_ALREADY_EXISTS || (!mutex && erro == ERROR_ACCESS_DENIED)) {
        if (sair_outro) { para_outro(); return 0; }
        if (!trocar) { abre(L""); return 0; }
        para_outro();
        if (mutex) CloseHandle(mutex);
        mutex = NULL;
        for (int i = 0; i < 600 && !mutex; i++) { /* the tray that asked for UAC exits right after it */
            mutex = CreateMutexW(NULL, TRUE, MUTEX);
            if (mutex && GetLastError() == ERROR_ALREADY_EXISTS) { CloseHandle(mutex); mutex = NULL; }
            if (!mutex) Sleep(100);
        }
        if (!mutex) return 0;
    }
    if (sair_outro) return 0;
    if (admin == 1 && !via_uac && quer_admin()) {
        /* the UAC prompt. The elevated copy takes over (--replace) once this one exits */
        if (roda_como_admin(abrir_ao_subir ? L"--admin --replace --open" : L"--admin --replace")) return 0;
        recusou = 1;
    }

    wcscpy(base, exe);
    wchar_t *barra = wcsrchr(base, L'\\');
    if (barra) *barra = 0;
    _snwprintf(pythonw, MAX_PATH, L"%ls\\python\\pythonw.exe", base);
    _snwprintf(script, MAX_PATH, L"%ls\\app\\server.py", base);
    wchar_t local[MAX_PATH];
    if (!GetEnvironmentVariableW(L"LOCALAPPDATA", local, MAX_PATH)) wcscpy(local, base);
    _snwprintf(dados, MAX_PATH, L"%ls\\agents-web", local);
    CreateDirectoryW(dados, NULL);
    _snwprintf(arqlog, MAX_PATH, L"%ls\\server.log", dados);

    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
    job = CreateJobObjectW(NULL, NULL);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION lim = {0};
    /* the updater leaves the job (CREATE_BREAKAWAY_FROM_JOB) so it can stop this tray and start the new one */
    lim.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_BREAKAWAY_OK;
    SetInformationJobObject(job, JobObjectExtendedLimitInformation, &lim, sizeof lim);

    WNDCLASSW wc = {0};
    wc.lpfnWndProc = proc; wc.hInstance = inst; wc.lpszClassName = CLASSE;
    RegisterClassW(&wc);
    jan = CreateWindowW(CLASSE, L"Agents Web", 0, 0, 0, 0, 0, NULL, NULL, inst, NULL);
    msg_barra = RegisterWindowMessageW(L"TaskbarCreated");
    /* Explorer and a normal "--quit" (the installer) talk to an elevated tray only through these */
    ChangeWindowMessageFilterEx(jan, msg_barra, MSGFLT_ALLOW, NULL);
    ChangeWindowMessageFilterEx(jan, WM_BANDEJA, MSGFLT_ALLOW, NULL);
    ChangeWindowMessageFilterEx(jan, WM_CLOSE, MSGFLT_ALLOW, NULL);

    nid.cbSize = sizeof nid;
    nid.hWnd = jan;
    nid.uID = 1;
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP;
    nid.uCallbackMessage = WM_BANDEJA;
    estado = INICIANDO;
    icone = desenha();
    nid.hIcon = icone;
    texto_estado(nid.szTip, sizeof nid.szTip / sizeof nid.szTip[0]);
    adiciona_icone();
    if (recusou)
        aviso(L"Agents Web without administrator",
              L"The AIs cannot do administrator tasks. Right click this icon and pick Run as administrator.");

    SetEnvironmentVariableW(L"AGENTS_WEB_TRAY", L"2"); /* the server hands updates to the tray (see roda_instalador) */
    inicia();
    SetTimer(jan, 1, 2000, NULL);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    if (!saindo) { mata_servico(); Shell_NotifyIconW(NIM_DELETE, &nid); }
    CloseHandle(job);
    ReleaseMutex(mutex);
    LocalFree(argv);
    CoUninitialize();
    return 0;
}
