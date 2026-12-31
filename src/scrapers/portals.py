from typing import Dict, List
from urllib.parse import quote_plus


def build_search_links(watchlists: List[Dict], keywords: List[str]) -> List[Dict]:
    """Platformlar için hazır arama bağlantıları. Bunlar ilan değildir, raporun altında listelenir."""
    return [
        {
            "name": p["name"],
            "links": [(kw, p["query_template"].format(keyword=quote_plus(kw))) for kw in keywords],
        }
        for p in watchlists
    ]
