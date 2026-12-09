const $ = (id) => document.getElementById(id);
let latestResult = null;
let mode = "sample";

function showError(message) {
  $("errorBox").textContent = message;
  $("errorBox").classList.remove("hidden");
}
function clearError() { $("errorBox").classList.add("hidden"); }
function setLoading(show, message = "Preparing transition matrix") {
  $("loading").classList.toggle("hidden", !show);
  $("loadingText").textContent = message;
}
async function checkApi() {
  try {
    const response = await fetch("/api/health");
    if (!response.ok) throw new Error("API unavailable");
    $("apiStatus").textContent = "Flask API online";
  } catch {
    $("apiStatus").textContent = "API connection issue";
  }
}
function setMode(next) {
  mode = next;
  $("sampleMode").classList.toggle("selected", mode === "sample");
  $("liveMode").classList.toggle("selected", mode === "live");
  $("customMode").classList.toggle("selected", mode === "custom");
  $("sampleBox").classList.toggle("hidden", mode !== "sample");
  $("liveBox").classList.toggle("hidden", mode !== "live");
  $("customBox").classList.toggle("hidden", mode !== "custom");
  clearError();
}
$("sampleMode").addEventListener("click", () => setMode("sample"));
$("liveMode").addEventListener("click", () => setMode("live"));
$("customMode").addEventListener("click", () => setMode("custom"));

async function analyze(payload, loadingMessage) {
  clearError();
  setLoading(true, loadingMessage);
  $("results").classList.add("hidden");
  $("computation").classList.add("hidden");
  try {
    const response = await fetch("/api/analyze", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Analysis failed.");
    latestResult = data;
    renderResults(data);
  } catch (error) {
    showError(error.message || "Could not connect to the backend.");
  } finally {
    setLoading(false);
  }
}
$("loadSample").addEventListener("click", () => analyze({mode:"sample"}, "Loading sample network and calculating rankings"));
$("analyzeLive").addEventListener("click", () => {
  const urls = $("urlInput").value.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
  if (!urls.length) return showError("Paste at least one URL before starting.");
  if (urls.length > 40) return showError("Please enter no more than 40 URLs.");
  analyze({mode:"live", pages: urls.map(url => ({url}))}, "Fetching submitted pages and extracting hyperlinks");
});
$("loadExampleNetwork").addEventListener("click", () => {
  $("customUrlInput").value = [
    "https://page-a.example/", "https://page-b.example/", "https://page-c.example/",
    "https://page-d.example/", "https://page-e.example/"
  ].join("\n");
  $("edgeInput").value = ["1,2", "1,3", "2,3", "2,4", "3,1", "3,4", "4,5", "5,3"].join("\n");
  updateCustomUrlCount();
});
function updateCustomUrlCount() {
  const count = $("customUrlInput").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean).length;
  $("customUrlCount").textContent = `${count} / 40 URLs`;
  $("customUrlCount").style.color = count > 40 ? "#c04c58" : "";
}
$("customUrlInput").addEventListener("input", updateCustomUrlCount);
$("analyzeCustom").addEventListener("click", () => {
  const urls = $("customUrlInput").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  const edgeLines = $("edgeInput").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  if (!urls.length) return showError("Enter at least one webpage URL.");
  if (urls.length > 40) return showError("Please enter no more than 40 URLs.");
  const edges = [];
  for (let i=0; i<edgeLines.length; i++) {
    const match = edgeLines[i].match(/^(\d+)\s*[,>]\s*(\d+)$/);
    if (!match) return showError(`Connection line ${i+1} is invalid. Use source,destination (for example 1,2).`);
    edges.push([Number(match[1]), Number(match[2])]);
  }
  analyze({mode:"custom", pages:urls.map(url=>({url})), edges}, "Building your custom link network and calculating PageRank");
});
$("urlInput").addEventListener("input", updateUrlCount);
function updateUrlCount() {
  const count = $("urlInput").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean).length;
  $("urlCount").textContent = `${count} / 40 URLs`;
  $("urlCount").style.color = count > 40 ? "#c04c58" : "";
}
$("clearUrls").addEventListener("click", () => {$("urlInput").value="";updateUrlCount();});
$("fileInput").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const text = await file.text();
  const existing = $("urlInput").value.trim();
  $("urlInput").value = [existing, text].filter(Boolean).join("\n");
  updateUrlCount();
  event.target.value = "";
});

function esc(value) {
  return String(value).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function shortName(name, max=18) { return name.length > max ? name.slice(0,max-1)+"…" : name; }
function renderResults(data) {
  const results = data.results;
  $("statPages").textContent = data.pages.length;
  $("statLinks").textContent = data.edge_count;
  $("statTop").textContent = results[0]?.name || "—";
  $("statQR").textContent = data.qr.iterations;
  $("resultSubtitle").textContent = `${data.pages.length} pages · ${data.edge_count} directed links · ${data.mode === "sample" ? "Preloaded sample network" : data.mode === "custom" ? "Custom link network" : "Live extraction"}`;
  $("rankingBody").innerHTML = results.map(row => `
    <tr><td>#${row.rank}</td><td class="page-cell"><a href="${esc(row.url)}" target="_blank" rel="noopener">${esc(row.name)}</a></td>
    <td>${row.incoming_links}</td><td class="score-value">${row.score.toFixed(6)}</td></tr>`).join("");
  const maxScore = Math.max(...results.map(x=>x.score), 0.000001);
  $("scoreChart").innerHTML = results.map(row => `
    <div class="bar-row"><span title="${esc(row.name)}">${esc(shortName(row.name,13))}</span>
    <div class="bar-track"><div class="bar-fill" style="width:${row.score/maxScore*100}%"></div></div>
    <span class="bar-score">${row.score.toFixed(3)}</span></div>`).join("");
  renderNetwork(data);
  renderMatrix(data);
  renderComputation(data);
  $("results").classList.remove("hidden");
  $("computation").classList.remove("hidden");
}
function renderMatrix(data) {
  const names = data.pages.map(p=>shortName(p.name,10));
  let html = `<table class="matrix-table"><thead><tr><th>FROM ↓ / TO →</th>${names.map(n=>`<th>${esc(n)}</th>`).join("")}</tr></thead><tbody>`;
  data.matrix.forEach((row,i) => {
    html += `<tr><th>${esc(names[i])}</th>${row.map(v=>`<td>${Number(v).toFixed(3)}</td>`).join("")}</tr>`;
  });
  html += "</tbody></table>";
  $("matrixContainer").innerHTML = html;
  $("matrixDescription").textContent = `${data.matrix.length} × ${data.matrix.length} Google matrix · column-stochastic orientation`;
}
function renderComputation(data) {
  $("qrIterations").textContent = data.qr.iterations;
  const dominant = data.dominant_eigenvalue;
  $("dominantEigen").textContent = dominant ? `${dominant.real.toFixed(6)}${Math.abs(dominant.imaginary)>1e-8 ? ` ${dominant.imaginary.toFixed(4)}i` : ""}` : "—";
  $("dominantMagnitude").textContent = dominant ? dominant.magnitude.toFixed(6) : "—";
  $("powerIterations").textContent = data.power.iterations;
  $("convergenceStatus").textContent = data.converged ? "Converged" : "Iteration limit";
  $("convergenceStatus").style.color = data.converged ? "#1e9c70" : "#c58a36";
  $("dampingValue").textContent = data.damping;
  $("eigenList").innerHTML = data.eigenvalues.slice(0,8).map((v,i)=>
    `<span class="eigen-chip">λ${i+1}: ${v.real.toFixed(3)}${Math.abs(v.imaginary)>1e-5 ? (v.imaginary>0?"+":"")+v.imaginary.toFixed(3)+"i":""}</span>`).join("");
  const hist = data.power.history;
  $("convergenceList").innerHTML = hist.slice(-5).map(x=>
    `<span class="convergence-chip">k=${x.iteration}: ${x.delta.toExponential(2)}</span>`).join("");
  renderQrDirect(data);
}
function renderSmallMatrix(targetId, matrix) {
  if (!matrix || !matrix.length) { $(targetId).innerHTML = "—"; return; }
  const rows = matrix.map(row => `<tr>${row.map(v=>`<td>${Number(v).toFixed(4)}</td>`).join("")}</tr>`).join("");
  $(targetId).innerHTML = `<table class="matrix-table"><tbody>${rows}</tbody></table>`;
}
function renderQrDirect(data) {
  const qr = data.qr_direct;
  if (!qr) return;
  $("qrSystemSize").textContent = `${qr.system_matrix.length} × ${qr.system_matrix.length}`;
  $("qrResidual").textContent = Number(qr.residual_norm).toExponential(3);
  $("qrDifference").textContent = Number(qr.max_difference).toExponential(3);
  $("qrSolutionVector").innerHTML = qr.solution.map((v,i)=>
    `<span class="vector-chip">P${i+1}: ${Number(v).toFixed(6)}</span>`).join("");
  $("qrTransformedRhs").textContent = `[${qr.transformed_rhs.map(v=>Number(v).toFixed(6)).join(", ")}]`;
  renderSmallMatrix("qrAMatrix", qr.system_matrix);
  renderSmallMatrix("qrQMatrix", qr.q_matrix);
  renderSmallMatrix("qrRMatrix", qr.r_matrix);
  $("methodComparisonBody").innerHTML = qr.comparison.map(row => `
    <tr><td>${esc(row.name)}</td><td>${Number(row.power_score).toFixed(6)}</td>
    <td class="score-value">${Number(row.qr_score).toFixed(6)}</td>
    <td>${Number(row.absolute_difference).toExponential(2)}</td></tr>`).join("");
}
function renderNetwork(data) {
  const pages = data.pages, edges = data.edges, count = pages.length;
  const width = 900, height = 300, cx=width/2, cy=height/2, radius=Math.min(115, 38+count*8);
  const positions = pages.map((p,i)=>{
    const angle = -Math.PI/2 + (2*Math.PI*i/count);
    return {x:cx+radius*Math.cos(angle), y:cy+radius*Math.sin(angle)};
  });
  let svg = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Webpage link network">`;
  svg += `<defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0,0 L0,6 L6,3 z" fill="#aaa5df"/></marker></defs>`;
  edges.forEach(e=>{
    const a=positions[e.source], b=positions[e.target];
    const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy)||1;
    const sx=a.x+dx/len*21,sy=a.y+dy/len*21,ex=b.x-dx/len*24,ey=b.y-dy/len*24;
    svg += `<line class="edge" x1="${sx}" y1="${sy}" x2="${ex}" y2="${ey}" marker-end="url(#arrow)"/>`;
  });
  positions.forEach((p,i)=>{
    svg += `<circle class="node-circle" cx="${p.x}" cy="${p.y}" r="19"/>`;
    svg += `<text class="node-label" x="${p.x}" y="${p.y}">${i+1}</text>`;
    svg += `<text class="node-name" x="${p.x}" y="${p.y+34}">${esc(shortName(pages[i].name,14))}</text>`;
  });
  svg += "</svg>";
  $("networkGraph").innerHTML = svg;
}
$("downloadCsv").addEventListener("click", () => {
  if (!latestResult) return;
  const rows = [["Rank","Page","URL","Incoming links","PageRank score"],
    ...latestResult.results.map(r=>[r.rank,r.name,r.url,r.incoming_links,r.score])];
  const csv = rows.map(row=>row.map(value=>`"${String(value).replace(/"/g,'""')}"`).join(",")).join("\n");
  const blob = new Blob([csv], {type:"text/csv;charset=utf-8;"});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a"); a.href=url; a.download="rankflow-results.csv"; a.click();
  URL.revokeObjectURL(url);
});
checkApi();
