export function Plans() {
  return (
    <section className="wrap plans" id="plans">
      <h2>Free to build. Pay when it’s your business.</h2>
      <p className="sub">Both plans are live. Pro bills through Razorpay, in test mode on this portfolio build.</p>
      <div className="tiers">
        <div className="tier"><h3>Free</h3><div className="price">₹0</div><ul><li>Three sites</li><li>Six templates, ten section types</li><li>Your own Pagecraft address</li><li>Small “Made with Pagecraft” badge</li></ul><a className="btn btn-line" href="/sign-up">Create an account</a></div>
        <div className="tier pro"><h3>Pro</h3><div className="price">₹299 <small>/ month</small></div><ul><li>Twenty sites and collaborators</li><li>No badge</li><li>Premium templates</li><li>Custom domains (next release)</li></ul><p className="later">Upgrade from your dashboard. Test mode: no real money moves.</p></div>
      </div>
    </section>
  );
}
