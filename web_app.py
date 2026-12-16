from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from audit_db import authenticate_user, fetch_recent_logs, init_db, record_audit_log
from detectors import run_detection
from format_comparator import compare_document_to_profile
from llm_fallback import resolve_uncaught_with_ollama
from ml_format_pipeline import score_document_with_ml
from parsers import parse_file

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DOC_CHECKER_DB_PATH", str(BASE_DIR / "app_logs.db")))
SESSION_SECRET = os.getenv("DOC_CHECKER_SESSION_SECRET", "local-offline-secret-change-in-env").encode("utf-8")
COOKIE_NAME = "doc_checker_session"

app = FastAPI(title="DocChecker Offline Web")


@app.on_event("startup")
def on_startup() -> None:
    init_db(DB_PATH)


def _sign_session(username: str) -> str:
    sig = hmac.new(SESSION_SECRET, username.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{username}:{sig}"


def _verify_session(cookie_val: str | None) -> str | None:
    if not cookie_val or ":" not in cookie_val:
        return None
    username, sig = cookie_val.rsplit(":", 1)
    expected = hmac.new(SESSION_SECRET, username.encode("utf-8"), hashlib.sha256).hexdigest()
    if hmac.compare_digest(sig, expected):
        return username
    return None


def _base_styles() -> str:
    return """
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Caveat:wght@600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
      :root {
        --bg: #fffaf5;
        --card: #ffffff;
        --ink: #1f2421;
        --muted: #5c6660;
        --accent: #e06d2b;
        --accent-soft: #fff0e5;
        --border: #f0dfd2;
      }
      * { box-sizing: border-box; }
      body {
        margin: 0;
        background: linear-gradient(180deg, #fff6ee 0%, var(--bg) 45%, #ffffff 100%);
        color: var(--ink);
        font-family: 'Plus Jakarta Sans', system-ui, -apple-system, sans-serif;
        min-height: 100vh;
      }
      .wrap { max-width: 1040px; margin: 0 auto; padding: 28px 20px 60px; }
      .brand-script {
        font-family: 'Caveat', cursive;
        font-size: 1.55rem;
        color: var(--accent);
        font-weight: 600;
        line-height: 1;
      }
      .topbar {
        display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
        gap: 12px; background: var(--card); border: 1px solid var(--border);
        border-radius: 16px; padding: 16px 22px; margin-bottom: 24px;
        box-shadow: 0 6px 24px rgba(224, 109, 43, 0.06);
      }
      .topbar h1 { margin: 2px 0 0; font-size: 1.35rem; }
      .pill {
        background: var(--accent-soft); color: #9c420e; border: 1px solid #fbd5bc;
        padding: 6px 12px; border-radius: 999px; font-size: 0.85rem; font-weight: 600;
      }
      .logout-link {
        color: var(--muted); text-decoration: none; font-weight: 600; font-size: 0.9rem;
        padding: 6px 12px; border-radius: 10px; border: 1px solid var(--border); background: #fff;
      }
      .logout-link:hover { color: var(--ink); border-color: var(--accent); }
      .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 20px; }
      .card {
        background: var(--card); border: 1px solid var(--border); border-radius: 16px;
        padding: 20px 22px; box-shadow: 0 6px 24px rgba(31, 36, 33, 0.04);
      }
      .card h2 { margin: 0 0 6px; font-size: 1.1rem; }
      .card p.sub { margin: 0 0 16px; color: var(--muted); font-size: 0.9rem; }
      label { display: block; font-size: 0.85rem; font-weight: 600; margin-bottom: 6px; color: var(--ink); }
      input[type="text"], input[type="password"], input[type="file"], textarea {
        width: 100%; padding: 10px 12px; border-radius: 10px; border: 1px solid #e3cfc0;
        background: #fffdfb; font-family: inherit; font-size: 0.92rem; margin-bottom: 12px;
      }
      textarea { min-height: 92px; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 0.83rem; }
      .check-row { display: flex; align-items: center; gap: 8px; margin-bottom: 14px; font-size: 0.9rem; color: var(--muted); }
      .check-row input { width: auto; margin: 0; }
      button {
        background: var(--accent); color: #fff; border: none; border-radius: 10px;
        padding: 10px 18px; font-weight: 600; font-size: 0.92rem; cursor: pointer;
      }
      button:hover { background: #c85c1e; }
      .result-box {
        margin-top: 16px; padding: 14px; border-radius: 12px;
        background: #fffaf5; border: 1px dashed #eab999; display: none;
      }
      .result-box.visible { display: block; }
      pre {
        margin: 8px 0 0; padding: 12px; border-radius: 10px;
        background: #faf5f0; border: 1px solid var(--border);
        overflow: auto; font-size: 0.82rem; max-height: 300px;
      }
      .login-card { max-width: 410px; margin: 70px auto; }
      .log-item {
        padding: 10px 12px; border-radius: 10px; background: #fffdfb;
        border: 1px solid var(--border); margin-bottom: 8px; font-size: 0.86rem;
      }
      .log-meta { display: flex; justify-content: space-between; gap: 8px; font-weight: 600; }
      .log-sub { color: var(--muted); font-size: 0.8rem; margin-top: 3px; }
    </style>
    """


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> Any:
    user = _verify_session(request.cookies.get(COOKIE_NAME))
    if not user:
        return f"""
        <!doctype html>
        <html><head><meta charset="utf-8"><title>DocChecker Login</title>{_base_styles()}</head>
        <body>
          <div class="wrap">
            <div class="card login-card">
              <div class="brand-script">Offline Workspace</div>
              <h2 style="margin-top:4px;">DocChecker Sign In</h2>
              <p class="sub">Sign in with your local credentials to inspect documents, compare formats, and view audit logs.</p>
              <form method="post" action="/login">
                <label for="username">Username</label>
                <input id="username" name="username" type="text" required autocomplete="username">
                <label for="password">Password</label>
                <input id="password" name="password" type="password" required autocomplete="current-password">
                <button type="submit" style="width:100%;">Sign In</button>
              </form>
            </div>
          </div>
        </body></html>
        """

    logs = fetch_recent_logs(DB_PATH, limit=25)
    log_cards = []
    for row in logs:
        action_txt = html.escape(str(row.get("action", "")))
        target_txt = html.escape(str(row.get("target_name") or "-"))
        status_txt = html.escape(str(row.get("status", "")))
        user_txt = html.escape(str(row.get("username", "")))
        details_txt = html.escape(str(row.get("details") or ""))
        created_txt = html.escape(str(row.get("created_at", "")))
        ml_flag = "ML: Yes" if row.get("ml_used") else "ML: Fallback"
        llm_flag = "LLM: Yes" if row.get("llm_fallback_used") else "LLM: No"
        log_cards.append(
            f"""
            <div class="log-item">
              <div class="log-meta">
                <span>{action_txt} · <span style="color:#9c420e;">{target_txt}</span></span>
                <span>{status_txt}</span>
              </div>
              <div class="log-sub">{user_txt} · {ml_flag} · {llm_flag} · {created_txt}</div>
              <div class="log-sub">{details_txt}</div>
            </div>
            """
        )
    logs_html = "\n".join(log_cards) if log_cards else '<p class="sub">No audit entries recorded yet.</p>'

    return f"""
    <!doctype html>
    <html><head><meta charset="utf-8"><title>DocChecker Offline Workspace</title>{_base_styles()}</head>
    <body>
      <div class="wrap">
        <div class="topbar">
          <div>
            <div class="brand-script">DRDO / Air-Gapped Ready</div>
            <h1>DocChecker Offline Workspace</h1>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <span class="pill">{html.escape(user)}</span>
            <a class="logout-link" href="/logout">Logout</a>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <h2>1. Document Check + ML / LLM Fallback</h2>
            <p class="sub">Runs deterministic detectors, ML/heuristic scoring, and optional Ollama fallback on 127.0.0.1:11434.</p>
            <form id="checkForm" enctype="multipart/form-data">
              <label for="checkFile">Select Document</label>
              <input id="checkFile" name="file" type="file" required>
              <div class="check-row">
                <input id="useLlm" name="use_llm_fallback" type="checkbox" value="true" checked>
                <label for="useLlm" style="margin:0;font-weight:500;">Use Ollama LLM fallback if needed</label>
              </div>
              <button type="submit">Run Check</button>
            </form>
            <div id="checkResultBox" class="result-box">
              <strong>Check Result</strong>
              <pre id="checkResultPre"></pre>
            </div>
          </div>

          <div class="card">
            <h2>2. Format Profile Comparison</h2>
            <p class="sub">Compare a target file against a reference format profile for style, layout, and section diffs.</p>
            <form id="compareForm" enctype="multipart/form-data">
              <label for="compareFile">Target Document</label>
              <input id="compareFile" name="file" type="file" required>
              <label for="profileJson">Reference Profile (JSON)</label>
              <textarea id="profileJson" name="profile_json">{{"name": "standard_spec", "extension": ".txt", "headings": ["Overview", "Requirements"], "columns": []}}</textarea>
              <button type="submit">Compare Format</button>
            </form>
            <div id="compareResultBox" class="result-box">
              <strong>Format Diff Report</strong>
              <pre id="compareResultPre"></pre>
            </div>
          </div>
        </div>

        <div class="card" style="margin-top:20px;">
          <h2>3. Recent Audit Logs (SQLite · app_logs.db)</h2>
          <p class="sub">Tracks logins, document checks, format comparisons, and ML/LLM fallback usage.</p>
          {logs_html}
        </div>
      </div>

      <script>
        async function wireForm(formId, url, boxId, preId) {{
          const form = document.getElementById(formId);
          const box = document.getElementById(boxId);
          const pre = document.getElementById(preId);
          form.addEventListener("submit", async (e) => {{
            e.preventDefault();
            pre.textContent = "Running...";
            box.classList.add("visible");
            const fd = new FormData(form);
            const res = await fetch(url, {{ method: "POST", body: fd }});
            const data = await res.json();
            pre.textContent = JSON.stringify(data, null, 2);
          }});
        }}
        wireForm("checkForm", "/api/check", "checkResultBox", "checkResultPre");
        wireForm("compareForm", "/api/compare", "compareResultBox", "compareResultPre");
      </script>
    </body></html>
    """


@app.post("/login")
def login(username: str = Form(...), password: str = Form(...)) -> Any:
    user = authenticate_user(DB_PATH, username, password)
    if not user:
        record_audit_log(DB_PATH, username, "login", "failed", details="Invalid credentials")
        return HTMLResponse("<h3>Invalid credentials</h3><a href='/'>Try again</a>", status_code=401)
    record_audit_log(DB_PATH, user["username"], "login", "success", details="Authenticated")
    resp = RedirectResponse(url="/", status_code=303)
    resp.set_cookie(COOKIE_NAME, _sign_session(user["username"]), httponly=True, samesite="lax")
    return resp


@app.get("/logout")
def logout(request: Request) -> Any:
    user = _verify_session(request.cookies.get(COOKIE_NAME)) or "anonymous"
    record_audit_log(DB_PATH, user, "logout", "success")
    resp = RedirectResponse(url="/", status_code=303)
    resp.delete_cookie(COOKIE_NAME)
    return resp


@app.post("/api/check")
async def api_check(
    request: Request,
    file: UploadFile = File(...),
    use_llm_fallback: bool = Form(default=False),
) -> Any:
    user = _verify_session(request.cookies.get(COOKIE_NAME))
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    suffix = Path(file.filename or "upload.txt").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        blocks = parse_file(tmp_path)
        findings = run_detection(blocks)
        ml_result = score_document_with_ml(tmp_path, None)

        llm_result: dict[str, Any] | None = None
        if use_llm_fallback and len(findings) == 0:
            sample_text = "\n".join(getattr(b, "text", str(b)) for b in blocks[:10])
            llm_result = resolve_uncaught_with_ollama(
                snippet=sample_text,
                context_label=f"file={file.filename}",
                existing_findings_count=len(findings),
            )

        llm_used = bool(llm_result and llm_result.get("llm_fallback_used"))
        ml_used = bool(ml_result.get("ml_used"))
        record_audit_log(
            DB_PATH,
            username=user,
            action="check_doc",
            status="completed",
            target_name=file.filename,
            llm_fallback_used=llm_used,
            ml_used=ml_used,
            details=f"findings={len(findings)}",
        )
        return {
            "filename": file.filename,
            "findings_count": len(findings),
            "ml_result": ml_result,
            "llm_fallback": llm_result,
        }
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


@app.post("/api/compare")
async def api_compare(
    request: Request,
    file: UploadFile = File(...),
    profile_json: str = Form(default="{}"),
) -> Any:
    user = _verify_session(request.cookies.get(COOKIE_NAME))
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    profile = json.loads(profile_json) if profile_json.strip() else {"name": "default"}
    suffix = Path(file.filename or "upload.txt").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = Path(tmp.name)

    try:
        diff_report = compare_document_to_profile(tmp_path, profile)
        record_audit_log(
            DB_PATH,
            username=user,
            action="compare_format",
            status="completed",
            target_name=file.filename,
            details=f"has_differences={diff_report.get('has_differences')}",
        )
        return diff_report
    finally:
        if tmp_path.exists():
            tmp_path.unlink()