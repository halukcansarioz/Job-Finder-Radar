(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.JobFinderCloudSync = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";
  const CONFIG_KEY = "is_bulucu_cloud_config_v1";
  const TABLE = "application_backups";
  const MAX_BACKUP_BYTES = 8 * 1024 * 1024;
  const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  function validateConfig(urlValue, keyValue) {
    const url = String(urlValue || "").trim().replace(/\/+$/, "");
    const key = String(keyValue || "").trim();
    let parsed;
    try { parsed = new URL(url); } catch (_) {
      throw new Error("Supabase Project URL geçerli bir URL olmalıdır.");
    }
    const local = ["localhost", "127.0.0.1"].includes(parsed.hostname);
    if (!["https:", "http:"].includes(parsed.protocol) || (!local && parsed.protocol !== "https:")) {
      throw new Error("Supabase adresi HTTPS olmalıdır (localhost geliştirme ortamı hariç).");
    }
    if (parsed.username || parsed.password || parsed.search || parsed.hash || parsed.pathname !== "/") {
      throw new Error("Supabase Project URL yalnızca proje kök adresini içermelidir.");
    }
    if (!key) throw new Error("Supabase publishable/anon key gerekli.");
    if (key.length > 4096) throw new Error("Supabase anahtarı beklenenden uzun.");
    const lower = key.toLowerCase();
    if (lower.startsWith("sb_secret_") || lower.includes("service_role")) {
      throw new Error("Gizli service_role / secret key tarayıcıya konulamaz. Publishable veya anon key kullanın.");
    }
    const segments = key.split(".");
    if (segments.length === 3) {
      try {
        const payload = JSON.parse(root.atob(segments[1].replace(/-/g, "+").replace(/_/g, "/")));
        if (["service_role", "supabase_admin"].includes(String(payload.role || "").toLowerCase())) {
          throw new Error("service_role anahtarı tarayıcıda kullanılamaz. Publishable veya anon key girin.");
        }
      } catch (error) {
        if (error && /service_role/.test(error.message)) throw error;
      }
    }
    return { url, key };
  }

  function create(options) {
    const settings = options || {};
    const storage = settings.storage || root.localStorage;
    const sdk = settings.supabaseSdk || root.supabase;
    if (!storage) throw new Error("Tarayıcı depolama alanı kullanılamıyor.");
    let config = null;
    let client = null;
    try {
      const saved = JSON.parse(storage.getItem(CONFIG_KEY) || "null");
      if (saved) { config = validateConfig(saved.url, saved.key); client = makeClient(); }
    } catch (_) { config = null; client = null; }

    function makeClient() {
      if (!sdk || typeof sdk.createClient !== "function") {
        throw new Error("Supabase JavaScript SDK yüklenemedi. İnternet bağlantınızı kontrol edin.");
      }
      return sdk.createClient(config.url, config.key, {
        auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "pkce" }
      });
    }
    function requireClient() {
      if (!client) throw new Error("Önce Supabase Project URL ve publishable/anon key ayarlarını kaydedin.");
      return client;
    }
    async function requireUser() {
      const active = requireClient();
      const { data, error } = await active.auth.getSession();
      if (error) throw new Error(error.message || "Supabase oturumu okunamadı.");
      if (!data || !data.session || !data.session.user) {
        throw new Error("Bulut işlemi için önce e-posta bağlantısıyla giriş yapın.");
      }
      return { client: active, user: data.session.user };
    }

    return Object.freeze({
      configure(url, key) {
        const next = validateConfig(url, key);
        config = next;
        client = makeClient();
        storage.setItem(CONFIG_KEY, JSON.stringify(config));
        return { url: config.url };
      },
      getConfig() { return config ? { url: config.url, key: config.key } : null; },
      async sendMagicLink(emailValue, redirectTo) {
        const active = requireClient();
        const email = String(emailValue || "").trim();
        if (!EMAIL_PATTERN.test(email)) throw new Error("Geçerli bir e-posta adresi girin.");
        const redirect = new URL(String(redirectTo || (root.location && root.location.href) || ""));
        if (!["https:", "http:"].includes(redirect.protocol)) throw new Error("Giriş dönüş adresi geçersiz.");
        const { error } = await active.auth.signInWithOtp({ email, options: { emailRedirectTo: redirect.href } });
        if (error) throw new Error(error.message || "Giriş bağlantısı gönderilemedi.");
        return true;
      },
      async getSession() {
        const { data, error } = await requireClient().auth.getSession();
        if (error) throw new Error(error.message || "Supabase oturumu okunamadı.");
        return data && data.session ? data.session : null;
      },
      onAuthStateChange(callback) {
        const { data, error } = requireClient().auth.onAuthStateChange((event, session) => {
          if (typeof callback === "function") callback(event, session || null);
        });
        if (error) throw new Error(error.message || "Supabase oturumu dinlenemedi.");
        return data && data.subscription ? data.subscription : { unsubscribe() {} };
      },
      async saveBackup(backup) {
        const { client: active, user } = await requireUser();
        if (!backup || typeof backup !== "object" || Array.isArray(backup)) throw new Error("Buluta gönderilecek yedek geçerli bir nesne olmalıdır.");
        if (new TextEncoder().encode(JSON.stringify(backup)).length > MAX_BACKUP_BYTES) throw new Error("Bulut yedeği 8 MB sınırını aşıyor.");
        const updatedAt = new Date().toISOString();
        const { error } = await active.from(TABLE).upsert({
          user_id: user.id, backup, updated_at: updatedAt
        }, { onConflict: "user_id" });
        if (error) throw new Error(error.message || "Bulut yedeği kaydedilemedi.");
        return { updatedAt };
      },
      async restoreBackup() {
        const { client: active, user } = await requireUser();
        const { data, error } = await active.from(TABLE)
          .select("backup, updated_at").eq("user_id", user.id).maybeSingle();
        if (error) throw new Error(error.message || "Bulut yedeği okunamadı.");
        if (!data) return null;
        if (!data.backup || typeof data.backup !== "object" || Array.isArray(data.backup)) {
          throw new Error("Buluttaki yedek biçimi geçerli değil.");
        }
        return { backup: data.backup, updatedAt: data.updated_at || "" };
      },
      async signOut() {
        const { error } = await requireClient().auth.signOut();
        if (error) throw new Error(error.message || "Supabase oturumu kapatılamadı.");
        return true;
      }
    });
  }
  return Object.freeze({ CONFIG_KEY, TABLE, MAX_BACKUP_BYTES, validateConfig, create });
});
