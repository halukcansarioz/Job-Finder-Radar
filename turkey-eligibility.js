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

  const RESIDENCE_ACTIONS = [
    "must be based in", "must be located in", "must reside in", "must live in",
    "must be resident in", "candidates must be in", "applicants must be in",
    "only applicants from", "only open to residents of", "remote within"
  ];
  const WORK_AUTH_ACTIONS = [
    "authorized to work in", "authorised to work in", "work authorization in",
    "work authorisation in", "right to work in", "eligible to work in",
    "employment authorization in", "employment authorisation in",
    "must have authorization to work in", "must have authorisation to work in",
    "must have the right to work in", "must be eligible to work in",
    "must hold a work permit in", "must have a valid work permit in"
  ];

  function countryFromDescription(description, actions) {
    const text = normalize(description);
    if (!text) return null;
    const action = "(?:" + actions.map(escapeRegex).join("|") + ")";
    for (const [name, aliases] of COUNTRIES) {
      for (const alias of aliases) {
        const escaped = escapeRegex(normalize(alias)).replace(/\s+/g, "\\s+");
        const pattern = new RegExp("\\b" + action + "\\s+(?:the\\s+)?" + escaped + "(?:\\b|$)", "i");
        if (pattern.test(text)) return name;
      }
    }
    return null;
  }

  function restrictedCountryFromDescription(description) {
    return countryFromDescription(description, RESIDENCE_ACTIONS);
  }

  function workAuthorizationCountryFromDescription(description) {
    return countryFromDescription(description, WORK_AUTH_ACTIONS);
  }

  function labelledLocationCountryFromDescription(description) {
    const text = normalize(description);
    if (!text) return null;
    const labels = "(?:job location|work location|remote location|location)";
    for (const [name, aliases] of COUNTRIES) {
      for (const alias of aliases) {
        const escaped = escapeRegex(normalize(alias)).replace(/\s+/g, "\\s+");
        const pattern = new RegExp("\\b" + labels + "\\s+(?:remote\\s+)?(?:in\\s+)?" + escaped + "(?:\\b|$)", "i");
        if (pattern.test(text)) return name;
      }
    }
    return null;
  }

  function hasNoSponsorshipSignal(description) {
    const text = normalize(description);
    if (!text) return false;
    const patterns = [
      /\b(?:visa|work|immigration) sponsorship (?:is )?(?:not available|unavailable|not provided|not offered|not supported)\b/,
      /\bno (?:visa|work|immigration) sponsorship (?:is )?(?:available|provided|offered)\b/,
      /\b(?:we|our company|the company|employer|this role|this position) (?:do not|don t|does not|doesn t|cannot|can t|will not|won t) (?:provide|offer|support|sponsor)(?: \w+){0,3} (?:visa|work|immigration)? ?sponsorship\b/,
      /\b(?:unable|not able) to (?:provide|offer|support|sponsor)(?: \w+){0,3} (?:visa|work|immigration)? ?sponsorship\b/,
      /\b(?:we|our company|the company|employer|this role|this position) (?:do not|don t|does not|doesn t|cannot|can t|will not|won t) sponsor(?: \w+){0,3} visas?\b/,
      /\b(?:unable|not able) to sponsor(?: \w+){0,3} visas?\b/,
      /\bmust not require (?:visa )?sponsorship\b/,
      /\bmust (?:already )?(?:have|hold) (?:a )?(?:valid |current |existing )?(?:work authorization|work authorisation|work permit|right to work)\b/
    ];
    return patterns.some(pattern => pattern.test(text));
  }
  function locationRestriction(location) {
    const patterns = [
      [/\b(?:us|usa|united states|united states of america)\s+only\b/, "United States"],
      [/\b(?:uk|united kingdom|great britain)\s+only\b/, "United Kingdom"],
      [/\bcanada\s+only\b/, "Canada"], [/\baustralia\s+only\b/, "Australia"],
      [/\b(?:eu|european union)\s+only\b/, "European Union"],
      [/\b(?:eea|european economic area)\s+only\b/, "European Economic Area"],
      [/\bnorth america(?:n)?\s+only\b/, "North America"],
      [/\b(?:remote|based|located|within|in)\s+(?:the )?(?:us|usa)\b/, "United States"],
      [/\b(?:remote|based|located|within|in)\s+(?:the )?(?:uk)\b/, "United Kingdom"]
    ];
    for (const [pattern, region] of patterns) {
      if (pattern.test(location)) return region;
    }

    const exactCountry = findCountry(location);
    if (exactCountry && exactCountry !== "Turkey") return exactCountry;

    // The location field can include a country as part of "Remote - Country".
    // Ignore two-letter aliases here to avoid matching ordinary words.
    for (const [name, aliases] of COUNTRIES) {
      if (name === "Turkey") continue;
      for (const alias of aliases) {
        const normalizedAlias = normalize(alias);
        if (normalizedAlias.length < 3) continue;
        const escaped = escapeRegex(normalizedAlias).replace(/\s+/g, "\\s+");
        if (new RegExp("(?:^|\\s)" + escaped + "(?:$|\\s)", "i").test(location)) {
          return name;
        }
      }
    }
    return null;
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

    const residenceCountry = restrictedCountryFromDescription(summary);
    const descriptionLocationCountry = labelledLocationCountryFromDescription(summary);
    const workAuthorizationCountry = workAuthorizationCountryFromDescription(summary);
    const locationCountryRestriction = locationRestriction(location);
    const locationTurkey = /\b(?:turkey|turkiye)\b/.test(location) ||
      TURKEY_CITIES.some(city => new RegExp("(?:^| )" + city + "(?:$| )").test(location));
    const locationWorldwide = [
      /\bworldwide\b/, /\banywhere\b/, /\bglobal\b/, /\ball countries\b/,
      /\bwork from anywhere\b/, /\bremote worldwide\b/, /\bremote globally\b/
    ].some(pattern => pattern.test(location));

    // Contradictory source fields are not resolved by guessing.
    if ((residenceCountry === "Turkey" || descriptionLocationCountry === "Turkey") && locationCountryRestriction) {
      return verify("Konum alanı başka bir ülkeyi sınırlandırırken açıklama Türkiye'yi belirtiyor; işveren sayfasında doğrula.");
    }
    if ((residenceCountry && residenceCountry !== "Turkey" && locationCountryRestriction &&
         residenceCountry !== locationCountryRestriction) ||
        (descriptionLocationCountry && locationCountryRestriction &&
         descriptionLocationCountry !== locationCountryRestriction)) {
      return verify("Konum alanı ile açıklamadaki ülke konumu farklı görünüyor; işveren sayfasından doğrula.");
    }
    if ((residenceCountry && residenceCountry !== "Turkey" && (locationTurkey || locationWorldwide)) ||
        (descriptionLocationCountry && descriptionLocationCountry !== "Turkey" && (locationTurkey || locationWorldwide))) {
      return verify("Konum alanı Türkiye/worldwide derken açıklama başka bir ülkede konum belirtiyor; işveren sayfasında doğrula.");
    }

    // Explicit geographic limits are stronger than generic sponsorship wording.
    if (locationCountryRestriction) {
      return restricted(locationCountryRestriction, 'İlanın konum alanı "' + locationRaw + '" olarak sınırlandırılmış; Türkiye kapsamı doğrulanamıyor.');
    }
    if (descriptionLocationCountry && descriptionLocationCountry !== "Turkey") {
      return restricted(descriptionLocationCountry, "İlan açıklamasındaki konum alanında " + descriptionLocationCountry + " açıkça belirtilmiş.");
    }
    if (residenceCountry && residenceCountry !== "Turkey") {
      return restricted(residenceCountry, "İlan açıklamasında " + residenceCountry + " konumunda bulunma/ikamet etme şartı açıkça belirtilmiş.");
    }

    // Work-authorisation language is a condition to verify, not proof of a legal outcome.
    if (workAuthorizationCountry) {
      return verify("İlan, " + workAuthorizationCountry + " için mevcut çalışma hakkı/izni şartı belirtiyor. Bu şartın durumuna ve işverenin uzaktan istihdam politikasına başvuru sayfasında bak.");
    }
    if (hasNoSponsorshipSignal(summary)) {
      return verify("İlan vize/çalışma izni sponsorluğu sunulmadığını veya mevcut çalışma izni gerektiğini belirtiyor; Türkiye'den başvuru koşulunu işverenle doğrula.");
    }

    if (residenceCountry === "Turkey" || descriptionLocationCountry === "Turkey") {
      return eligible("İlan açıklamasında Türkiye konumu açıkça belirtilmiş.");
    }
    if (locationTurkey) {
      return eligible("İlanın konum alanında Türkiye veya Türkiye'deki bir şehir (" + locationRaw + ") belirtilmiş. İşveren koşullarını yine de kontrol et.");
    }
    if (locationWorldwide) {
      return eligible("İlanın konum alanı worldwide/anywhere/global ifadesi içeriyor; çalışma izni koşulu ayrıca kontrol edilmeli.");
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
