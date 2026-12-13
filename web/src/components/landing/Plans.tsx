import { apiUrl } from "@/lib/server-api";

/** Whether Pro is on sale and custom domains are on: the API's own flags (the ones /upgrade and
 * Settings use), refreshed daily: they only change with the API's env, and every API deploy
 * rebuilds this page too (.github/workflows/vercel.yml). Read once at build, after the API is live. */
async function flags(): Promise<{ billing: boolean; domains: boolean }> {
  try {
    const res = await fetch(`${apiUrl()}/health`, { next: { revalidate: 86400 }, signal: AbortSignal.timeout(10_000) });
    const body = res.ok ? await res.json() : {};
    return { billing: body.billing === true, domains: body.domains === true };
  } catch {
    return { billing: false, domains: false }; // API unreachable (e.g. at build time): never claim either
  }
}

export async function Plans() {
  const { billing: live, domains } = await flags();
  return (
    <section className="wrap plans" id="plans">
      <h2>Free to build. Pay when it’s your business.</h2>
      <p className="sub">
        {live ? "Both plans are live. Pro bills through Razorpay, in test mode on this portfolio build." : "Free is open today. Pro is coming soon, billed through Razorpay."}
      </p>
      <div className="tiers">
        <div className="tier"><h3>Free</h3><div className="price">₹0</div><ul><li>Three sites</li><li>Six templates, ten section types</li><li>Your own Pagecraft address</li>{domains && <li>Your own domain, with HTTPS</li>}<li>Download your site as plain files, or import one</li><li>Small “Made with Pagecraft” badge</li></ul><a className="btn btn-line" href="/sign-up">Create an account</a></div>
        <div className="tier pro"><h3>Pro</h3><div className="price">₹299 <small>/ month</small></div><ul><li>Twenty sites</li><li>No badge</li><li>Premium templates</li></ul><p className="later">{live ? "Upgrade from your dashboard. Test mode: no real money moves." : "Coming soon. The premium templates are open to preview now."}</p></div>
      </div>
    </section>
  );
}
