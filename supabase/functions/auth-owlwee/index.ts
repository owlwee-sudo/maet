// Exchanges a one-time "Sign in with owlwee" code for a real Supabase Auth session.
// Set secret:
//   npx supabase secrets set OWLWEE_CLIENT_SECRET=<from Passwords> --project-ref etjrrshffpkjsxppbhpj
// Deploy:
//   npx supabase functions deploy auth-owlwee --no-verify-jwt --project-ref etjrrshffpkjsxppbhpj
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "jsr:@supabase/supabase-js@2";

const PROD_ORIGIN = "https://maet.owlwee.co";
const DEV_ORIGINS = ["http://localhost:5180", "http://127.0.0.1:5180"];
const ROLES = ["user", "tester", "admin"];
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function allowedOrigins(): string[] {
  return Deno.env.get("OWLWEE_ALLOW_DEV") === "true"
    ? [PROD_ORIGIN, ...DEV_ORIGINS]
    : [PROD_ORIGIN];
}

function corsHeaders(req: Request): Record<string, string> {
  const origin = req.headers.get("Origin") ?? "";
  const allowed = allowedOrigins();
  const matched = allowed.includes(origin) ? origin : PROD_ORIGIN;
  return {
    "Access-Control-Allow-Origin": matched,
    "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Vary": "Origin",
  };
}

function json(req: Request, status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      ...corsHeaders(req),
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: corsHeaders(req) });
  }
  if (req.method !== "POST") {
    return json(req, 405, { error: "method_not_allowed" });
  }

  let body: { code?: unknown; code_verifier?: unknown; redirect_uri?: unknown };
  try {
    body = await req.json();
  } catch {
    return json(req, 400, { error: "invalid_request" });
  }

  const code = typeof body.code === "string" ? body.code : "";
  const codeVerifier = typeof body.code_verifier === "string" ? body.code_verifier : "";
  const redirectUri = typeof body.redirect_uri === "string" ? body.redirect_uri : "";
  const allowedRedirects = allowedOrigins().map((o) => `${o}/`);

  if (!code || !codeVerifier || !allowedRedirects.includes(redirectUri)) {
    return json(req, 400, { error: "invalid_request" });
  }

  const clientSecret = Deno.env.get("OWLWEE_CLIENT_SECRET") ?? "";
  if (!clientSecret) {
    return json(req, 500, { error: "not_configured" });
  }

  const owlweeOrigin = Deno.env.get("OWLWEE_ORIGIN") ?? "https://owlwee.co";
  const tokenRes = await fetch(`${owlweeOrigin}/account/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      client_id: "maet",
      client_secret: clientSecret,
      code,
      redirect_uri: redirectUri,
      code_verifier: codeVerifier,
    }),
  });

  if (!tokenRes.ok) {
    // owlwee.co decides who may use maet, and says "access refused: …" when this person may not
    const answer = await tokenRes.json().catch(() => null);
    return String(answer?.error_description ?? "").startsWith("access refused")
      ? json(req, 403, { error: "access_refused" })
      : json(req, 401, { error: "invalid_grant" });
  }

  let identity: { sub?: unknown; email?: unknown; email_verified?: unknown; role?: unknown };
  try {
    identity = await tokenRes.json();
  } catch {
    return json(req, 401, { error: "invalid_grant" });
  }

  const sub = typeof identity.sub === "string" ? identity.sub : "";
  const email = typeof identity.email === "string" ? identity.email : "";
  const emailVerified = typeof identity.email_verified === "boolean" ? identity.email_verified : false;
  // a role this version doesn't know yet gets no extra rights
  const role = typeof identity.role === "string" && ROLES.includes(identity.role) ? identity.role : "user";
  if (!UUID_RE.test(sub) || !email) {
    return json(req, 401, { error: "invalid_grant" });
  }

  const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
  const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "";
  const anonKey = Deno.env.get("SUPABASE_ANON_KEY") ?? "";
  if (!supabaseUrl || !serviceRoleKey || !anonKey) {
    return json(req, 500, { error: "not_configured" });
  }

  const admin = createClient(supabaseUrl, serviceRoleKey, {
    auth: { autoRefreshToken: false, persistSession: false },
  });
  const pub = createClient(supabaseUrl, anonKey, {
    auth: { autoRefreshToken: false, persistSession: false },
  });

  // Never match by raw email: map immutable owlwee sub -> synthetic unique account email.
  const internalEmail = `${sub}@users.owlwee.co`;
  const metadata = { owlwee_email: email, owlwee_sub: sub, email_verified: emailVerified };
  // The role goes only in app_metadata: people can change their own user_metadata.
  const appMeta = { provider: "owlwee", owlwee_sub: sub, role };

  const created = await admin.auth.admin.createUser({
    email: internalEmail,
    email_confirm: true,
    user_metadata: metadata,
    app_metadata: appMeta,
  });
  if (created.error && !/already|exists|registered/i.test(created.error.message)) {
    console.error("createUser failed:", created.error.message);
    return json(req, 500, { error: "auth_failed", step: "create_user" });
  }

  let link = await admin.auth.admin.generateLink({ type: "magiclink", email: internalEmail });
  if (link.error || !link.data?.properties?.hashed_token) {
    console.error("generateLink failed:", link.error?.message ?? "missing token");
    return json(req, 500, { error: "auth_failed", step: "generate_link" });
  }

  const existing = link.data.user;
  const existingMeta = existing?.user_metadata;
  // owlwee.co has just let them in, so a ban from before (owlwee-sync) is over, even if the news hasn't arrived yet
  const banned = Date.parse((existing as { banned_until?: string } | null)?.banned_until ?? "") > Date.now();
  if (
    existing?.id &&
    (!existing.email_confirmed_at || existingMeta?.owlwee_email !== email || existingMeta?.email_verified !== emailVerified ||
      existing.app_metadata?.role !== role || banned)
  ) {
    const updated = await admin.auth.admin.updateUserById(existing.id, {
      email_confirm: true,
      user_metadata: metadata,
      app_metadata: appMeta,
      ban_duration: "none",
    });
    if (updated.error) {
      console.error("updateUserById failed:", updated.error.message);
      return json(req, 500, { error: "auth_failed", step: "update_user" });
    }
    if (!existing.email_confirmed_at) {
      link = await admin.auth.admin.generateLink({ type: "magiclink", email: internalEmail });
      if (link.error || !link.data?.properties?.hashed_token) {
        console.error("generateLink retry failed:", link.error?.message ?? "missing token");
        return json(req, 500, { error: "auth_failed", step: "generate_link" });
      }
    }
  }

  const tokenHash = link.data.properties.hashed_token;
  const otpType = (link.data.properties.verification_type || "magiclink") as "magiclink" | "signup" | "email";
  const verified = await pub.auth.verifyOtp({ type: otpType, token_hash: tokenHash });
  if (verified.error?.code === "user_banned") {   // suspended in the last moment
    return json(req, 403, { error: "access_refused" });
  }
  if (verified.error || !verified.data.session || !verified.data.user) {
    console.error("verifyOtp failed:", otpType, verified.error?.message ?? "missing session");
    return json(req, 500, { error: "auth_failed", step: "verify_otp" });
  }

  return json(req, 200, {
    access_token: verified.data.session.access_token,
    refresh_token: verified.data.session.refresh_token,
    expires_at: verified.data.session.expires_at,
    user: {
      id: verified.data.user.id,
      sub,
      email,
      email_verified: emailVerified,
    },
  });
});
