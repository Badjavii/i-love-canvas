"""
Canvas M7 Downloader
--------------------
Small local app that lists Canvas courses (M7 - UCAB) and downloads
every file of a course in parallel, preserving the folder structure.

Usage:
    pip install -r requirements.txt
    python app.py
    Open http://localhost:5000 in your browser
"""

import os
import re
import time
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from flask import Flask, request, jsonify, render_template

app = Flask(__name__)

DOWNLOAD_ROOT = os.path.join(os.getcwd(), "downloads")
MAX_WORKERS = 6          # concurrent download threads
REQUEST_TIMEOUT = 30

# In-memory state for each download job (local session only)
jobs = {}
jobs_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Helpers to talk to the Canvas API
# ---------------------------------------------------------------------------

def normalize_base_url(base_url: str) -> str:
    base_url = base_url.strip().rstrip("/")
    if not base_url.startswith("http"):
        base_url = "https://" + base_url
    return base_url


def canvas_get(base_url: str, token: str, path: str, params=None):
    """Simple GET (no pagination) against a Canvas endpoint."""
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(f"{base_url}{path}", headers=headers, params=params, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def canvas_get_all(base_url: str, token: str, path: str, params=None):
    """GET a Canvas endpoint, following pagination via the Link header."""
    headers = {"Authorization": f"Bearer {token}"}
    url = f"{base_url}{path}"
    results = []
    params = dict(params or {})
    params.setdefault("per_page", 100)

    while url:
        resp = requests.get(url, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list):
            results.extend(data)
        else:
            results.append(data)

        # Pagination via Link header
        url = None
        params = None  # already baked into the next link
        link_header = resp.headers.get("Link", "")
        for part in link_header.split(","):
            part = part.strip()
            if 'rel="next"' in part:
                url = part.split(";")[0].strip().strip("<>")
                break

    return results


def get_files_via_modules(base_url: str, token: str, course_id, job_id=None):
    """
    Fallback for when /courses/:id/files returns 401 (happens when the
    instructor hides the course's "Files" tab). We look up files referenced
    inside Modules and query each one by its individual ID, which is usually
    still allowed even when the bulk listing endpoint is not.
    """
    modules = canvas_get_all(
        base_url, token, f"/api/v1/courses/{course_id}/modules",
        params={"include[]": "items"}
    )

    file_ids = set()
    for m in modules:
        for item in m.get("items", []) or []:
            if item.get("type") == "File" and item.get("content_id"):
                file_ids.add(item["content_id"])

    if job_id:
        add_log(job_id, f"Found {len(file_ids)} files referenced in modules.")

    files = []
    for fid in file_ids:
        try:
            f = canvas_get(base_url, token, f"/api/v1/courses/{course_id}/files/{fid}")
            files.append(f)
        except requests.exceptions.RequestException as e:
            if job_id:
                add_log(job_id, f"✗ Could not read metadata for file {fid}: {e}")
    return files


def sanitize_path_component(name: str) -> str:
    name = name.strip()
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    return name or "unnamed"


def build_folder_paths(folders: list) -> dict:
    """Maps folder_id -> relative local path, based on Canvas's full_name."""
    paths = {}
    for f in folders:
        full_name = f.get("full_name", "") or ""
        # full_name looks like "course files/Subfolder/Other"
        parts = full_name.split("/")
        # drop the generic first segment "course files"
        if parts and parts[0].lower() in ("course files", "archivos del curso"):
            parts = parts[1:]
        clean_parts = [sanitize_path_component(p) for p in parts if p.strip()]
        paths[f["id"]] = os.path.join(*clean_parts) if clean_parts else ""
    return paths


# ---------------------------------------------------------------------------
# API routes consumed by the frontend
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/courses", methods=["POST"])
def api_courses():
    data = request.get_json(force=True)
    base_url = normalize_base_url(data.get("base_url", ""))
    token = data.get("token", "").strip()

    try:
        courses = canvas_get_all(
            base_url, token, "/api/v1/courses",
            params={"enrollment_state": "active", "include[]": "term"}
        )
    except requests.exceptions.HTTPError as e:
        return jsonify({"error": f"Canvas error: {e}"}), 400
    except requests.exceptions.RequestException as e:
        return jsonify({"error": f"Could not connect to {base_url}: {e}"}), 400

    result = [
        {
            "id": c["id"],
            "name": c.get("name") or c.get("course_code") or f"Course {c['id']}",
            "course_code": c.get("course_code", ""),
        }
        for c in courses if "id" in c and c.get("name")
    ]
    result.sort(key=lambda c: c["name"].lower())
    return jsonify({"courses": result})


@app.route("/api/start_download", methods=["POST"])
def api_start_download():
    data = request.get_json(force=True)
    base_url = normalize_base_url(data.get("base_url", ""))
    token = data.get("token", "").strip()
    course_id = data.get("course_id")
    course_name = sanitize_path_component(data.get("course_name", f"course_{course_id}"))

    if not token or not course_id:
        return jsonify({"error": "Missing token or course_id"}), 400

    job_id = str(uuid.uuid4())
    with jobs_lock:
        jobs[job_id] = {
            "status": "starting",
            "total": 0,
            "done": 0,
            "failed": 0,
            "skipped": 0,
            "current_files": {},   # file_id -> name currently in progress
            "log": [],
            "error": None,
        }

    thread = threading.Thread(
        target=run_download_job,
        args=(job_id, base_url, token, course_id, course_name),
        daemon=True,
    )
    thread.start()

    return jsonify({"job_id": job_id})


@app.route("/api/progress/<job_id>")
def api_progress(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return jsonify({"error": "job not found"}), 404
        # shallow copy to avoid concurrency issues while serializing
        snapshot = dict(job)
        snapshot["current_files"] = list(job["current_files"].values())
        snapshot["log"] = job["log"][-50:]  # last 50 lines
    return jsonify(snapshot)


# ---------------------------------------------------------------------------
# Download logic
# ---------------------------------------------------------------------------

def add_log(job_id, message):
    with jobs_lock:
        jobs[job_id]["log"].append(message)


def download_one_file(base_url, token, job_id, dest_dir, file_meta):
    file_id = file_meta["id"]
    display_name = file_meta.get("display_name") or file_meta.get("filename") or f"file_{file_id}"
    safe_name = sanitize_path_component(display_name)
    dest_path = os.path.join(dest_dir, safe_name)
    expected_size = file_meta.get("size", 0)

    with jobs_lock:
        jobs[job_id]["current_files"][file_id] = safe_name

    try:
        # Skip if it already exists with the same size (allows resuming)
        if os.path.exists(dest_path) and expected_size and os.path.getsize(dest_path) == expected_size:
            with jobs_lock:
                jobs[job_id]["skipped"] += 1
                jobs[job_id]["done"] += 1
                jobs[job_id]["current_files"].pop(file_id, None)
            add_log(job_id, f"↷ Already existed, skipped: {safe_name}")
            return

        os.makedirs(dest_dir, exist_ok=True)
        download_url = file_meta.get("url")
        headers = {"Authorization": f"Bearer {token}"}

        with requests.get(download_url, headers=headers, stream=True, timeout=REQUEST_TIMEOUT) as r:
            r.raise_for_status()
            tmp_path = dest_path + ".part"
            with open(tmp_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
            os.replace(tmp_path, dest_path)

        with jobs_lock:
            jobs[job_id]["done"] += 1
            jobs[job_id]["current_files"].pop(file_id, None)
        add_log(job_id, f"✓ Downloaded: {safe_name}")

    except Exception as e:
        with jobs_lock:
            jobs[job_id]["failed"] += 1
            jobs[job_id]["done"] += 1
            jobs[job_id]["current_files"].pop(file_id, None)
        add_log(job_id, f"✗ Failed: {safe_name} ({e})")


def run_download_job(job_id, base_url, token, course_id, course_name):
    try:
        add_log(job_id, "Fetching course folders...")
        with jobs_lock:
            jobs[job_id]["status"] = "listing"

        folders = canvas_get_all(base_url, token, f"/api/v1/courses/{course_id}/folders")
        folder_paths = build_folder_paths(folders)

        add_log(job_id, "Fetching course files...")
        try:
            files = canvas_get_all(base_url, token, f"/api/v1/courses/{course_id}/files")
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            if status == 401:
                add_log(job_id, "Direct listing blocked (401) — the course hides its Files tab.")
                add_log(job_id, "Looking up files through the course's modules instead...")
                files = get_files_via_modules(base_url, token, course_id, job_id=job_id)
            else:
                raise

        if not files:
            with jobs_lock:
                jobs[job_id]["status"] = "completed"
            add_log(job_id, "No files were found in this course.")
            return

        with jobs_lock:
            jobs[job_id]["total"] = len(files)
            jobs[job_id]["status"] = "downloading"

        course_dir = os.path.join(DOWNLOAD_ROOT, course_name)

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = []
            for f in files:
                folder_rel = folder_paths.get(f.get("folder_id"), "")
                dest_dir = os.path.join(course_dir, folder_rel) if folder_rel else course_dir
                futures.append(executor.submit(download_one_file, base_url, token, job_id, dest_dir, f))

            for _ in as_completed(futures):
                pass

        with jobs_lock:
            jobs[job_id]["status"] = "completed"
        add_log(job_id, "🎉 Download complete.")

    except requests.exceptions.HTTPError as e:
        with jobs_lock:
            jobs[job_id]["status"] = "error"
            jobs[job_id]["error"] = str(e)
        add_log(job_id, f"Canvas error: {e}")
    except Exception as e:
        with jobs_lock:
            jobs[job_id]["status"] = "error"
            jobs[job_id]["error"] = str(e)
        add_log(job_id, f"Unexpected error: {e}")


if __name__ == "__main__":
    os.makedirs(DOWNLOAD_ROOT, exist_ok=True)
    print(f"Files will be saved to: {DOWNLOAD_ROOT}")
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
