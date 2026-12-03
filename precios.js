// Precios base de venta en tienda ($/lámina MXN) — PORTOFINO
// Actualizar con la lista real de Eduardo. Clave = nombre del producto en mayúsculas.
// Fallback por rubro: '_RUBRO' (ej. '_GRANITOS': 3900) aplica cuando el producto no tiene precio propio.
const PRECIOS_BASE = {
  // Ejemplos (reemplazar con lista real):
  // 'CUARCITA VERDE': 7200,
  // 'JURA BEIGE': 5400,
  // '_GRANITOS': 3900,
  // '_MARMOLES': 5400,
  // '_CUARCITAS': 7200,
  // '_CUARZOS': 5500,
  // '_DEKTON': 11000,
  // '_TRAVERTINOS': 3000,
  // '_TARJAS': 0,      // piezas, no láminas
  // '_SELLADORES': 0,  // piezas, no láminas
};
