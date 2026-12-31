"""CV becerilerine göre kişiye özel e-posta.

Depo herkese açık olduğu için buradaki beceri, isim ve puan bilgileri dosyaya
veya loga yazılmaz; yalnızca gönderilen e-postada bulunur.
"""
from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Dict, List

from .notifier import _safe_http_url
from .profile_matcher import _contains_phrase, _normalise, score_profile_match

# (CV'deki beceriler, ilan başlığında aranan ifadeler)
FIELDS = (
    (("python", "java", "c#", "c++", "javascript", "typescript", "react", "django", ".net", "sql", "git", "yazılım"),
     ("yazılım", "software", "developer", "geliştirici", "backend", "frontend", "full stack")),
    (("makine öğrenmesi", "machine learning", "derin öğrenme", "deep learning", "yapay zeka", "pytorch",
      "tensorflow", "görüntü işleme", "optimizasyon", "veri analizi"),
     ("yapay zeka", "veri", "data", "machine learning", "görüntü işleme")),
    (("gömülü", "embedded", "stm32", "arduino", "fpga", "vhdl", "pcb", "elektronik", "matlab"),
     ("gömülü", "embedded", "elektronik", "fpga", "donanım")),
    (("docker", "kubernetes", "linux", "devops", "aws", "azure", "ci/cd"),
     ("devops", "sre", "sistem", "bulut", "cloud")),
    (("solidworks", "catia", "ansys", "autocad", "cnc", "imalat"),
     ("mekanik", "imalat", "üretim", "cnc")),
)


def extract_skills(cv_text: str) -> List[str]:
    """CV metninden becerileri çıkarır.

    Web uygulamasıyla aynı katalog (cv-parser.js) ve FIELDS terimleri kullanılır.
    """
    text = _normalise(cv_text)
    if not text:
        return []
    source = (Path(__file__).resolve().parent.parent / "cv-parser.js").read_text(encoding="utf-8")
    catalog = [(name, re.findall(r'"([^"]+)"', aliases))
               for name, aliases in re.findall(r'\["([^"]+)", \[([^\]]*)\]\]', source)]
    catalog += [(term, [term]) for field_skills, _ in FIELDS for term in field_skills]

    found: Dict[str, str] = {}
    for name, aliases in catalog:
        if any(re.search(rf"(?<![\w+#]){re.escape(_normalise(a))}(?![\w+#])", text) for a in aliases):
            found.setdefault(_normalise(name), name)
    return list(found.values())


def extract_name(cv_text: str) -> str:
    """İlk satır 2-4 kelimelik bir ad gibi görünüyorsa döndürür."""
    first = next((line.strip() for line in cv_text.splitlines() if line.strip()), "")
    words = first.split()
    looks_like_name = 2 <= len(words) <= 4 and all(w.isalpha() for w in words)
    return first if looks_like_name and _normalise(first) != "curriculum vitae" else ""


def match(job: Dict, skills: List[str]) -> int:
    """0 = uymuyor. Beceri başlıkta geçiyorsa veya alanı uyuyorsa puan verir."""
    fit = score_profile_match(job, {"skills": skills})
    title = _normalise(job.get("title", ""))
    mine = {_normalise(s) for s in skills}
    score = 40 + 10 * min(len(fit["matched_skills"]), 6) if fit["matched_skills"] else 0
    for field_skills, title_terms in FIELDS:
        common = mine & {_normalise(s) for s in field_skills}
        if common and any(_contains_phrase(title, _normalise(t)) for t in title_terms):
            score = max(score, 40 + 8 * min(len(common), 5))
    return min(score, 100)


def select(jobs: List[Dict], skills: List[str], limit: int) -> List[Dict]:
    """Uyan ilanları yüksek puan üstte olacak şekilde döndürür; arama bağlantılarını atlar."""
    ranked = [{**j, "match": match(j, skills)} for j in jobs if j.get("category") != "platform"]
    ranked = [j for j in ranked if j["match"] > 0]
    ranked.sort(key=lambda j: (j["match"], j.get("score", 0)), reverse=True)
    return ranked[:limit]


def cover_letter(job: Dict, skills: List[str], name: str) -> str:
    return (
        f"Sayın {job.get('company', '')} İşe Alım Ekibi,\n\n"
        f"\"{job.get('title', '')}\" pozisyonu için başvuruyorum. "
        f"Öne çıkan yetkinliklerim: {', '.join(skills[:6])}.\n\n"
        "Deneyimimi bir görüşmede anlatmak isterim. Özgeçmişim ektedir.\n\n"
        f"Saygılarımla,\n{name or '[Ad Soyad]'}"
    )


def build_email(jobs: List[Dict], skills: List[str], name: str) -> str:
    cards = "".join(
        f"""<div style="border:1px solid #e2e8f0;border-radius:12px;padding:14px;margin-bottom:12px;">
  <strong>%{j['match']} · {html.escape(str(j.get('title', '')))}</strong><br>
  <span style="color:#475569;font-size:13px;">{html.escape(str(j.get('company', '')))} · {html.escape(str(j.get('location', '')))}</span>
  <p><a href="{_safe_http_url(j.get('url'))}" style="background:#4f46e5;color:#fff;text-decoration:none;padding:8px 14px;border-radius:8px;">İlanı aç ve başvur</a></p>
  <pre style="white-space:pre-wrap;font-family:inherit;font-size:13px;background:#f8fafc;padding:10px;border-radius:8px;">{html.escape(cover_letter(j, skills, name))}</pre>
</div>"""
        for j in jobs
    )
    return (
        '<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"></head>'
        '<body style="font-family:Segoe UI,Arial,sans-serif;max-width:640px;margin:0 auto;padding:16px;color:#111827;">'
        f"<h2>CV'ne uyan {len(jobs)} yeni ilan</h2>{cards}</body></html>"
    )
