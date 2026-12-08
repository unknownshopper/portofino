#!/usr/bin/env python3
"""
Regenera imagenes.js + img/thumbs/ desde la carpeta Productos (Dropbox).

Uso:
  python3 tools/build_manifest.py <ruta-a-PRODUCTOS> [--dry-run]

Estructura esperada:
  PRODUCTOS/<RUBRO>/<PRODUCTO>/Fotografías/*.jpg|png|heic
                            /Descripción*.(txt)
                            /Características*/**

- Rubro     → categoría del catálogo (slug del nombre de carpeta)
- Producto  → nombre visible en el sitio (nombre de carpeta tal cual)
- Fotos     → se procesan a img/thumbs/<rubro>-<n>.jpg (sips o ImageMagick)
- Descripción .txt → campo desc del producto
- Otras fichas (pdf/docx) → flag ficha:true

También sube el ?v=N de imagenes.js en los .html para romper caché.
"""
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THUMBS = ROOT / 'img' / 'thumbs'

# typos conocidos de nombres de carpeta → slug correcto
TYPO = {
    'sisnterizados': 'sinterizados',
    'sisterizados': 'sinterizados',
    'sinterizado': 'sinterizados',
    'travertino': 'travertinos',
    'marmol': 'marmoles',
    'granito': 'granitos',
    'cuarzo': 'cuarzos',
    'cuarcita': 'cuarcitas',
    'tarja': 'tarjas',
    'sellador': 'selladores',
}
IMG_EXT = {'.jpg', '.jpeg', '.png'}
FOTO_DIRS = ('fotografías', 'fotografias', 'fotos', 'photos', 'imagenes', 'imágenes')

# productos que no deben salir en el catálogo (marketing, material interno…)
# clave: slug del nombre de carpeta — ej. "The Ultracompact Surface" → 'the-ultracompact-surface'
PRODUCTO_SKIP = {'the-ultracompact-surface'}

# rol por sufijo de archivo: "Mascarelo S.jpg" → slab · "… P1/Z/C" → proyecto · otra cosa → '?'
# (las '?' quedan fuera de las series de pubfb — típicamente capturas de WhatsApp tipo PHOTO-…)
_FOTO_ROL = re.compile(r'(?:^|[\s_-])([PSZC])\d*$', re.I)
def foto_rol(path):
    m = _FOTO_ROL.search(path.stem)
    return 's' if m and m.group(1).upper() == 'S' else ('p' if m else '?')


def slug(s: str) -> str:
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    s = re.sub(r'[^a-zA-Z0-9]+', '-', s).strip('-').lower()
    return TYPO.get(s, s) or 'item'


def foto_key(p: Path):
    # proyecto (P/Z) primero, lámina (S) al final; dentro de cada grupo, orden natural
    toks = p.name.replace('.', ' ').split()
    marks = [t.upper() for t in toks if len(t) == 1 and t.upper() in 'PSZ']
    es_slab = bool(marks) and marks[-1] == 'S'
    return (1 if es_slab else 0, natural_key(p))

def natural_key(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', p.name)]


def resize(src: Path, dst: Path):
    """Procesa a WebP max 1920px q85. cwebp → ImageMagick → sips (jpg de respaldo)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = src
    if src.suffix.lower() == '.heic':
        if shutil.which('heif-convert'):
            tmp = dst.with_suffix('.tmp.jpg')
            subprocess.run(['heif-convert', str(src), str(tmp)], check=True, capture_output=True)
        elif shutil.which('sips'):
            tmp = dst.with_suffix('.tmp.jpg')
            subprocess.run(['sips', '-s', 'format', 'jpeg', str(src), '--out', str(tmp)],
                           check=True, capture_output=True)
    try:
        if shutil.which('cwebp'):
            subprocess.run(['cwebp', '-q', '85', '-resize', '1920', '0',
                            str(tmp), '-o', str(dst)], check=True, capture_output=True)
            return
        tool = 'magick' if shutil.which('magick') else 'convert'
        if shutil.which(tool):
            subprocess.run([tool, str(tmp), '-auto-orient', '-resize', '1920x1920>',
                            '-unsharp', '0x0.5+0.5+0.008', '-quality', '85', str(dst)],
                           check=True, capture_output=True)
            return
        if shutil.which('sips'):  # sin webp → jpg de respaldo con el mismo nombre base
            dst_jpg = dst.with_suffix('.jpg')
            subprocess.run(['sips', '-Z', '1920', '-s', 'format', 'jpeg',
                            '-s', 'formatOptions', '85', str(tmp), '--out', str(dst_jpg)],
                           check=True, capture_output=True)
            dst_jpg.rename(dst)
            return
        raise RuntimeError('sin herramienta de imagen')
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f'fallo procesando {src.name}: {e}')
    finally:
        if tmp != src:
            tmp.unlink(missing_ok=True)


def read_desc(prod_dir: Path):
    for f in sorted(prod_dir.iterdir(), key=natural_key):
        if f.is_file() and f.stem.lower().startswith('descripci') and f.suffix.lower() == '.txt':
            return f.read_text(encoding='utf-8', errors='replace').strip() or None
    return None


def has_ficha(prod_dir: Path):
    return any(f.is_file() and f.stem.lower().startswith(('caracter', 'medidas'))
               for f in prod_dir.iterdir())


def product_photos(prod_dir: Path):
    """Fotos en <prod>/Fotografías/ si existe, si no sueltas en la carpeta."""
    for f in prod_dir.iterdir():
        if f.is_dir() and f.name.lower() in FOTO_DIRS:
            return sorted((p for p in f.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT),
                          key=foto_key)
    return sorted((p for p in prod_dir.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT),
                  key=foto_key)


def load_muestras():
    """Muestras del imagenes.js actual: {slug: rubro-completo} — solo productos con muestra:true."""
    mf = ROOT / 'imagenes.js'
    if not mf.exists():
        return {}
    m = re.search(r'PORTOFINO_DATA\s*=\s*(\[.*\])\s*;', mf.read_text(), re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return {}
    out = {}
    for r in data:
        muestras = [p for p in r.get('proyectos', []) if p.get('muestra')]
        if muestras:
            out[r['slug']] = {'rubro': r['rubro'], 'proyectos': muestras}
    return out


def load_prev_prods():
    """Del imagenes.js actual: (productos reales, productos marcados nuevo) como sets de (slug, nombre)."""
    mf = ROOT / 'imagenes.js'
    if not mf.exists():
        return set(), set()
    m = re.search(r'PORTOFINO_DATA\s*=\s*(\[.*\])\s*;', mf.read_text(), re.S)
    if not m:
        return set(), set()
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return set(), set()
    todos, nuevos = set(), set()
    for r in data:
        for p in r.get('proyectos', []):
            if p.get('muestra'):
                continue
            todos.add((r['slug'], p['nombre']))
            if p.get('nuevo'):
                nuevos.add((r['slug'], p['nombre']))
    return todos, nuevos


def bump_version():
    v = 1
    idx = ROOT / 'index.html'
    if idx.exists():
        m = re.search(r'imagenes\.js\?v=(\d+)', idx.read_text())
        if m:
            v = int(m.group(1)) + 1
    for html in ROOT.glob('*.html'):
        t = html.read_text()
        t2 = re.sub(r'imagenes\.js\?v=\d+', f'imagenes.js?v={v}', t)
        if t2 != t:
            html.write_text(t2)
    return v


def main():
    dry = '--dry-run' in sys.argv
    src = Path(next(a for a in sys.argv[1:] if not a.startswith('-'))).expanduser().resolve()
    if not src.is_dir():
        sys.exit(f'No existe la carpeta: {src}')
    # si el zip trae un solo contenedor (PRODUCTOS/), descender un nivel
    def real_dirs(p):
        return [d for d in p.iterdir() if d.is_dir()
                and not d.name.startswith(('.', '__'))]
    subs = real_dirs(src)
    if len(subs) == 1 and subs[0].name.lower() in ('productos', 'producto'):
        src = subs[0]
        subs = real_dirs(src)

    if not dry:
        THUMBS.mkdir(parents=True, exist_ok=True)
        for old in list(THUMBS.glob('*.jpg')) + list(THUMBS.glob('*.webp')):
            if not old.name.startswith('muestra-'):   # las muestras viven hasta ser desplazadas
                old.unlink()

    data, report = [], []
    for rubro_dir in sorted(subs, key=natural_key):
        # "DEKTON by COSENTINO" → rubro DEKTON: el sufijo de marca no genera categoría aparte
        rname = re.sub(r'\s*by\s+cosentino\s*$', '', rubro_dir.name, flags=re.I).strip() or rubro_dir.name
        rslug = slug(rname)
        rubro = rname.strip().upper().lstrip('0123456789.-_ ').strip() or rslug.upper()
        proyectos = []
        i = 0
        for prod_dir in sorted((d for d in rubro_dir.iterdir()
                                if d.is_dir() and not d.name.startswith(('.', '__'))), key=natural_key):
            if slug(prod_dir.name) in PRODUCTO_SKIP:
                report.append(f'  · {rubro}/{prod_dir.name}: excluido (PRODUCTO_SKIP)')
                continue
            fotos_src = product_photos(prod_dir)
            if not fotos_src:
                report.append(f'  · {rubro}/{prod_dir.name}: sin fotos (omitido)')
                continue
            fotos = []
            for ph in fotos_src:
                thumb = f'img/thumbs/{rslug}-{i}.webp'
                report.append(f'    {rslug}-{i}.webp ← {rubro_dir.name}/{prod_dir.name}/{ph.relative_to(prod_dir)}')
                if not dry:
                    resize(ph, ROOT / thumb)
                fotos.append(thumb)
                i += 1
            roles = [foto_rol(ph) for ph in fotos_src]
            for ph, rol in zip(fotos_src, roles):
                if rol == '?':
                    report.append(f'  ? {rubro}/{prod_dir.name}/{ph.name}: sin rol P/S — fuera de las series')
            prod = {'nombre': prod_dir.name.strip().upper(), 'fotos': fotos, 'roles': roles, 'thumb': fotos[0]}
            desc = read_desc(prod_dir)
            if desc:
                prod['desc'] = desc
            if has_ficha(prod_dir):
                prod['ficha'] = True
            proyectos.append(prod)
        data.append({'rubro': rubro, 'slug': rslug, 'proyectos': proyectos, 'varios': []})

    # ── merge orgánico: cada producto real desplaza una muestra del rubro ──
    # muestras con el mismo nombre que un real se dan por reemplazadas
    muestras = load_muestras()
    for r in data:
        pool = muestras.pop(r['slug'], None)
        if not pool:
            continue
        reales = {p['nombre'].upper() for p in r['proyectos']}
        restan = [m for m in pool['proyectos'] if m['nombre'].upper() not in reales]
        keep = max(0, len(pool['proyectos']) - len(r['proyectos']))
        kept = restan[:keep]
        if kept:
            r['proyectos'] += kept
            report.append(f'  + {r["slug"]}: {len(kept)} muestras conservadas')
    # rubros sin carpeta real todavía → conservar muestras enteras
    for s, pool in muestras.items():
        data.append({'rubro': pool['rubro'], 'slug': s, 'proyectos': pool['proyectos'], 'varios': []})
        report.append(f'  + {s}: sin carpeta real — muestras conservadas')

    # ── badge "nuevo": el último lote agregado lo conserva hasta que llegue otro ──
    prev_all, prev_nuevo = load_prev_prods()
    nuevos = [p for r in data for p in r['proyectos']
              if not p.get('muestra') and (r['slug'], p['nombre']) not in prev_all]
    if nuevos:
        for p in nuevos:
            p['nuevo'] = True
            report.append(f'  ★ NUEVO: {p["nombre"]}')
    else:
        for r in data:
            for p in r['proyectos']:
                if (r['slug'], p['nombre']) in prev_nuevo:
                    p['nuevo'] = True

    out = ROOT / 'imagenes.js'
    js = ('// GENERADO por tools/build_manifest.py — no editar a mano\n'
          '// Fuente: carpeta "Productos" en Dropbox\n'
          'const PORTOFINO_DATA = ' + json.dumps(data, ensure_ascii=False, indent=1) + ';\n')
    n_prod = sum(len(r['proyectos']) for r in data)
    n_fotos = sum(len(p['fotos']) for r in data for p in r['proyectos'])

    print(f'\n{len(data)} rubros · {n_prod} productos · {n_fotos} fotos')
    for line in report[:60]:
        print(line)
    if len(report) > 60:
        print(f'  … y {len(report) - 60} más')

    if dry:
        print('\n[dry-run] no se escribió nada')
        return
    if out.exists() and out.read_text() == js:
        print('\nSin cambios en el catálogo — no se sube ?v ni se regenera')
        return
    out.write_text(js)
    v = bump_version()
    print(f'\nimagenes.js regenerado · ?v={v} en los HTML')
    print('Siguiente paso: git add -A && git commit && git push')


if __name__ == '__main__':
    main()
