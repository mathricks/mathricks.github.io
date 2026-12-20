// Pages that exist in more than one language.
//
// Each group lists the URL of every language version of one page. `default`
// is the language of the hreflang x-default URL; that URL is the page's
// neutral entry point and the only URL in the group that ever redirects.
//
// Keep this in step with the <link rel="alternate" hreflang> tags on the
// pages themselves and with sitemap.xml.
//
// Zweitwohnung and Ferienwohnung are German-market apps: they stay German
// and English only, with German as the default.
export const PAGE_GROUPS = [
  { default: 'de', alt: { de: '/zweitwohnung/', en: '/zweitwohnung/en/' } },
  { default: 'de', alt: { de: '/zweitwohnung/support/', en: '/zweitwohnung/en/support/' } },
  { default: 'de', alt: { de: '/zweitwohnung/changelog/', en: '/zweitwohnung/en/changelog/' } },
  { default: 'de', alt: { de: '/ferienwohnung/', en: '/ferienwohnung/en/' } },
  { default: 'de', alt: { de: '/ferienwohnung/support/', en: '/ferienwohnung/en/support/' } },
  { default: 'de', alt: { de: '/ferienwohnung/changelog/', en: '/ferienwohnung/en/changelog/' } },
];
