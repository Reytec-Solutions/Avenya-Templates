export default function Page({ site, FieldFlowBooking }) {
  return (
    <div className="ff-site __THEME__ mp-home" id="top" data-ff-id="site" style={{ "--site-accent": site.accent_color }}>
      <a className="button skip" href="#main">Skip to content</a>
      <main id="main" tabIndex={-1} data-ff-id="main-content">
        <section className="hero" aria-labelledby="hero-title" data-ff-id="hero">
          <div className="hero-inner">
            <div className="hero-text" data-ff-id="hero-copy">
              <h1 id="hero-title" data-ff-id="headline">{"{{content.defaults.headline}}"}</h1>
              <p data-ff-id="introduction">{"{{content.defaults.introduction}}"}</p>
              <a className="button" href="#booking" data-ff-id="hero-action">{"{{content.request_label}}"}</a>
              {site.address && <span className="area" data-ff-id="service-area">{"{{content.defaults.address}}"}</span>}
            </div>
            {site.hero_image_url && (
              <figure className="media" data-ff-id="hero-media">
                <img data-ff-id="hero-image" src={site.hero_image_url} alt={site.hero_image_alt} width={760} height={640} />
              </figure>
            )}
          </div>
        </section>

        <section className="mp-explore region" aria-label="Explore the site" data-ff-id="overview">
          <div className="wrap">
            <article data-ff-id="services-overview">
              <h2><a href="#ff-page=services" data-ff-id="explore-services">{"{{content.services_heading}}"}</a></h2>
              <p>{"{{content.services_intro}}"}</p>
            </article>
            <article data-ff-id="guide-overview">
              <h2><a href="#ff-page=guide" data-ff-id="explore-guide">{"{{content.guide_heading}}"}</a></h2>
              <p>{"{{content.guide_intro}}"}</p>
            </article>
          </div>
        </section>

        <section id="booking" className="region booking" aria-labelledby="booking-title" data-ff-id="booking-section">
          <div className="wrap book-inner">
            <div className="book-copy">
              <h2 id="booking-title" data-ff-id="booking-heading">{"{{content.request_label}}"}</h2>
              <p data-ff-id="booking-description">{"{{content.defaults.about}}"}</p>
            </div>
            <div className="slot-panel" data-ff-id="booking-panel"><FieldFlowBooking /></div>
          </div>
        </section>
      </main>
    </div>
  );
}
