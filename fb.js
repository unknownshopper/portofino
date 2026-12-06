// Firebase — PORTOFINO (cotizaciones → panel admin.html)
// Config: console.firebase.google.com → tu proyecto → Configuración → Tus apps → Web.
// La apiKey web identifica el proyecto, no autoriza nada — la seguridad son las reglas de Firestore.
const FIREBASE_CONFIG = {
  apiKey: 'AIzaSyA3jaMC7q1H81xt8P-8Baz10-chLVvJeSA',
  authDomain: 'portofino-1.firebaseapp.com',
  projectId: 'portofino-1',
  storageBucket: 'portofino-1.firebasestorage.app',
  messagingSenderId: '78595824301',
  appId: '1:78595824301:web:d5d75c42778e7e8ef80424',
};
// Gemini — clave de AI Studio RESTRINGIDA por HTTP referrer al dominio del sitio
// (aistudio.google.com → Get API key → en Google Cloud agregar restricción de referrer:
//  *.github.io/* · portofino.com.mx/* · localhost:*/*)
// La llave NUNCA va en el repo: una hardcodeada aquí se filtró a bots de scraping
// y Google suspendió el proyecto por abuso (dic-2026). Vive en localStorage del
// navegador que la usa — pubfb la pide una vez con prompt() y la guarda ahí.
const geminiKey = () => (localStorage.getItem('portofino_gemini_key') || '').trim();
// las keys nuevas solo acceden a modelos 3.x; 3-flash = calidad, *-latest = respaldo
// (los "preview" saturan con 503 — flash-lite-latest es el fallback verificado)
const GEMINI_MODEL = 'gemini-3-flash-preview';
const GEMINI_MODEL_B = 'gemini-flash-lite-latest';
const GEMINI_ON = () => !!geminiKey();

async function gemini(prompt) {
  if (!GEMINI_ON()) return null;
  for (const model of [GEMINI_MODEL, GEMINI_MODEL_B]) {
    const ctl = new AbortController();
    const to = setTimeout(() => ctl.abort(), 30000); // fetch no tiene timeout — sin esto la UI cuelga
    try {
      const r = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${geminiKey()}`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ contents: [{ parts: [{ text: prompt }] }],
            // los modelos 3.x gastan tokens en "pensar" — van dentro del límite de salida
            generationConfig: { maxOutputTokens: 16384 } }), signal: ctl.signal });
      if (!r.ok) continue; // 503/429 → intenta el modelo de respaldo
      const j = await r.json();
      const cand = j.candidates?.[0];
      // MAX_TOKENS = salió cortado a media frase → mejor intentar el respaldo
      if (cand?.finishReason === 'MAX_TOKENS') continue;
      const txt = cand?.content?.parts?.[0]?.text?.trim();
      if (txt) return txt;
    } catch (e) { /* sin red o timeout */ }
    finally { clearTimeout(to); }
  }
  return null;
}

const FB_V = '10.14.1';
const FB_ON = !!FIREBASE_CONFIG.apiKey;
const FS_URL = `https://firestore.googleapis.com/v1/projects/${FIREBASE_CONFIG.projectId}/databases/(default)/documents`;

// SDK completo solo cuando lo pide admin.html (auth + lectura)
function __fbLoad() {
  if (!FB_ON) return Promise.resolve(null);
  if (!window.__fbReady) {
    window.__fbReady = (async () => {
      const srcs = ['app', 'firestore', 'auth'].map(m =>
        `https://www.gstatic.com/firebasejs/${FB_V}/firebase-${m}-compat.js`);
      for (const s of srcs) {
        await new Promise((res, rej) => {
          const el = document.createElement('script');
          el.src = s; el.onload = res; el.onerror = rej;
          document.head.appendChild(el);
        });
      }
      firebase.initializeApp(FIREBASE_CONFIG);
      return firebase;
    })();
  }
  return window.__fbReady;
}

// valor JS → formato Firestore REST
function __fs(v) {
  if (v === null || v === undefined) return { nullValue: null };
  if (typeof v === 'number') return Number.isInteger(v) ? { integerValue: String(v) } : { doubleValue: v };
  if (typeof v === 'boolean') return { booleanValue: v };
  if (Array.isArray(v)) return { arrayValue: { values: v.map(__fs) } };
  if (typeof v === 'object') {
    const f = {};
    for (const k in v) f[k] = __fs(v[k]);
    return { mapValue: { fields: f } };
  }
  return { stringValue: String(v) };
}

// atribución de origen — primer toque de la sesión (utm/fbclid/gclid o referrer externo)
(function(){
  try{
    if (sessionStorage.getItem('__porto_origen')) return;
    const p = new URL(location.href).searchParams;
    const ref = document.referrer
      ? new URL(document.referrer).hostname.replace(/^(www|l|lm|m)\./,'') : '';
    let o = null;
    const us = (p.get('utm_source')||'').toLowerCase();
    const um = (p.get('utm_medium')||'').toLowerCase();
    if (us) o = us + (um ? '/' + um : '');
    else if (p.has('fbclid')) o = 'fb/ig';
    else if (p.has('gclid')) o = 'google ads';
    else if (ref && !ref.endsWith('portofino.com.mx')){
      if (/facebook|fb\.me/.test(ref)) o = 'facebook';
      else if (/instagram/.test(ref)) o = 'instagram';
      else if (/google\.|bing\./.test(ref)) o = 'google';
      else if (/whatsapp|wa\.me/.test(ref)) o = 'whatsapp';
      else if (/t\.co|twitter|x\.com/.test(ref)) o = 'x/twitter';
      else o = ref;
    }
    if (o) sessionStorage.setItem('__porto_origen', o);
  }catch(e){}
})();

// guarda la solicitud vía REST (un fetch común — el SDK lo bloquean varios ad-blockers)
// fire-and-forget: no bloquea el mailto/WhatsApp
async function guardarCotizacion(datos) {
  if (!FB_ON) return;
  const fields = {};
  const doc = { ...datos, estado: 'pendiente', creado: new Date().toISOString(),
    origen: sessionStorage.getItem('__porto_origen') || 'directo' };
  for (const k in doc) fields[k] = __fs(doc[k]);
  try {
    await fetch(`${FS_URL}/cotizaciones?key=${FIREBASE_CONFIG.apiKey}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fields }),
    });
  } catch (e) { /* sin red — el correo/WhatsApp ya salió */ }
}
