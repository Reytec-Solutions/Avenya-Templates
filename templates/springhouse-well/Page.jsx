export default function Page({ site, FieldFlowBooking }) {
  const [first, second, third, ...additionalServices] = site.services;
  const tel = site.phone ? "tel:" + site.phone.replace(/[^+\d]/g, "") : "";

  return (
    <div className="ff-site springhouse-well" id="top" data-ff-id="site" style={{ "--site-accent": site.accent_color }}>
      <a className="button skip" href="#main">Skip to content</a>
      <header className="mast-bg" data-ff-id="header">
        <div className="mast wrap">
          <a className="brand" href="#top" data-ff-id="brand" aria-label={site.brand_name + " home"}>
            {site.logo_url
              ? <img src={site.logo_url} alt="" data-ff-id="logo" />
              : <span className="brand-dot" aria-hidden="true" />}
            <span data-ff-id="brand-name">{site.brand_name}</span>
          </a>
          <nav aria-label="Main navigation">
            <a data-ff-id="nav-guide" href="#guide">Before a visit</a>
            <a data-ff-id="nav-services" href="#services">Well services</a>
          </nav>
          <a className="button" href="#booking" data-ff-id="nav-booking">Request a visit</a>
        </div>
      </header>
      <main id="main" tabIndex={-1} data-ff-id="main-content">
        <section className="hero" aria-labelledby="hero-title" data-ff-id="hero">
          <div className="hero-inner">
            <div className="hero-text" data-ff-id="hero-copy">
              <h1 id="hero-title" data-ff-id="headline">{site.headline}</h1>
              <p data-ff-id="introduction">{site.introduction}</p>
              <a className="button" href="#booking" data-ff-id="hero-action">Book a well visit</a>
              {site.address && <span className="area" data-ff-id="service-area">{site.address}</span>}
            </div>
            {site.hero_image_url && (
              <figure className="media" data-ff-id="hero-media">
                <img data-ff-id="hero-image" src={site.hero_image_url} alt={site.hero_image_alt} width={502} height={503} />
              </figure>
            )}
          </div>
        </section>

        <section className="guide guide-steps region" id="guide" data-ff-id="customer-guide" aria-labelledby="guide-title">
          <div className="wrap guide-inner">
            <h2 id="guide-title" data-ff-id="guide-title">Set up the visit</h2>
            <article data-ff-id="guide-note-1">
              <span className="step-label" aria-hidden="true">01</span>
              <h3 data-ff-id="guide-title-1">What does the pressure do?</h3>
              <p data-ff-id="guide-body-1">Mention whether it falls at every tap, changes after heavy use or comes back after the pump runs.</p>
            </article>
            <article data-ff-id="guide-note-2">
              <span className="step-label" aria-hidden="true">02</span>
              <h3 data-ff-id="guide-title-2">Make the system easy to find</h3>
              <p data-ff-id="guide-body-2">A photo of the tank, pump controls and filter labels helps us prepare for a rural visit.</p>
            </article>
          </div>
        </section>

        <section className="region grid-services" id="services" data-ff-id="service-section" aria-labelledby="service-title">
          <div className="wrap">
            <div className="section-head">
              <h2 id="service-title" data-ff-id="service-title">Your private supply</h2>
            </div>
            <ul className="service-list">
              {first && (
                <li data-ff-id="service-1">
                  <h3 data-ff-id="service-1-title">{first.name}</h3>
                  <p data-ff-id="service-1-description">{first.description}</p>
                </li>
              )}
              {second && (
                <li data-ff-id="service-2">
                  <h3 data-ff-id="service-2-title">{second.name}</h3>
                  <p data-ff-id="service-2-description">{second.description}</p>
                </li>
              )}
              {third && (
                <li data-ff-id="service-3">
                  <h3 data-ff-id="service-3-title">{third.name}</h3>
                  <p data-ff-id="service-3-description">{third.description}</p>
                </li>
              )}
              {additionalServices.map((service, index) => (
                <li key={index}>
                  <h3>{service.name}</h3>
                  <p>{service.description}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="booking" className="region booking" data-ff-id="booking-section" aria-labelledby="booking-title">
          <div className="wrap book-inner">
            <div className="book-copy">
              <h2 id="booking-title" data-ff-id="booking-heading">Book a well visit</h2>
              {site.address && <p className="area" data-ff-id="booking-place">{site.address}</p>}
              {tel && <a data-ff-id="contact-phone" href={tel}>{site.phone}</a>}
              {site.email && <a data-ff-id="contact-email" href={"mailto:" + site.email}>{site.email}</a>}
            </div>
            <div className="slot-panel" data-ff-id="booking-panel">
              <FieldFlowBooking />
            </div>
          </div>
        </section>
      </main>
      <footer className="wrap tail" data-ff-id="footer">
        <p data-ff-id="footer-brand">{site.brand_name}{site.address ? " · " + site.address : ""}</p>
        <a href="#top" data-ff-id="footer-top">Back to top</a>
      </footer>
    </div>
  );
}
