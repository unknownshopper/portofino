// Meta Pixel — PORTOFINO
// Dataset "portofino-web" — creado en el negocio Portofino y ligado a la cuenta publicitaria.
// (1124678623449829 vivía en otra cuenta; 2341118113407438 es dataset de app, no de web)
const META_PIXEL_ID = '1894573585321138';

// solo producción — localhost y el mirror de github.io no cuentan como tráfico real
const ES_PROD = /(^|\.)portofino\.com\.mx$/.test(location.hostname);

if (META_PIXEL_ID && ES_PROD) {
  !function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?
  n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;
  n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;
  t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}
  (window,document,'script','https://connect.facebook.net/en_US/fbevents.js');
  fbq('init', META_PIXEL_ID);
  fbq('track', 'PageView');
}

// Evento personalizado — usar px('Lead') / px('Contact') desde las páginas
window.px = (ev, data) => { if (window.fbq) fbq('track', ev, data); };

// Clic a WhatsApp o correo = Contact
document.addEventListener('click', e => {
  const a = e.target.closest('a');
  if (!a) return;
  if (/^https?:\/\/(wa\.me|api\.whatsapp|web\.whatsapp)/.test(a.href)) px('Contact', { canal: 'whatsapp' });
  else if (a.href.startsWith('mailto:')) px('Contact', { canal: 'correo' });
});
