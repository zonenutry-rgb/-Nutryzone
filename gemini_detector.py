import os
import io
import json
import re
from PIL import Image
from google import genai
from google.genai import types

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_NAME = "gemini-2.5-flash"

DIAMETRO_PLATO_REAL_CM = 23.0
AREA_PLATO_CM2 = 3.14159 * ((DIAMETRO_PLATO_REAL_CM / 2) ** 2)  # ~415.47 cm2

CALORIAS_POR_100G = {
    "arroz": 130, "pollo": 165, "carne": 250, "meat": 250, "pescado": 200,
    "huevo": 155, "pan": 265, "pasta": 131, "lentejas": 116,
    "tomate": 18, "lechuga": 15, "zanahoria": 41, "brocoli": 34,
    "espinaca": 23, "papa": 77, "potato": 77, "camote": 86, "platano": 89,
    "manzana": 52, "naranja": 47, "uva": 69, "sandia": 30,
    "queso": 402, "yogur": 61, "leche": 42, "aceite": 884,
    "frijol": 347, "maiz": 86, "avena": 389, "salmon": 208,
    "atun": 132, "camaron": 85, "cerdo": 242, "res": 250,
    "pizza": 266, "hamburguesa": 295, "papas_fritas": 312,
    "ensalada": 20, "sopa": 36, "fruta": 60, "verdura": 25,
    "fideos": 131, "tallarines": 131, "tortilla": 220,
    "pancake": 227, "galleta": 180, "panqueque": 227,
    "cereal": 120, "granola": 471, "miel": 304,
    "banana": 89, "apple": 52, "sandwich": 250,
    "orange": 47, "broccoli": 34, "carrot": 41,
    "hot dog": 290, "donut": 452, "cake": 350,
    "salchicha": 290, "tocino": 541, "jamon": 145,
    "cafe": 1, "te": 1, "jugo": 45, "refresco": 41,
    "cerveza": 43, "vino": 85, "soda": 41,
    "pepino": 15, "cebolla": 40, "ajo": 149, "pimiento": 31,
    "calabaza": 26, "zapallo": 26, "berenjena": 25,
    "choclo": 86, "elote": 86, "arveja": 81, "haba": 88,
    "coco": 354, "mango": 60, "pina": 50, "papaya": 43,
    "limon": 29, "lima": 30, "pomelo": 42, "mandarina": 53,
    "pera": 57, "durazno": 39, "ciruela": 46, "cereza": 50,
    "fresa": 32, "frambuesa": 52, "arandano": 57,
    "almendra": 579, "nuez": 654, "mani": 567, "cacahuate": 567,
    "mantequilla": 717, "crema": 345, "nata": 345,
    "pavo": 135, "conejo": 173, "cordero": 294,
    "pulpo": 82, "calamar": 92, "mejillon": 86,
    "tofu": 76, "tempeh": 193, "seitan": 147,
    "hummus": 166, "salsa": 80, "mayonesa": 724, "ketchup": 101, "mostaza": 66,
    "helado": 207, "flan": 148, "budin": 240,
    "guacamole": 160, "consome": 15, "cazuela": 80, "trifle": 200,
    "higo": 74, "jaca": 95, "anon": 80, "granada": 83,
    "carbonara": 320, "salsa_chocolate": 250, "masa": 250,
    "pastel_carne": 240, "pastel_olla": 200, "vino_tinto": 85,
    "ponche_huevo": 90, "bagel": 250, "baguette": 265,
    "pretzel": 380, "hamburguesa_queso": 295, "perro_caliente": 290,
    "pure_papa": 85, "pan_frances": 265,
    "paleta": 50, "repollo": 25, "coliflor": 25, "alcachofa": 47,
    "cardo": 20, "burrito": 250, "maduro": 120, "platano maduro": 120,
    "papa criolla": 90, "yuca": 160, "arepa": 250, "chicharron": 540,
    "chorizo": 355, "morcilla": 379, "frijoles": 116, "frijol": 116,
}

DENSIDAD_ESTIMADA_G_CM3 = {
    "liquido": 1.0, "solido": 0.8, "granulado": 0.6, "ensalada": 0.3,
}

TIPO_ALIMENTO_MAP = {
    "sopa": "liquido", "crema": "liquido", "leche": "liquido", "yogur": "liquido",
    "consome": "liquido", "cazuela": "liquido", "ponche_huevo": "liquido",
    "vino_tinto": "liquido", "cafe": "liquido", "salsa_chocolate": "liquido",
    "arroz": "granulado", "lentejas": "granulado", "frijoles": "granulado", "frijol": "granulado",
    "maiz": "granulado", "avena": "granulado", "cereal": "granulado", "granola": "granulado",
    "ensalada": "ensalada", "lechuga": "ensalada", "espinaca": "ensalada",
    "masa": "solido", "pure_papa": "solido", "pastel_carne": "solido",
    "pastel_olla": "solido", "trifle": "solido",
    "carbonara": "solido", "guacamole": "solido",
}


def cargar_imagen(archivo):
    if isinstance(archivo, str):
        return Image.open(archivo).convert("RGB")
    if isinstance(archivo, bytes):
        return Image.open(io.BytesIO(archivo)).convert("RGB")
    return Image.open(io.BytesIO(archivo.read())).convert("RGB")


def estimar_densidad(clase):
    for key, tipo in TIPO_ALIMENTO_MAP.items():
        if key in clase:
            return DENSIDAD_ESTIMADA_G_CM3.get(tipo, 0.8)
    return 0.8


def estimar_calorias(clase, volumen_cm3):
    clase_clean = clase.lower().strip()
    cal_por_100g = CALORIAS_POR_100G.get(clase_clean, 80)
    for key, val in CALORIAS_POR_100G.items():
        if key in clase_clean:
            cal_por_100g = val
            break
    densidad = estimar_densidad(clase_clean)
    gramos = volumen_cm3 * densidad
    calorias = (gramos / 100) * cal_por_100g
    return round(calorias, 1), round(gramos, 1)


def sugerir_categoria(clase_detectada):
    clase_detectada = clase_detectada.lower()
    categoria = "otro"
    if any(p in clase_detectada for p in ("apple", "banana", "orange", "fruit", "fruta",
        "manzana", "naranja", "platano", "uva", "fresa", "mango", "pera", "coco",
        "sandia", "melon", "kiwi", "higo", "pina", "granada", "jaca", "anon", "maduro")):
        categoria = "fruta"
    elif any(p in clase_detectada for p in ("vege", "vegetable", "verdura", "tomato",
        "broccoli", "carrot", "zanahoria", "brocoli", "espinaca", "lechuga",
        "cebolla", "pimiento", "pepino", "calabaza", "berenjena",
        "repollo", "coliflor", "alcachofa", "cardo", "hongo", "zapallo")):
        categoria = "verdura"
    elif any(p in clase_detectada for p in ("meat", "carne", "pollo", "chicken", "res",
        "cerdo", "fish", "pescado", "salmon", "atun", "camaron", "chicharron", "chorizo", "morcilla",
        "pastel_carne", "salchicha", "huevo")):
        categoria = "proteina"
    elif any(p in clase_detectada for p in ("rice", "pasta", "arroz", "fideo", "arepa",
        "pan", "bread", "cereal", "avena", "maiz", "papa", "potato", "yuca",
        "pure_papa", "masa", "bagel", "pretzel", "pan_frances")):
        categoria = "carbohidrato"
    return categoria


def _extraer_json(texto):
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*", "", texto)
    texto = re.sub(r"\s*```$", "", texto)
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        pass
    brace_start = texto.find("{")
    brace_end = texto.rfind("}")
    if brace_start != -1 and brace_end > brace_start:
        candidato = texto[brace_start:brace_end+1]
        try:
            return json.loads(candidato)
        except json.JSONDecodeError:
            pass
    bracket_start = texto.find("[{")
    if bracket_start != -1:
        candidato = texto[bracket_start:]
        try:
            data = json.loads(candidato)
            return {"alimentos": data, "descripcion_plato": ""}
        except json.JSONDecodeError:
            pass
    return None


MODELOS = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]


def analizar_comida(foto_top, foto_lateral=None):
    img_top = cargar_imagen(foto_top)

    buf = io.BytesIO()
    img_top.save(buf, format="JPEG")
    img_bytes = buf.getvalue()

    client = genai.Client(api_key=API_KEY)

    prompt = """
Eres un nutricionista experto analizando fotos de comida.

Mira la imagen y enumera CADA INGREDIENTE individual visible en el plato. No digas solo "comida" o "plato" — lista cada ingrediente por separado.

Ejemplos de lo que DEBES hacer:
- Si ves arroz, pollo y ensalada → devuelves 3 alimentos: "arroz", "pollo", "ensalada"
- Si ves pasta con salsa → devuelves "pasta" y "salsa" por separado
- Si ves un sandwich → devuelves "pan", "jamon", "queso", "lechuga"
- Si ves pizza → devuelves "pizza" (es un solo plato, pero anotalo como tal)
- Si ves sopa con verduras → devuelves "sopa" y cada verdura visible

Para CADA alimento:
- "nombre": nombre en español, especifico (ej. "papa criolla", no solo "papa")
- "porcentaje_area": que porcentaje del plato ocupa (numeros enteros, suma total <= 100)
- "consistencia": "liquido", "solido", "granulado" o "ensalada"

Devuelve SOLO JSON sin markdown:
{"alimentos":[{"nombre":"...","porcentaje_area":N,"consistencia":"..."}],"descripcion_plato":"..."}
"""

    last_error = ""
    for modelo in MODELOS:
        try:
            response = client.models.generate_content(
                model=modelo,
                contents=[
                    types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                    prompt
                ]
            )
            raw_text = response.text.strip()
            data = _extraer_json(raw_text)
            if data and "alimentos" in data and len(data["alimentos"]) > 0:
                break
            last_error = f"JSON invalido en respuesta de {modelo}"
        except Exception as e:
            last_error = f"{modelo}: {e}"
            data = None
    else:
        data = {
            "alimentos": [
                {"nombre": "alimento", "porcentaje_area": 100, "consistencia": "solido"}
            ],
            "descripcion_plato": f"Error: {last_error}"
        }

    altura_cm = 3.0
    if foto_lateral:
        # We could use Gemini to estimate height from lateral image too if provided
        pass

    segmentos = []
    ancho, alto = img_top.size

    for idx, item in enumerate(data.get("alimentos", [])):
        nombre = item.get("nombre", "alimento").lower().strip()
        pct = item.get("porcentaje_area", 100) / 100.0

        # Calculate area in cm2 based on plate diameter area
        area_cm2 = round(AREA_PLATO_CM2 * pct, 2)
        volumen_cm3 = round(area_cm2 * altura_cm, 2)

        cal, gramos = estimar_calorias(nombre, volumen_cm3)

        segmentos.append({
            "clase": nombre,
            "confianza": 0.95,
            "bbox": {
                "x": ancho / 2,
                "y": alto / 2,
                "w": ancho * 0.8 * pct,
                "h": alto * 0.8 / len(data.get("alimentos", [1]))
            },
            "area_px": int((ancho * alto) * pct),
            "area_cm2": area_cm2,
            "pixel_a_cm": round(DIAMETRO_PLATO_REAL_CM / (ancho * 0.6), 4) if ancho else 0.04,
            "altura_estimada_cm": altura_cm,
            "volumen_cm3": volumen_cm3,
            "calorias_estimadas": cal,
            "gramos_estimados": gramos,
            "categoria_sugerida": sugerir_categoria(nombre),
            "nombre_editable": nombre
        })

    total_cal = sum(d["calorias_estimadas"] for d in segmentos)

    return {
        "segmentos": segmentos,
        "diametro_plato_cm": DIAMETRO_PLATO_REAL_CM,
        "diametro_plato_px": round(ancho * 0.6, 2) if ancho else None,
        "altura_estimada_cm": altura_cm,
        "total_calorias": round(total_cal, 1),
        "total_alimentos": len(segmentos),
        "modo": "gemini-2.5-flash",
        "caption": data.get("descripcion_plato", "")
    }


def preguntar_ia(pregunta, contexto=""):
    client = genai.Client(api_key=API_KEY)

    system = (
        "Eres Nutryzone, un asistente nutricional. "
        "Responde solo en espanol, claro y directo, maximo 4 parrafos. "
        "No uses etiquetas ni saludos formales."
    )

    if contexto:
        contenido = f"{system}\n\nContexto del usuario:\n{contexto}\n\nPregunta: {pregunta}"
    else:
        contenido = f"{system}\n\nPregunta: {pregunta}"

    for modelo in MODELOS:
        try:
            response = client.models.generate_content(
                model=modelo,
                contents=[contenido]
            )
            texto = response.text.strip()
            if texto:
                return texto
        except Exception:
            continue

    return "Lo siento, no pude generar una respuesta en este momento."
