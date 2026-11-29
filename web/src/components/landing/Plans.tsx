import { apiUrl } from "@/lib/server-api";

/** Whether Pro is on sale: the API's own flag (the one /upgrade uses), refreshed every 5 minutes. */
async function billingOn(): Promise<boolean> {
  try {
    const res = await fetch(`${apiUrl()}/health`, { next: { revalidate: 300 }, signal: AbortSignal.timeout(3000) });
    return res.ok && (await res.json()).billing === true;
  } catch {
    return false; // API unreachable (e.g. at build time): never claim Pro is live
  }
}

export async function Plans() {
  const live = await billingOn();
  return (
    <section className="wrap plans" id="plans">
      <h2>Free to build. Pay when it’s your business.</h2>
      <p className="sub">
        {live ? "Both plans are live. Pro bills through Razorpay, in test mode on this portfolio build." : "Free is open today. Pro is coming soon, billed through Razorpay."}
      </p>
      <div className="tiers">
        <div className="tier"><h3>Free</h3><div className="price">₹0</div><ul><li>Three sites</li><li>Six templates, ten section types</li><li>Your own Pagecraft address</li><li>Small “Made with Pagecraft” badge</li></ul><a className="btn btn-line" href="/sign-up">Create an account</a></div>
        <div className="tier pro"><h3>Pro</h3><div className="price">₹299 <small>/ month</small></div><ul><li>Twenty sites</li><li>No badge</li><li>Premium templates</li><li>Custom domains (next release)</li></ul><p className="later">{live ? "Upgrade from your dashboard. Test mode: no real money moves." : "Coming soon. The premium templates are open to preview now."}</p></div>
      </div>
    </section>
  );
}
