(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.TurkeyEligibility = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const COUNTRIES = [
    ["United States", ["united states of america", "united states", "usa", "us"]],
    ["United Kingdom", ["united kingdom", "great britain", "britain", "uk"]],
    ["Canada", ["canada"]], ["Australia", ["australia"]],
    ["New Zealand", ["new zealand", "nz"]], ["France", ["france"]],
    ["Germany", ["germany"]], ["Ireland", ["ireland"]],
    ["Netherlands", ["netherlands", "the netherlands", "holland"]],
    ["Belgium", ["belgium"]], ["Switzerland", ["switzerland"]],
    ["Austria", ["austria"]], ["Spain", ["spain"]], ["Italy", ["italy"]],
    ["Portugal", ["portugal"]], ["Sweden", ["sweden"]], ["Norway", ["norway"]],
    ["Denmark", ["denmark"]], ["Finland", ["finland"]], ["Poland", ["poland"]],
    ["Romania", ["romania"]], ["Bulgaria", ["bulgaria"]], ["Greece", ["greece"]],
    ["Czechia", ["czechia", "czech republic"]], ["Hungary", ["hungary"]],
    ["Slovakia", ["slovakia"]], ["Slovenia", ["slovenia"]], ["Croatia", ["croatia"]],
    ["Estonia", ["estonia"]], ["Latvia", ["latvia"]], ["Lithuania", ["lithuania"]],
    ["Luxembourg", ["luxembourg"]], ["India", ["india"]], ["Singapore", ["singapore"]],
    ["Japan", ["japan"]], ["South Korea", ["south korea", "republic of korea"]],
    ["China", ["china"]], ["Hong Kong", ["hong kong"]], ["Brazil", ["brazil"]],
    ["Mexico", ["mexico"]], ["Argentina", ["argentina"]], ["Chile", ["chile"]],
    ["Colombia", ["colombia"]], ["South Africa", ["south africa"]],
    ["Israel", ["israel"]], ["United Arab Emirates", ["united arab emirates", "uae"]],
    ["Saudi Arabia", ["saudi arabia"]], ["Egypt", ["egypt"]],
    ["Turkey", ["turkey", "turkiye"]]
  ];

  const TURKEY_CITIES = [
    "adana", "adiyaman", "afyonkarahisar", "agri", "amasya", "ankara", "antalya",
    "artvin", "aydin", "balikesir", "bilecik", "bingol", "bitlis", "bolu",
    "burdur", "bursa", "canakkale", "cankiri", "corum", "denizli", "diyarbakir",
    "edirne", "elazig", "erzincan", "erzurum", "eskisehir", "gaziantep",
    "giresun", "gumushane", "hakkari", "hatay", "isparta", "mersin", "istanbul",
    "izmir", "kars", "kastamonu", "kayseri", "kirklareli", "kirsehir", "kocaeli",
    "konya", "kutahya", "malatya", "manisa", "kahramanmaras", "mardin", "mugla",
    "mus", "nevsehir", "nigde", "ordu", "rize", "sakarya", "samsun", "siirt",
    "sinop", "sivas", "tekirdag", "tokat", "trabzon", "tunceli", "sanliurfa",
    "usak", "van", "yozgat", "zonguldak", "aksaray", "bayburt", "karaman",
    "kirikkale", "batman", "sirnak", "bartin", "ardahan", "igdir", "yalova",
    "karabuk", "kilis", "osmaniye", "duzce"
  ];

  function normalize(value) {
    return String(value || "")
      .replace(/İ/g, "i").replace(/I/g, "ı").toLowerCase()
      .normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
      .replace(/ı/g, "i").replace(/[^a-z0-9]+/g, " ")
      .replace(/\s+/g, " ").trim();
  }

  function escapeRegex(value) {
    return value.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
  }

  const COUNTRY_LOOKUP = new Map();
  for (const [name, aliases] of COUNTRIES) {
    for (const alias of aliases) COUNTRY_LOOKUP.set(normalize(alias), name);
  }

  function findCountry(value) {
    const key = normalize(value);
    return key ? (COUNTRY_LOOKUP.get(key) || null) : null;
  }

  function restrictedCountryFromDescription(description) {
    const text = normalize(description);
    if (!text) return null;
    const action = "(?:must be based in|must be located in|must reside in|must live in|must be resident in|candidates must be in|applicants must be in|only applicants from|only open to residents of|remote within|authorized to work in|authorised to work in|work authorization in|right to work in)";
    for (const [name, aliases] of COUNTRIES) {
      for (const alias of aliases) {
        const escaped = escapeRegex(alias).replace(/\s+/g, "\\s+");
        const pattern = new RegExp("\\b" + action + "\\s+(?:the\\s+)?" + escaped + "(?:\\b|$)", "i");
        if (pattern.test(text)) return name;
      }
    }
    return null;
  }

  function locationRestriction(location) {
    const patterns = [
      [/\b(?:us|usa|united states|united states of america)\s+only\b/, "United States"],
      [/\b(?:uk|united kingdom|great britain)\s+only\b/, "United Kingdom"],
      [/\bcanada\s+only\b/, "Canada"], [/\baustralia\s+only\b/, "Australia"],
      [/\b(?:eu|european union)\s+only\b/, "European Union"],
      [/\b(?:eea|european economic area)\s+only\b/, "European Economic Area"],
      [/\bnorth america(?:n)?\s+only\b/, "North America"]
    ];
    for (const [pattern, region] of patterns) {
      if (pattern.test(location)) return region;
    }
    const country = findCountry(location);
    return country && country !== "Turkey" ? country : null;
  }

  function classify(job) {
    const item = job && typeof job === "object" ? job : {};
    const locationRaw = String(item.location || "").trim();
    const location = normalize(locationRaw);
    const summary = String(item.summary || "");
    const eligible = reason => ({
      status: "eligible", label: "Konum: Türkiye / worldwide", reason
    });
    const restricted = (country, reason) => ({
      status: "restricted", label: "Türkiye konum kısıtı",
      reason: reason || "İlanın konum alanı " + country + " ile sınırlı görünüyor."
    });
    const verify = reason => ({
      status: "verify", label: "Ülke koşulunu doğrula",
      reason: reason || "İlan, Türkiye'den çalışmaya açık olduğunu açıkça belirtmiyor."
    });

    const descriptionCountry = restrictedCountryFromDescription(summary);
    const locationCountryRestriction = locationRestriction(location);
    const locationTurkey = /\b(?:turkey|turkiye)\b/.test(location) ||
      TURKEY_CITIES.some(city => new RegExp("(?:^| )" + city + "(?:$| )").test(location));
    const locationWorldwide = [
      /\bworldwide\b/, /\banywhere\b/, /\bglobal\b/, /\ball countries\b/,
      /\bwork from anywhere\b/, /\bremote worldwide\b/, /\bremote globally\b/
    ].some(pattern => pattern.test(location));

    // Contradictory source fields are not resolved by guessing.
    if (descriptionCountry === "Turkey" && locationCountryRestriction) {
      return verify("Konum alanı başka bir ülkeyi sınırlandırırken açıklama Türkiye'yi belirtiyor; işveren sayfasında doğrula.");
    }
    if (descriptionCountry && descriptionCountry !== "Turkey" && (locationTurkey || locationWorldwide)) {
      return verify("Konum alanı Türkiye/worldwide derken açıklama başka bir ülkeyle sınırlama getiriyor; işveren sayfasında doğrula.");
    }

    if (descriptionCountry === "Turkey") {
      return eligible("İlan açıklaması Türkiye'de ikamet veya çalışma koşulunu açıkça belirtiyor.");
    }
    if (descriptionCountry && descriptionCountry !== "Turkey") {
      return restricted(descriptionCountry, "İlan açıklamasında " + descriptionCountry + " konumunda bulunma veya çalışma izni şartı açıkça belirtilmiş.");
    }
    if (locationTurkey) {
      return eligible("İlanın konum alanında Türkiye veya Türkiye'deki bir şehir (" + locationRaw + ") belirtilmiş. İşveren koşullarını yine de kontrol et.");
    }
    if (locationWorldwide) {
      return eligible("İlanın konum alanı worldwide/anywhere/global ifadesi içeriyor; çalışma izni koşulu ayrıca kontrol edilmeli.");
    }
    if (locationCountryRestriction) {
      return restricted(locationCountryRestriction, 'İlanın konum alanı "' + locationRaw + '" olarak sınırlandırılmış; Türkiye kapsamı doğrulanamıyor.');
    }
    if (location === "europe" || location === "emea" || location === "asia" ||
        location === "europe middle east and africa" || location === "north america") {
      return verify('İlanın konum alanı "' + locationRaw + '" gibi geniş bir bölge belirtiyor; Türkiye kapsamını işveren sayfasından doğrula.');
    }
    return verify(locationRaw
      ? 'İlanın konum alanı "' + locationRaw + '" olarak belirtilmiş; Türkiye konumundan çalışmaya izin verilip verilmediği net değil.'
      : "İlan Türkiye'den uzaktan çalışmaya veya başvuruya uygun olduğunu açıkça belirtmiyor.");
  }

  return Object.freeze({ normalize, findCountry, classify });
});
