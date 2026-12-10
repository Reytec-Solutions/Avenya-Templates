export default function Page({ site }) {
  return (
    <main className="ff-site __THEME__ mp-inner" id="services" data-ff-id="services-page" style={{ "--site-accent": site.accent_color }}>
      <section className="region __SERVICE_LAYOUT__" aria-labelledby="service-title" data-ff-id="service-section">
        <div className="wrap">
          <div className="section-head">
            <h1 id="service-title" data-ff-id="service-title">{"{{content.services_heading}}"}</h1>
            <p data-ff-id="service-intro">{"{{content.services_intro}}"}</p>
          </div>
          <ul className="service-list" data-ff-id="service-list" data-ff-repeat="content.defaults.services">
            <li>
              <h2><span className="mp-icon" aria-hidden="true" data-ff-bind-icon="item.icon"></span>{"{{item.name}}"}</h2>
              <p>{"{{item.description}}"}</p>
            </li>
          </ul>
        </div>
      </section>
      <div className="mp-next wrap" data-ff-id="next-steps">
        <a className="button" href="#ff-page=home&section=booking" data-ff-id="book-visit">{"{{content.request_label}}"}</a>
        <a href="#ff-page=guide&section=visit-guide" data-ff-id="visit-guide-link">{"{{content.guide_heading}}"}</a>
      </div>
    </main>
  );
}
