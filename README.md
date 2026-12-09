# RankFlow – Web Page Ranking Using Markov Chains and QR-Based Eigen Computation

A full-stack educational project with an HTML/CSS/JavaScript frontend, Python Flask backend, SQLite analysis history, live hyperlink extraction, Markov-chain PageRank, and QR eigenvalue iteration.

## Features

- Preloaded 10-page sample network with deterministic sample connections.
- Bulk URL input (one URL per line), `.txt` / `.csv` import, duplicate removal and URL validation.
- Live HTML fetching and hyperlink extraction for submitted public URLs.
- Only links between URLs in the submitted set are included in the graph.
- Transition probability matrix with dangling-page handling.
- Google matrix with damping factor 0.85.
- QR iteration for eigenvalue computation.
- Power iteration for the normalized stationary PageRank vector.
- Ranking table, score bars, SVG network visualization, matrix and convergence details.
- CSV export and SQLite analysis history.

## Requirements

- Python 3.10 or newer
- Internet connection for live extraction and first-time package installation
- VS Code (recommended)

## Run in VS Code

### 1. Open the project folder

Extract `RankFlow.zip`, then open the `RankFlow` folder in VS Code.

### 2. Create a virtual environment

**Windows PowerShell**
```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install packages

```bash
python -m pip install -r requirements.txt
```

### 4. Start the application

```bash
python app.py
```

Open this address in your browser:

`http://127.0.0.1:5000`

The SQLite database `rankflow.db` is created automatically on first run.

## How to use

1. Click **Load sample data** to run the built-in educational graph.
2. Or select **Live URL extraction**, paste one URL per line, and click **Extract links & rank**.
3. You can import a `.txt` or `.csv` file containing one URL per line.
4. Inspect the ranking table, network graph, transition matrix, QR eigenvalues and Markov convergence.
5. Click **Export CSV** to download the ranking table.

## Algorithm notes

For each source page `i`, outgoing links are normalized into a row-stochastic link matrix `P`. Pages with no outgoing links are treated as linking uniformly to all pages.

The column-stochastic Google matrix is:

`G = d Pᵀ + (1-d)/n · 11ᵀ`

where `d = 0.85`.

The stationary ranking vector is found by power iteration:

`r(k+1) = G r(k)`

The backend also performs QR similarity iterations:

`A(k) = Q(k)R(k)`  
`A(k+1) = R(k)Q(k)`

The QR iteration produces the eigenvalue spectrum (including complex values represented by real 2×2 Schur blocks). Power iteration obtains the normalized dominant stationary eigenvector used for PageRank scores. This separation is intentional: QR computes the eigenvalue spectrum, while the Markov iteration computes the stable probability vector.

## Live extraction limitations

- Some sites block automated requests, require JavaScript, use bot protection, or return non-HTML content.
- A site may redirect to a canonical URL; the app follows a limited number of redirects and checks that redirect hosts are public.
- Only hyperlinks whose normalized destination matches another submitted URL are counted. The app does not crawl the whole internet.
- A maximum of 40 URLs is allowed per run to keep the student demo manageable.
- Live fetching is an educational demonstration, not a production-grade web crawler. Respect website terms, robots policies and rate limits.

## API endpoints

- `GET /api/health` – backend status
- `GET /api/sample` – preloaded sample pages and edges
- `POST /api/analyze` – run sample or live analysis
- `GET /api/history` – latest saved analyses

### Sample analysis request

```json
{"mode":"sample"}
```

### Live analysis request

```json
{
  "mode":"live",
  "pages":[
    {"url":"https://www.wikipedia.org/"},
    {"url":"https://github.com/"}
  ]
}
```

## Project structure

```text
RankFlow/
├── app.py
├── requirements.txt
├── README.md
├── rankflow.db          # created automatically at runtime
├── templates/
│   └── index.html
└── static/
    ├── style.css
    └── app.js
```

## Academic note

This application is intended for learning and demonstration. The preloaded link graph is synthetic and deliberately defined for repeatable demonstrations; it is not a claim about the real hyperlink structure of the listed websites.
