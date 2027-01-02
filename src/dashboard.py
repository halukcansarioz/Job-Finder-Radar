from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from urllib.parse import parse_qs, urlparse, urlsplit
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


MAX_STATUS_BODY_BYTES = 16_384
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost"}


def _is_local_host_header(value: str, port: int) -> bool:
    """Accept only an explicit loopback host and the port serving this dashboard."""
    try:
        parsed = urlsplit("http://" + str(value or "").strip())
        return (
            parsed.hostname in LOCAL_HOSTNAMES
            and parsed.port == port
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def _is_local_origin(value: str, port: int) -> bool:
    """Allow same-origin browser requests from either supported loopback hostname."""
    try:
        parsed = urlsplit(str(value or "").strip())
        return (
            parsed.scheme == "http"
            and parsed.hostname in LOCAL_HOSTNAMES
            and parsed.port == port
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def create_dashboard_handler(storage: JobStorage):
    """Create an HTTP handler bound to one local JobStorage instance."""
    class Handler(BaseHTTPRequestHandler):
        def _send_security_headers(self) -> None:
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")

        def _send_json(self, payload: dict, code: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(raw)

        def _has_safe_host(self) -> bool:
            return _is_local_host_header(
                self.headers.get("Host", ""),
                self.server.server_port,
            )

        def do_GET(self) -> None:
            if not self._has_safe_host():
                self._send_json({"error": "Yalnızca yerel panel adresi kabul edilir."}, 403)
                return

            parsed = urlparse(self.path)
            if parsed.path == "/":
                raw = DASHBOARD_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self._send_security_headers()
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
            if not self._has_safe_host():
                self._send_json({"ok": False, "error": "Yalnızca yerel panel adresi kabul edilir."}, 403)
                return

            origin = self.headers.get("Origin")
            if origin and not _is_local_origin(origin, self.server.server_port):
                self._send_json({"ok": False, "error": "Bu kaynaktan gelen istek kabul edilmiyor."}, 403)
                return

            content_type = self.headers.get("Content-Type", "")
            media_type = content_type.split(";", 1)[0].strip().lower()
            if media_type != "application/json":
                self._send_json({"ok": False, "error": "Content-Type application/json olmalıdır."}, 415)
                return

            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                self._send_json({"ok": False, "error": "Content-Length başlığı gerekli."}, 411)
                return
            try:
                length = int(raw_length)
            except ValueError:
                self._send_json({"ok": False, "error": "Geçersiz Content-Length başlığı."}, 400)
                return
            if length < 1:
                self._send_json({"ok": False, "error": "İstek gövdesi boş olamaz."}, 400)
                return
            if length > MAX_STATUS_BODY_BYTES:
                self._send_json({"ok": False, "error": "İstek boyutu sınırı aşıldı."}, 413)
                return

            raw_body = self.rfile.read(length)
            if len(raw_body) != length:
                self._send_json({"ok": False, "error": "İstek gövdesi tamamlanamadı."}, 400)
                return
            try:
                body = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json({"ok": False, "error": "Geçerli JSON gönderilmelidir."}, 400)
                return
            if not isinstance(body, dict):
                self._send_json({"ok": False, "error": "İstek gövdesi JSON nesnesi olmalıdır."}, 400)
                return

            job_id = body.get("job_id")
            status = body.get("status")
            notes = body.get("notes")
            if not isinstance(job_id, str) or not job_id.strip() or len(job_id) > 180:
                self._send_json({"ok": False, "error": "Geçerli bir ilan kimliği gerekli."}, 400)
                return
            if not isinstance(status, str) or status not in VALID_STATUSES:
                self._send_json({"ok": False, "error": "Geçersiz başvuru durumu."}, 400)
                return
            if notes is not None and (not isinstance(notes, str) or len(notes) > 5000):
                self._send_json({"ok": False, "error": "Not alanı metin olmalı ve 5000 karakteri aşmamalıdır."}, 400)
                return

            ok, message = storage.update_status(job_id.strip(), status, notes)
            self._send_json(
                {"ok": ok, "message": message},
                200 if ok else 404,
            )

        def log_message(self, format: str, *args) -> None:
            return

    return Handler


def run_dashboard(storage: JobStorage, host: str = "127.0.0.1", port: int = 8080) -> None:
    if host not in LOCAL_HOSTNAMES:
        raise ValueError("Güvenlik için yerel panel yalnızca localhost üzerinde çalışabilir.")
    if not 1 <= int(port) <= 65535:
        raise ValueError("Panel portu 1-65535 arasında olmalıdır.")

    server = HTTPServer((host, int(port)), create_dashboard_handler(storage))
    print(f"Panel çalışıyor: http://{host}:{port} (Durdurmak için Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\\nPanel kapatıldı.")
    finally:
        server.server_close()
