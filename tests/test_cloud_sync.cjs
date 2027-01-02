const test = require("node:test");
const assert = require("node:assert/strict");
const CloudSync = require("../cloud-sync.js");
const fs = require("node:fs");
const path = require("node:path");
const indexHtml = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");

function memoryStorage() {
  const values = new Map();
  return {
    getItem: key => values.has(key) ? values.get(key) : null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: key => values.delete(key)
  };
}

function fakeSdk(session) {
  const state = { created: null, otp: null, upsert: null, select: null, signOut: 0, backup: null, authCallback: null, getSessionCalls: 0 };
  const client = {
    auth: {
      getSession: async () => { state.getSessionCalls++; return { data: { session: session.value }, error: null }; },
      signInWithOtp: async value => { state.otp = value; return { error: null }; },
      signOut: async () => { state.signOut++; return { error: null }; },
      onAuthStateChange: callback => { state.authCallback = callback; return { data: { subscription: { unsubscribe() {} } }, error: null }; }
    },
    from: table => ({
      upsert: async (row, options) => { state.upsert = { table, row, options }; return { error: null }; },
      select: columns => ({
        eq: (column, value) => ({
          maybeSingle: async () => {
            state.select = { table, columns, column, value };
            return { data: state.backup, error: null };
          }
        })
      })
    })
  };
  return { state, sdk: { createClient: (url, key, options) => {
    state.created = { url, key, options }; return client;
  } } };
}

test("validates HTTPS project URL and refuses service-role keys", () => {
  assert.throws(() => CloudSync.validateConfig("javascript:alert(1)", "anon"), /HTTPS/);
  assert.throws(() => CloudSync.validateConfig("https://demo.supabase.co/path", "anon"), /kök adres/);
  assert.throws(() => CloudSync.validateConfig("https://demo.supabase.co", "sb_secret_test"), /service_role|secret key/);
  assert.deepEqual(CloudSync.validateConfig("https://demo.supabase.co/", "sb_publishable_test"), {
    url: "https://demo.supabase.co", key: "sb_publishable_test"
  });
});

test("detects legacy JWT service_role keys", () => {
  const payload = Buffer.from(JSON.stringify({ role: "service_role" })).toString("base64url");
  assert.throws(() => CloudSync.validateConfig("https://demo.supabase.co", "header." + payload + ".signature"), /service_role/);
});

test("configures a persistent PKCE browser session", () => {
  const storage = memoryStorage();
  const fake = fakeSdk({ value: null });
  const service = CloudSync.create({ storage, supabaseSdk: fake.sdk });
  service.configure("https://demo.supabase.co/", "sb_publishable_key");
  assert.equal(fake.state.created.url, "https://demo.supabase.co");
  assert.equal(fake.state.created.options.auth.persistSession, true);
  assert.equal(fake.state.created.options.auth.flowType, "pkce");
  assert.equal(JSON.parse(storage.getItem(CloudSync.CONFIG_KEY)).key, "sb_publishable_key");
});

test("forwards the auth event session without requesting another session", () => {
  const fake = fakeSdk({ value: null });
  const service = CloudSync.create({ storage: memoryStorage(), supabaseSdk: fake.sdk });
  service.configure("https://demo.supabase.co", "anon_key");
  let received = null;
  service.onAuthStateChange((event, session) => { received = { event, session }; });
  const eventSession = { user: { id: "user-123" }, access_token: "token" };
  fake.state.authCallback("SIGNED_IN", eventSession);
  assert.equal(received.event, "SIGNED_IN");
  assert.equal(received.session, eventSession);
  assert.equal(fake.state.getSessionCalls, 0);
});

test("the UI uses the auth event session instead of calling getSession inside the listener", () => {
  assert.match(indexHtml, /async function refreshCloudSession\\(eventSession,fromAuthEvent\\)/);
  assert.match(indexHtml, /const session=fromAuthEvent\\?eventSession:await cloudSync\\.getSession\\(\\),signedIn=/);
  assert.match(indexHtml, /cloudSync\\.onAuthStateChange\\(\\(_event,session\\)=>\\{refreshCloudSession\\(session,true\\);\\}\\)/);
});

test("sends an email magic link to the configured return URL", async () => {
  const fake = fakeSdk({ value: null });
  const service = CloudSync.create({ storage: memoryStorage(), supabaseSdk: fake.sdk });
  service.configure("https://demo.supabase.co", "anon_key");
  await service.sendMagicLink("ada@example.com", "https://example.com/app/");
  assert.equal(fake.state.otp.email, "ada@example.com");
  assert.equal(fake.state.otp.options.emailRedirectTo, "https://example.com/app/");
  await assert.rejects(service.sendMagicLink("bad-email", "https://example.com/"), /e-posta/);
});

test("requires authentication before saving or restoring backups", async () => {
  const fake = fakeSdk({ value: null });
  const service = CloudSync.create({ storage: memoryStorage(), supabaseSdk: fake.sdk });
  service.configure("https://demo.supabase.co", "anon_key");
  await assert.rejects(service.saveBackup({ format: "backup" }), /giriş yapın/);
  await assert.rejects(service.restoreBackup(), /giriş yapın/);
});

test("saves only under the active user's identifier", async () => {
  const fake = fakeSdk({ value: { user: { id: "user-123" } } });
  const service = CloudSync.create({ storage: memoryStorage(), supabaseSdk: fake.sdk });
  service.configure("https://demo.supabase.co", "anon_key");
  const result = await service.saveBackup({ format: "backup", version: 1 });
  assert.equal(fake.state.upsert.table, "application_backups");
  assert.equal(fake.state.upsert.row.user_id, "user-123");
  assert.deepEqual(fake.state.upsert.row.backup, { format: "backup", version: 1 });
  assert.equal(fake.state.upsert.options.onConflict, "user_id");
  assert.ok(result.updatedAt);
});

test("loads only the current user's backup row", async () => {
  const fake = fakeSdk({ value: { user: { id: "owner-456" } } });
  fake.state.backup = { backup: { format: "backup" }, updated_at: "2027-01-02T12:00:00Z" };
  const service = CloudSync.create({ storage: memoryStorage(), supabaseSdk: fake.sdk });
  service.configure("https://demo.supabase.co", "anon_key");
  const result = await service.restoreBackup();
  assert.deepEqual(fake.state.select, {
    table: "application_backups", columns: "backup, updated_at", column: "user_id", value: "owner-456"
  });
  assert.deepEqual(result.backup, { format: "backup" });
});

test("returns null if the authenticated user has no backup", async () => {
  const fake = fakeSdk({ value: { user: { id: "empty-user" } } });
  const service = CloudSync.create({ storage: memoryStorage(), supabaseSdk: fake.sdk });
  service.configure("https://demo.supabase.co", "anon_key");
  assert.equal(await service.restoreBackup(), null);
});
