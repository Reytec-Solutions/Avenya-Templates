export default function Page({ site }) {
  return (
    <main className="ff-site __THEME__ mp-inner" id="visit-guide" data-ff-id="guide-page" style={{ "--site-accent": site.accent_color }}>
      <section className="region guide __GUIDE_LAYOUT__" aria-labelledby="guide-title" data-ff-id="guide-section">
        <div className="wrap">
          <div className="mp-guide-head section-head">
            <h1 id="guide-title" data-ff-id="guide-title">{"{{content.guide_heading}}"}</h1>
            <p data-ff-id="guide-intro">{"{{content.guide_intro}}"}</p>
          </div>
          <div className="guide-inner" data-ff-repeat="content.visit_guide" data-ff-id="guide-list">
            __GUIDE_ITEM__
          </div>
        </div>
      </section>
      <div className="mp-next wrap" data-ff-id="guide-actions">
        <a className="button" href="#ff-page=home&section=booking" data-ff-id="guide-request">{"{{content.request_label}}"}</a>
        <a href="#ff-page=services&section=services" data-ff-id="service-link">{"{{content.services_heading}}"}</a>
      </div>
    </main>
  );
}
