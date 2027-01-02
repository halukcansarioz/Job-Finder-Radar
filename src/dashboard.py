from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from urllib.parse import parse_qs, urlparse
from .storage import JobStorage, VALID_STATUSES

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>İş Bulucu Radarı — Yerel Panel</title>
<style>
  body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#f1f5f9;margin:0;color:#0f172a}
  header{background:#0f172a;color:#fff;padding:18px 24px;display:flex;justify-content:space-between;align-items:center}
  header h1{margin:0;font-size:20px}
  main{max-width:1100px;margin:20px auto;padding:0 16px}
  .toolbar{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px}
  input,select,button{padding:8px 12px;border:1px solid #cbd5e1;border-radius:8px;font-size:14px;background:#fff}
  button{background:#0f172a;color:#fff;border:none;cursor:pointer}
  .card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;margin-bottom:10px;display:flex;justify-content:space-between;gap:16px;align-items:center}
  .meta{color:#475569;font-size:13px;margin-top:4px}
  .badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:12px;font-weight:600;background:#dbeafe;color:#1e40af;margin-right:6px}
  .availability-active{background:#dcfce7;color:#166534}
  .availability-suspected{background:#fef3c7;color:#92400e}
  .availability-closed{background:#fee2e2;color:#991b1b}
  .availability-unreachable{background:#e2e8f0;color:#334155}
  .actions{display:flex;gap:8px;align-items:center;flex-shrink:0}
  .apply{background:#16a34a;color:#fff;text-decoration:none;padding:7px 12px;border-radius:8px;font-size:13px;font-weight:600}
</style>
</head>
<body>
<header>
  <h1>İş Bulucu Radarı</h1>
  <div id="stats" style="font-size:13px;color:#cbd5e1">Yükleniyor...</div>
</header>
<main>
  <div class="toolbar">
    <input id="q" placeholder="Pozisyon, şirket veya şehir ara..." style="flex:1;min-width:200px">
    <select id="cat">
      <option value="">Tüm Kategoriler</option>
      <option value="savunma">Savunma & Büyük Şirketler</option>
      <option value="remote">Remote API</option>
      <option value="platform">Platform Aramaları</option>
    </select>
    <select id="st">
      <option value="">Tüm Başvuru Durumları</option>
      <option value="yeni">Yeni</option>
      <option value="incelendi">İncelendi</option>
      <option value="kaydedildi">Kaydedildi</option>
      <option value="basvuruldu">Başvuruldu</option>
      <option value="mulakat">Mülakat</option>
      <option value="teklif">Teklif</option>
      <option value="kabul">Kabul</option>
      <option value="red">Red</option>
    </select>
    <select id="av">
      <option value="">Tüm Bağlantı Durumları</option>
      <option value="active">Bağlantı açık</option>
      <option value="suspected_closed">Kapanmış olabilir</option>
      <option value="closed">Kapalı (iki kontrol)</option>
      <option value="unreachable">Erişim sorunu</option>
      <option value="unknown">Kontrol edilemedi</option>
    </select>
    <button id="filterBtn" type="button">Filtrele</button>
  </div>
  <div id="list"></div>
</main>
<script>
const STATUSES = ['yeni','incelendi','kaydedildi','basvuruldu','mulakat','teklif','kabul','red'];
const STATUS_LABELS = {yeni:'Yeni',incelendi:'İncelendi',kaydedildi:'Kaydedildi',basvuruldu:'Başvuruldu',mulakat:'Mülakat',teklif:'Teklif',kabul:'Kabul',red:'Red'};

function escapeHtml(str){
  return String(str ?? '').replace(/[&<>"']/g, m => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[m]));
}

function safeUrl(raw){
  try {
    const u = new URL(String(raw || ''));
    return (u.protocol === 'http:' || u.protocol === 'https:') ? u.href : '#';
  } catch (_) {
    return '#';
  }
}

function availabilityBadge(job){
  const meta = {
    active: ['Bağlantı açık', 'availability-active'],
    suspected_closed: ['Kapanmış olabilir', 'availability-suspected'],
    closed: ['Kapalı (iki kontrol)', 'availability-closed'],
    unreachable: ['Erişim sorunu', 'availability-unreachable'],
    unknown: ['Kontrol edilemedi', '']
  }[job.availability];
  if (!meta || (job.availability === 'unknown' && !job.availability_checked_at)) return '';
  const checked = job.availability_checked_at
    ? new Date(job.availability_checked_at).toLocaleString('tr-TR')
    : '';
  return `<span class="badge ${meta[1]}" title="${checked ? 'Son kontrol: ' + escapeHtml(checked) : 'Bağlantı kontrolü'}">${meta[0]}</span>`;
}

async function loadJobs(){
  const q = document.getElementById('q').value;
  const cat = document.getElementById('cat').value;
  const st = document.getElementById('st').value;
  const av = document.getElementById('av').value;
  const res = await fetch(`/api/jobs?search=${encodeURIComponent(q)}&category=${encodeURIComponent(cat)}&status=${encodeURIComponent(st)}&availability=${encodeURIComponent(av)}`);
  const data = await res.json();
  document.getElementById('stats').textContent = `Toplam ${data.stats.total} ilan · ${data.stats.career_portals || 0} kariyer portalı`;
  const list = document.getElementById('list');
  if(!data.jobs.length){ list.innerHTML = '<p>Eşleşen ilan bulunamadı.</p>'; return; }
  list.innerHTML = data.jobs.map(j => `
    <div class="card">
      <div>
        <div><span class="badge">${j.listing_type === 'career_portal' ? 'Kariyer portalı' : escapeHtml(j.score)}</span>${availabilityBadge(j)}<strong>${escapeHtml(j.title)}</strong></div>
        <div class="meta">${escapeHtml(j.company)} · ${escapeHtml(j.location)} · ${escapeHtml(j.source)}</div>
        ${Array.isArray(j.source_links) && j.source_links.length > 1 ? `<div class="meta">Diğer kaynaklar: ${j.source_links.filter(link => link && link.url && safeUrl(link.url) !== '#' && safeUrl(link.url) !== safeUrl(j.url)).map(link => `<a href="${escapeHtml(safeUrl(link.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(link.source || 'Alternatif kaynak')}</a>`).join(' · ')}</div>` : ''}
      </div>
      <div class="actions">
        <select class="status-select" data-job-id="${escapeHtml(j.job_id)}">
          ${STATUSES.map(s => `<option value="${s}" ${j.status===s?'selected':''}>${STATUS_LABELS[s] || s}</option>`).join('')}
        </select>
        <a class="apply" href="${escapeHtml(safeUrl(j.url))}" target="_blank" rel="noopener noreferrer">${j.listing_type === 'career_portal' ? 'Portalı Aç' : 'Başvur'}</a>
      </div>
    </div>
  `).join('');
}
async function updateStatus(id, status){
  await fetch('/api/status', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({job_id:id, status})});
  loadJobs();
}
document.getElementById('filterBtn').addEventListener('click', loadJobs);
document.getElementById('list').addEventListener('change', (e) => {
  if (e.target && e.target.classList.contains('status-select')) {
    updateStatus(e.target.dataset.jobId, e.target.value);
  }
});
loadJobs();
</script>
</body>
</html>
"""


def run_dashboard(storage: JobStorage, host: str = "127.0.0.1", port: int = 8080) -> None:
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, payload: dict, code: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                raw = DASHBOARD_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if parsed.path == "/api/jobs":
                qs = parse_qs(parsed.query)
                jobs = storage.list_jobs(
                    status=qs.get("status", [""])[0],
                    category=qs.get("category", [""])[0],
                    search=qs.get("search", [""])[0],
                    availability=qs.get("availability", [""])[0],
                )
                self._send_json({"jobs": jobs, "stats": storage.stats()})
                return
            self._send_json({"error": "Bulunamadı"}, 404)

        def do_POST(self) -> None:
            if self.path == "/api/status":
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                st = body.get("status", "")
                if st not in VALID_STATUSES:
                    self._send_json({"ok": False, "error": "Geçersiz durum"}, 400)
                    return
                ok, msg = storage.update_status(body.get("job_id", ""), st, body.get("notes", ""))
                self._send_json({"ok": ok, "message": msg}, 200 if ok else 404)
                return
            self._send_json({"error": "Bulunamadı"}, 404)

        def log_message(self, format: str, *args) -> None:
            return

    server = HTTPServer((host, port), Handler)
    print(f"Panel çalışıyor: http://{host}:{port} (Durdurmak için Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nPanel kapatıldı.")
