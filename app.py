from flask import Flask, request, jsonify, render_template
from urllib.parse import urlparse, urljoin, urldefrag, urlunparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
import requests
import sqlite3
import numpy as np
import ipaddress
import socket
import re
import json
import time
import os

app = Flask(__name__)
DB_PATH = os.path.join(os.path.dirname(__file__), "rankflow.db")
USER_AGENT = "RankFlowEducationalBot/1.0 (link analysis demo)"
MAX_URLS = 40
MAX_HTML_BYTES = 2_000_000
REQUEST_TIMEOUT = 8

SAMPLE = {
    "pages": [
        {"name": "Wikipedia", "url": "https://www.wikipedia.org/"},
        {"name": "Google", "url": "https://www.google.com/"},
        {"name": "GitHub", "url": "https://github.com/"},
        {"name": "Stack Overflow", "url": "https://stackoverflow.com/"},
        {"name": "YouTube", "url": "https://www.youtube.com/"},
        {"name": "W3Schools", "url": "https://www.w3schools.com/"},
        {"name": "GeeksforGeeks", "url": "https://www.geeksforgeeks.org/"},
        {"name": "Reddit", "url": "https://www.reddit.com/"},
        {"name": "MDN Web Docs", "url": "https://developer.mozilla.org/"},
        {"name": "Python", "url": "https://www.python.org/"}
    ],
    # Educational sample network: edges are intentionally predefined and deterministic.
    "edges": [
        [0, 1], [0, 2], [0, 5],
        [1, 0], [1, 4], [1, 7],
        [2, 3], [2, 8], [2, 9],
        [3, 2], [3, 5], [3, 6],
        [4, 1], [4, 7], [4, 0],
        [5, 6], [5, 8], [5, 3],
        [6, 5], [6, 3], [6, 9],
        [7, 0], [7, 4], [7, 2],
        [8, 5], [8, 2], [8, 9],
        [9, 2], [9, 8], [9, 6]
    ]
}

def init_db():
    with sqlite3.connect(DB_PATH) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            mode TEXT NOT NULL,
            page_count INTEGER NOT NULL,
            result_json TEXT NOT NULL
        )""")

def normalize_url(raw):
    raw = (raw or "").strip()
    if not raw:
        raise ValueError("A URL is empty.")
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    p = urlparse(raw)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError(f"Invalid URL: {raw}")
    if p.username or p.password:
        raise ValueError("URLs containing usernames or passwords are not accepted.")
    host = p.hostname.lower().rstrip(".")
    if not host or " " in host:
        raise ValueError(f"Invalid hostname: {raw}")
    netloc = host
    if p.port:
        netloc += f":{p.port}"
    path = p.path or "/"
    # Keep query because it can identify a distinct page; remove fragment.
    return urlunparse((p.scheme.lower(), netloc, path, "", p.query, ""))

def is_public_host(host):
    try:
        addresses = {x[4][0] for x in socket.getaddrinfo(host, None)}
        if not addresses:
            return False
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if not ip.is_global:
                return False
        return True
    except Exception:
        return False

def safe_fetch(url):
    current = url
    for _ in range(4):
        p = urlparse(current)
        if not is_public_host(p.hostname):
            raise ValueError("The host is not publicly routable.")
        response = requests.get(
            current, headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT, allow_redirects=False, stream=True
        )
        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("Location")
            response.close()
            if not location:
                raise ValueError("Redirect without a destination.")
            current = normalize_url(urljoin(current, location))
            continue
        content_type = response.headers.get("Content-Type", "").lower()
        if "text/html" not in content_type and "application/xhtml" not in content_type:
            response.close()
            raise ValueError("The URL did not return an HTML page.")
        chunks, total = [], 0
        for chunk in response.iter_content(16384):
            total += len(chunk)
            if total > MAX_HTML_BYTES:
                response.close()
                raise ValueError("HTML page is larger than the 2 MB demo limit.")
            chunks.append(chunk)
        response.close()
        return current, b"".join(chunks)
    raise ValueError("Too many redirects.")

def extract_links_for_page(item):
    idx, page = item
    try:
        final_url, body = safe_fetch(page["url"])
        soup = BeautifulSoup(body, "html.parser")
        links = set()
        for a in soup.find_all("a", href=True):
            try:
                target = normalize_url(urljoin(final_url, a["href"]))
                links.add(target)
            except Exception:
                continue
        title = soup.title.get_text(" ", strip=True) if soup.title else page["name"]
        return idx, final_url, title[:120], links, None
    except Exception as e:
        return idx, page["url"], page["name"], set(), str(e)

def build_transition_matrix(n, edges):
    # P[i,j] is the probability of moving FROM page i TO page j.
    adjacency = np.zeros((n, n), dtype=float)
    for source, target in edges:
        if 0 <= source < n and 0 <= target < n and source != target:
            adjacency[source, target] = 1.0
    for i in range(n):
        total = adjacency[i].sum()
        if total > 0:
            adjacency[i] /= total
        else:
            # Dangling page: distribute its outgoing probability uniformly.
            adjacency[i, :] = 1.0 / n
    return adjacency

def qr_eigenvalues(matrix, max_iter=500, tolerance=1e-11):
    # Unshifted QR iteration. Similarity transforms preserve eigenvalues.
    a = np.array(matrix, dtype=float)
    history = []
    for iteration in range(1, max_iter + 1):
        q, r = np.linalg.qr(a)
        a = r @ q
        # Measure lower-triangular energy as a convergence indicator.
        lower = np.tril(a, -1)
        error = float(np.linalg.norm(lower, ord="fro"))
        if iteration == 1 or iteration % 10 == 0 or error < tolerance:
            history.append({"iteration": iteration, "off_diagonal_error": error})
        if error < tolerance:
            break
    # The QR iteration's final matrix is quasi-upper-triangular. NumPy extracts
    # its eigenvalues, including any 2x2 real-Schur blocks for complex pairs.
    eigenvalues = np.linalg.eigvals(a)
    return eigenvalues, history, iteration, a

def compute_pagerank(pages, edges, damping=0.85, tolerance=1e-12, max_iter=1000):
    n = len(pages)
    if n == 0:
        raise ValueError("Add at least one webpage.")
    p = build_transition_matrix(n, edges)
    # Google matrix is column-stochastic: G = d*P.T + (1-d)/n * 11^T.
    google = damping * p.T + ((1.0 - damping) / n) * np.ones((n, n))
    eigenvalues, qr_history, qr_iterations, qr_matrix = qr_eigenvalues(google)

    # Direct QR solution of the PageRank linear system from the capstone method:
    # (I - d P^T)x = ((1-d)/n)1, with A = QR and R x = Q^T b.
    a_system = np.eye(n, dtype=float) - damping * p.T
    b_system = np.full(n, (1.0 - damping) / n, dtype=float)
    q_factor, r_factor = np.linalg.qr(a_system)
    qr_rhs = q_factor.T @ b_system
    qr_solution = np.linalg.solve(r_factor, qr_rhs)
    # Remove tiny floating-point drift and normalize for a probability vector.
    qr_solution = np.maximum(qr_solution, 0.0)
    qr_solution = qr_solution / qr_solution.sum()
    qr_residual = float(np.linalg.norm(a_system @ qr_solution - b_system, ord=2))

    # Power iteration obtains the normalized dominant eigenvector (stationary
    # distribution); compare it with the independent direct QR solution.
    rank = np.ones(n, dtype=float) / n
    power_history = []
    for iteration in range(1, max_iter + 1):
        next_rank = google @ rank
        next_rank = next_rank / next_rank.sum()
        delta = float(np.linalg.norm(next_rank - rank, ord=1))
        rank = next_rank
        if iteration == 1 or iteration % 10 == 0 or delta < tolerance:
            power_history.append({"iteration": iteration, "delta": delta})
        if delta < tolerance:
            break

    order = np.argsort(-rank)
    results = []
    for position, i in enumerate(order, start=1):
        results.append({
            "rank": position,
            "name": pages[int(i)]["name"],
            "url": pages[int(i)]["url"],
            "score": float(rank[int(i)]),
            "incoming_links": int(sum(1 for s, t in edges if t == i))
        })
    matrix_rows = [[round(float(v), 6) for v in row] for row in google]
    eigen_out = []
    for value in sorted(eigenvalues, key=lambda x: abs(x), reverse=True):
        eigen_out.append({
            "real": float(np.real(value)),
            "imaginary": float(np.imag(value)),
            "magnitude": float(abs(value))
        })
    return {
        "results": results,
        "matrix": matrix_rows,
        "matrix_type": "Google transition matrix (column-stochastic)",
        "eigenvalues": eigen_out,
        "dominant_eigenvalue": eigen_out[0] if eigen_out else None,
        "qr": {
            "iterations": qr_iterations,
            "history": qr_history,
            "final_matrix": [[round(float(v), 8) for v in row] for row in qr_matrix]
        },
        "power": {"iterations": iteration, "history": power_history},
        "qr_direct": {
            "system_matrix": [[round(float(v), 8) for v in row] for row in a_system],
            "q_matrix": [[round(float(v), 8) for v in row] for row in q_factor],
            "r_matrix": [[round(float(v), 8) for v in row] for row in r_factor],
            "rhs": [round(float(v), 10) for v in b_system],
            "transformed_rhs": [round(float(v), 10) for v in qr_rhs],
            "solution": [float(v) for v in qr_solution],
            "residual_norm": qr_residual,
            "comparison": [{
                "name": pages[i]["name"],
                "power_score": float(rank[i]),
                "qr_score": float(qr_solution[i]),
                "absolute_difference": float(abs(rank[i] - qr_solution[i]))
            } for i in range(n)],
            "max_difference": float(np.max(np.abs(rank - qr_solution)))
        },
        "edge_count": len(edges),
        "damping": damping,
        "converged": bool(power_history and power_history[-1]["delta"] < tolerance)
    }

@app.route("/")
def home():
    return render_template("index.html")

@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "service": "RankFlow API"})

@app.get("/api/sample")
def sample():
    return jsonify(SAMPLE)

@app.post("/api/analyze")
def analyze():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "sample")
    try:
        if mode == "sample":
            pages = SAMPLE["pages"]
            edges = [tuple(e) for e in SAMPLE["edges"]]
            extraction = {"successful": len(pages), "failed": 0, "details": [], "source": "Preloaded educational link network"}
        elif mode == "custom":
            raw_pages = data.get("pages", [])
            raw_edges = data.get("edges", [])
            if not isinstance(raw_pages, list) or not raw_pages:
                return jsonify({"error": "Enter at least one webpage URL."}), 400
            if len(raw_pages) > MAX_URLS:
                return jsonify({"error": f"Maximum {MAX_URLS} URLs per analysis."}), 400
            pages, seen = [], set()
            for item in raw_pages:
                raw = item.get("url", "") if isinstance(item, dict) else str(item)
                url = normalize_url(raw)
                if url in seen:
                    raise ValueError(f"Duplicate webpage URL: {url}")
                seen.add(url)
                name = (item.get("name") if isinstance(item, dict) else None) or urlparse(url).netloc
                pages.append({"name": str(name)[:80], "url": url})
            if not isinstance(raw_edges, list):
                raise ValueError("Connections must be supplied as a list of page-number pairs.")
            edges_set = set()
            for pair in raw_edges:
                if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                    raise ValueError("Each connection must contain a source and destination page number.")
                try:
                    source, target = int(pair[0]) - 1, int(pair[1]) - 1
                except (TypeError, ValueError):
                    raise ValueError("Connection page numbers must be integers, starting at 1.")
                if not (0 <= source < len(pages) and 0 <= target < len(pages)):
                    raise ValueError(f"Connection {pair} refers to a page number outside 1–{len(pages)}.")
                if source == target:
                    raise ValueError("Self-links are not accepted. Connect two different pages.")
                edges_set.add((source, target))
            edges = sorted(edges_set)
            extraction = {"successful": len(pages), "failed": 0, "details": [],
                          "source": "User-defined educational link network"}
        elif mode == "live":
            raw_pages = data.get("pages", [])
            if not isinstance(raw_pages, list) or not raw_pages:
                return jsonify({"error": "Enter at least one URL."}), 400
            if len(raw_pages) > MAX_URLS:
                return jsonify({"error": f"Maximum {MAX_URLS} URLs per analysis."}), 400
            pages, seen = [], set()
            for item in raw_pages:
                raw = item.get("url", "") if isinstance(item, dict) else str(item)
                url = normalize_url(raw)
                if url not in seen:
                    seen.add(url)
                    name = (item.get("name") if isinstance(item, dict) else None) or urlparse(url).netloc
                    pages.append({"name": str(name)[:80], "url": url})
            extracted = {}
            with ThreadPoolExecutor(max_workers=5) as pool:
                futures = [pool.submit(extract_links_for_page, pair) for pair in enumerate(pages)]
                for future in as_completed(futures):
                    idx, final_url, title, links, error = future.result()
                    extracted[idx] = (final_url, title, links, error)
            url_to_index = {page["url"]: i for i, page in enumerate(pages)}
            edges, details, successful, failed = [], [], 0, 0
            for i, page in enumerate(pages):
                final_url, title, links, error = extracted[i]
                pages[i]["name"] = title if title else page["name"]
                pages[i]["url"] = final_url
                if error:
                    failed += 1
                    details.append({"url": page["url"], "status": "failed", "message": error})
                    continue
                successful += 1
                # Resolve canonicalized final URLs to the submitted set.
                for target in links:
                    if target in url_to_index and url_to_index[target] != i:
                        edges.append((i, url_to_index[target]))
                details.append({"url": final_url, "status": "fetched", "links_found": len(links)})
            # Rebuild map after redirects and remove duplicate edges.
            final_map = {p["url"]: i for i, p in enumerate(pages)}
            edge_set = set()
            for i, page in enumerate(pages):
                item = extracted[i]
                for target in item[2]:
                    if target in final_map and final_map[target] != i:
                        edge_set.add((i, final_map[target]))
            edges = sorted(edge_set)
            extraction = {"successful": successful, "failed": failed, "details": details,
                          "source": "Live HTML extraction; only links to submitted URLs are included"}
        else:
            return jsonify({"error": "Unknown analysis mode."}), 400

        result = compute_pagerank(pages, edges)
        result["pages"] = pages
        result["edges"] = [{"source": s, "target": t} for s, t in edges]
        result["extraction"] = extraction
        result["mode"] = mode
        with sqlite3.connect(DB_PATH) as con:
            con.execute("INSERT INTO analyses(mode, page_count, result_json) VALUES (?, ?, ?)",
                        (mode, len(pages), json.dumps(result)))
        return jsonify(result)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except requests.RequestException as e:
        return jsonify({"error": f"Network request failed: {e}"}), 502
    except Exception as e:
        app.logger.exception("Analysis failed")
        return jsonify({"error": f"Analysis failed: {str(e)}"}), 500

@app.get("/api/history")
def history():
    with sqlite3.connect(DB_PATH) as con:
        rows = con.execute(
            "SELECT id, created_at, mode, page_count FROM analyses ORDER BY id DESC LIMIT 15"
        ).fetchall()
    return jsonify([{"id": r[0], "created_at": r[1], "mode": r[2], "page_count": r[3]} for r in rows])

init_db()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
