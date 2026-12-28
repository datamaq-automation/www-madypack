# SPDX-License-Identifier: AGPL-3.0-or-later
"""CLI de laboratorio aula-taller para docencia sin LLMs (#302).

Uso exclusivo en desarrollo/docencia local; nunca se expone en producción.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Final

RAIZ: Final = Path(__file__).resolve().parents[2]
for _ruta_sys in (str(RAIZ / "scripts"), str(RAIZ)):
    if _ruta_sys not in sys.path:
        sys.path.insert(0, _ruta_sys)
from src.adapters.asistente.gateways.audio_wav import AudioWavGateway, guardar_wav  # noqa: E402
from src.adapters.asistente.gateways.faq_yaml import cargar_intenciones  # noqa: E402
from src.adapters.asistente.gateways.flexografia_yaml import cargar_flexografia  # noqa: E402
from src.adapters.asistente.gateways.imagen_flexo import ImagenFlexoEnMemoriaGateway  # noqa: E402
from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway  # noqa: E402
from src.domain.asistente.services.clustering import (  # noqa: E402
    clustering_aglomerativo,
    kmeans,
)
from src.domain.asistente.services.dialogo import Lexico  # noqa: E402
from src.domain.asistente.services.espectro import (  # noqa: E402
    espectrograma_magnitud,
    extraer_mfcc,
    frecuencia_dominante,
)
from src.domain.asistente.services.habla import (  # noqa: E402
    distancia_dtw,
    generar_tono,
    normalizar_amplitud,
    pre_enfasis,
    recortar_silencios,
)
from src.domain.asistente.services.hmm import ClasificadorHMM, entrenar_hmm_izquierda_derecha  # noqa: E402
from src.domain.asistente.services.imagenes import simular_flexografia  # noqa: E402
from src.domain.asistente.services.ir_booleano import DocumentoIR, IndiceBooleano  # noqa: E402
from src.domain.asistente.services.ir_vectorial import DocumentoVectorial, MotorVectorial  # noqa: E402
from src.domain.asistente.services.ngrams import ClasificadorNGrams  # noqa: E402
from src.domain.asistente.services.pcfg_evaluacion import (  # noqa: E402
    evaluar_clasificacion,
    evaluar_kfold,
    evaluar_kfold_knn,
)
from src.domain.asistente.services.sintesis import sintetizar_vocal  # noqa: E402
from src.domain.asistente.services.traza import inspeccionar_mensaje  # noqa: E402

from tools.aula_taller_mlp import evaluar_kfold_mlp  # noqa: E402

CORPUS_SINTETICO: Final[tuple[tuple[str, str], ...]] = (
    ("quiero 2000 bolsas blancas 22x30 con manija", "cotizar"),
    ("necesito 3000 bolsas kraft marron sin logo", "cotizar"),
    ("cuanto salen 1500 bolsas con manija", "cotizar"),
    ("hacen envios a cordoba", "envios"),
    ("como envian al interior del pais", "envios"),
    ("cual es la demora de entrega", "plazos"),
    ("cuanto tardan en entregar el pedido", "plazos"),
    ("quiero hablar con un asesor humano", "persona"),
    ("pasame con una persona de ventas", "persona"),
)

_DOCS_IR: Final[tuple[tuple[str, str], ...]] = (
    ("pedido_minimo", "el pedido minimo es de 1000 bolsas"),
    ("envios", "hacen envios a todo el pais y al interior"),
    ("plazos", "la demora de entrega se informa segun modelo y cantidad"),
    ("materiales", "bolsas de papel kraft marron y kraft blanco con manija"),
)


def ejecutar_inspeccion(texto: str) -> dict[str, object]:
    """Inspecciona un mensaje paso a paso con el pipeline NLP + IR."""
    clasificador = ClasificadorNGrams.entrenar(CORPUS_SINTETICO)
    indice_bool = IndiceBooleano.construir([DocumentoIR(id_, doc) for id_, doc in _DOCS_IR])
    motor_vec = MotorVectorial.construir([DocumentoVectorial(id_, doc) for id_, doc in _DOCS_IR])
    traza = inspeccionar_mensaje(
        texto,
        Lexico(YamlCatalogoGateway().cargar()),
        clasificador_ngrams=clasificador,
        indice_booleano=indice_bool,
        motor_vectorial=motor_vec,
        consulta_booleana="envios OR plazos",
    )
    return traza.a_dict()


def _barrido_umbrales(ejemplos: list[tuple[str, str]]) -> list[dict[str, float]]:
    umbrales = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
    fila_salida: list[dict[str, float]] = []
    for u in umbrales:
        res = evaluar_kfold(ejemplos, k=5, n=1, k_suavizado=0.2, umbral=u)
        no_otro = sum(
            n
            for (real, pred), n in res.matriz_confusion.items()
            if real != "otro" and pred != "otro"
        )
        total_no_otro = sum(n for (real, _), n in res.matriz_confusion.items() if real != "otro")
        cobertura = no_otro / total_no_otro if total_no_otro else 0.0
        fila_salida.append(
            {
                "umbral": u,
                "cobertura": round(cobertura, 4),
                "exactitud": round(res.exactitud, 4),
                "macro_f1": round(res.macro_f1, 4),
            }
        )
    return fila_salida


def ejecutar_evaluacion(
    *, corpus_intenciones: bool = False, calibrar: bool = False, incluir_mlp: bool = False
) -> dict[str, object]:
    """Evalúa el clasificador n-gram sobre el corpus sintético o k-fold de intenciones."""
    if corpus_intenciones or calibrar or incluir_mlp:
        ejemplos = cargar_intenciones()
        res_ngrams = evaluar_kfold(ejemplos, k=5, n=1, k_suavizado=0.2)
        salida: dict[str, object] = {
            "corpus": "data/asistente/intenciones.yaml",
            "k": 5,
            "total_muestras": len(ejemplos),
            "exactitud": round(res_ngrams.exactitud, 4),
            "macro_f1": round(res_ngrams.macro_f1, 4),
        }
        if calibrar:
            res_knn = evaluar_kfold_knn(ejemplos, k_pliegues=5, k_vecinos=5)
            salida["knn"] = {
                "k_vecinos": 5,
                "exactitud": round(res_knn.exactitud, 4),
                "macro_f1": round(res_knn.macro_f1, 4),
            }
            salida["calibracion_umbrales"] = _barrido_umbrales(ejemplos)
        if incluir_mlp:
            res_mlp = evaluar_kfold_mlp(ejemplos, k_pliegues=5)
            salida["mlp"] = {
                "ocultas": 16,
                "epocas": 60,
                "exactitud": round(res_mlp.exactitud, 4),
                "macro_f1": round(res_mlp.macro_f1, 4),
            }
        return salida
    clasificador = ClasificadorNGrams.entrenar(CORPUS_SINTETICO)
    reales = [etiqueta for _, etiqueta in CORPUS_SINTETICO]
    predichas = [clasificador.predecir(texto) for texto, _ in CORPUS_SINTETICO]
    res = evaluar_clasificacion(reales, predichas)
    return {
        "total_muestras": len(CORPUS_SINTETICO),
        "exactitud": round(res.exactitud, 4),
        "macro_f1": round(res.macro_f1, 4),
    }


def ejecutar_modificar_audio(
    entrada_wav: Path,
    salida_wav: Path,
    *,
    umbral_silencio: float = 0.01,
    coef_pre_enfasis: float = 0.97,
) -> dict[str, object]:
    """Recorta silencios, normaliza amplitud y aplica pre-énfasis sobre un WAV."""
    senal = AudioWavGateway(entrada_wav).leer_senal()
    normalizada = normalizar_amplitud(senal)
    recortada = recortar_silencios(normalizada, umbral_energia=umbral_silencio)
    base = recortada if recortada.muestras else normalizada
    modificada = normalizar_amplitud(pre_enfasis(base, coef=coef_pre_enfasis))
    salida_wav.parent.mkdir(parents=True, exist_ok=True)
    guardar_wav(salida_wav, modificada)
    return {
        "entrada_wav": str(entrada_wav),
        "salida_wav": str(salida_wav),
        "muestras_entrada": len(senal.muestras),
        "muestras_salida": len(modificada.muestras),
        "umbral_silencio": umbral_silencio,
        "pre_enfasis": coef_pre_enfasis,
    }


def ejecutar_audio(frecuencia: float, salida_wav: Path) -> dict[str, object]:
    """Genera/modifica un WAV, extrae FFT/MFCC y clasifica con HMM."""
    senal = pre_enfasis(generar_tono(frecuencia, 0.08, frecuencia_muestreo=16000))
    guardar_wav(salida_wav, senal)
    leida = AudioWavGateway(salida_wav).leer_senal()
    esp = espectrograma_magnitud(leida, tamano_trama=256, salto=128)
    mfcc = extraer_mfcc(leida, tamano_trama=256, salto=128, n_filtros=20, n_coef=13)
    tono_grave = extraer_mfcc(generar_tono(300.0, 0.08), tamano_trama=256, salto=128)
    tono_agudo = extraer_mfcc(generar_tono(1800.0, 0.08), tamano_trama=256, salto=128)
    clf = ClasificadorHMM(
        {
            "grave": entrenar_hmm_izquierda_derecha("grave", [tono_grave], n_estados=3),
            "agudo": entrenar_hmm_izquierda_derecha("agudo", [tono_agudo], n_estados=3),
        }
    )
    return {
        "archivo_wav": str(salida_wav),
        "muestras": len(leida.muestras),
        "frecuencia_dominante_hz": round(frecuencia_dominante(leida.muestras[:256], 16000), 2),
        "tramas_espectrograma": len(esp),
        "dimension_mfcc": len(mfcc[0]) if mfcc else 0,
        "clase_hmm": clf.predecir(mfcc),
    }


def ejecutar_sintesis(
    vocal: str, f0_hz: float, duracion: float, salida_wav: Path
) -> dict[str, object]:
    """Sintetiza una vocal por formantes y la exporta a WAV."""
    senal = sintetizar_vocal(vocal, duracion, f0_hz=f0_hz, frecuencia_muestreo=16000)
    guardar_wav(salida_wav, senal)
    return {
        "vocal": vocal,
        "f0_hz": f0_hz,
        "muestras": len(senal.muestras),
        "archivo_wav": str(salida_wav),
        "frecuencia_dominante_hz": round(frecuencia_dominante(senal.muestras[:512], 16000), 2),
    }


def _cargar_corpus_wav(carpeta: Path) -> dict[str, list[tuple[tuple[float, ...], ...]]]:
    corpus: dict[str, list[tuple[tuple[float, ...], ...]]] = {}
    for sub in sorted(carpeta.iterdir()):
        if not sub.is_dir():
            continue
        muestras = [
            extraer_mfcc(AudioWavGateway(wav).leer_senal(), tamano_trama=256, salto=128)
            for wav in sorted(sub.glob("*.wav"))
        ]
        if muestras:
            corpus[sub.name] = muestras
    if len(corpus) < 2:
        raise ValueError("se requieren al menos 2 carpetas con archivos .wav")
    return corpus


def _predecir_dtw(
    plantillas: dict[str, list[tuple[tuple[float, ...], ...]]],
    muestra: tuple[tuple[float, ...], ...],
) -> str:
    mejor_etiqueta = ""
    mejor_dist = float("inf")
    for etiqueta, lista in plantillas.items():
        for tpl in lista:
            dist = distancia_dtw(muestra, tpl)
            if dist < mejor_dist:
                mejor_dist = dist
                mejor_etiqueta = etiqueta
    return mejor_etiqueta


def _resumen_metricas(reales: list[str], predichas: list[str]) -> dict[str, object]:
    ev = evaluar_clasificacion(reales, predichas)
    return {
        "exactitud": round(ev.exactitud, 4),
        "macro_f1": round(ev.macro_f1, 4),
        "matriz_confusion": {f"{r}->{p}": n for (r, p), n in sorted(ev.matriz_confusion.items())},
    }


def ejecutar_reconocimiento(carpeta: Path) -> dict[str, object]:
    """Evalúa DTW vs HMM sobre un lote de carpetas ``<etiqueta>/*.wav``."""
    corpus = _cargar_corpus_wav(carpeta)
    reales: list[str] = []
    pred_dtw: list[str] = []
    pred_hmm: list[str] = []
    for etiqueta, lista in corpus.items():
        for idx, muestra in enumerate(lista):
            resto_clase = [m for j, m in enumerate(lista) if j != idx] or lista
            train = {**corpus, etiqueta: resto_clase}
            clf = ClasificadorHMM(
                {k: entrenar_hmm_izquierda_derecha(k, v, n_estados=3) for k, v in train.items()}
            )
            reales.append(etiqueta)
            pred_dtw.append(_predecir_dtw(train, muestra))
            pred_hmm.append(clf.predecir(muestra))
    return {
        "total_audios": len(reales),
        "clases": sorted(corpus),
        "dtw": _resumen_metricas(reales, pred_dtw),
        "hmm": _resumen_metricas(reales, pred_hmm),
    }


def ejecutar_entrenar_voz(
    carpeta: Path, salida_modelo: Path, umbral_confianza: float = 0.65
) -> dict[str, object]:
    """Entrena un ClasificadorHMM sobre .wav, calibra umbral y exporta JSON."""
    corpus = _cargar_corpus_wav(carpeta)
    aciertos, sobre_umbral, aciertos_umbral = 0, 0, 0
    total = 0
    for etiqueta, lista in corpus.items():
        for idx, muestra in enumerate(lista):
            resto = [m for j, m in enumerate(lista) if j != idx] or lista
            train = {**corpus, etiqueta: resto}
            clf_cv = ClasificadorHMM(
                {k: entrenar_hmm_izquierda_derecha(k, v, n_estados=3) for k, v in train.items()}
            )
            pred = clf_cv.predecir_con_confianza(muestra)
            total += 1
            if pred.etiqueta == etiqueta:
                aciertos += 1
            if pred.confianza >= umbral_confianza:
                sobre_umbral += 1
                if pred.etiqueta == etiqueta:
                    aciertos_umbral += 1
    modelo_final = ClasificadorHMM(
        {k: entrenar_hmm_izquierda_derecha(k, v, n_estados=3) for k, v in corpus.items()}
    )
    salida_modelo.parent.mkdir(parents=True, exist_ok=True)
    payload = {"umbral_confianza": umbral_confianza, "modelo": modelo_final.a_dict()}
    salida_modelo.write_text(json.dumps(payload, indent=2, ensure_ascii=False), "utf-8")
    return {
        "modelo_json": str(salida_modelo),
        "clases": sorted(corpus),
        "total_audios": total,
        "umbral_confianza": umbral_confianza,
        "exactitud_cv": round(aciertos / total, 4),
        "cobertura_sobre_umbral": round(sobre_umbral / total, 4),
        "exactitud_sobre_umbral": round(aciertos_umbral / sobre_umbral, 4) if sobre_umbral else 0.0,
    }


def ejecutar_agrupar(metodo: str, k: int) -> dict[str, object]:
    """Agrupa las frases de `intenciones.yaml` con kmeans, aglomerativo o greedy."""
    textos = [texto for texto, _ in cargar_intenciones()]
    if metodo == "kmeans":
        clusters = kmeans(textos, k=k)
    elif metodo == "aglomerativo":
        clusters = clustering_aglomerativo(textos, k=k)
    else:
        raise ValueError(f"método desconocido: {metodo}")
    return {
        "metodo": metodo,
        "k": k,
        "clusters": [
            {
                "representante": c.representante,
                "total": len(c.textos),
                "cohesion": c.cohesion,
            }
            for c in clusters
        ],
    }


def ejecutar_imagen(
    entrada: Path,
    salida: Path | None = None,
    *,
    colores: int = 1,
    lpi: int = 65,
    tintas: str = "negro",
    papel: str = "Kraft marrón",
) -> dict[str, object]:
    """Procesa una imagen (raster, SVG o PDF) y extrae métricas flexo (Módulo 18)."""
    cfg = cargar_flexografia()
    mapa_tintas = {t.id: t.rgb for t in cfg.tintas}
    ids = [t.strip() for t in tintas.split(",") if t.strip()]
    tintas_rgb = tuple(mapa_tintas[tid] for tid in ids[:colores])
    gw = ImagenFlexoEnMemoriaGateway()
    rgba = gw.decodificar(entrada.read_bytes())
    procesada, metricas = simular_flexografia(
        rgba,
        colores=colores,
        lpi=lpi,
        angulos=cfg.angulos_por_colores[colores],
        tintas_rgb=tintas_rgb,
        sustrato_rgb=cfg.sustratos[papel],
    )
    if salida is not None:
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_bytes(gw.codificar_png(procesada))
    return {
        "ancho": procesada.ancho,
        "alto": procesada.alto,
        "colores": colores,
        "lpi": lpi,
        "papel": papel,
        "histograma_8bins": list(metricas.histograma_8bins),
        "cobertura_tinta_pct": metricas.cobertura_tinta_pct,
        "area_tinta_px": metricas.area_tinta_px,
        "perimetro_bordes_px": metricas.perimetro_bordes_px,
        "contraste_desv": metricas.contraste_desv,
    }


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Laboratorio aula-taller (sin LLMs)")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_insp = sub.add_parser("inspeccionar", help="Traza NLP/IR de un mensaje")
    p_insp.add_argument("--texto", required=True, help="Mensaje de entrada")

    p_eval = sub.add_parser("evaluar", help="Evalúa n-grams sobre corpus sintético")
    p_eval.add_argument(
        "--corpus-intenciones",
        action="store_true",
        help="Evalúa data/asistente/intenciones.yaml con validación cruzada 5-fold",
    )
    p_eval.add_argument(
        "--calibrar",
        action="store_true",
        help="Compara n-grams vs k-NN y barre umbrales 0.3..0.8",
    )
    p_eval.add_argument(
        "--incluir-mlp",
        action="store_true",
        help="Incluye perceptrón multicapa (MLP) en Python puro en la comparativa 5-fold",
    )

    p_mod = sub.add_parser(
        "modificar-audio", help="Recorta silencios, normaliza y aplica pre-énfasis"
    )
    p_mod.add_argument("--entrada", type=Path, required=True)
    p_mod.add_argument("--salida", type=Path, required=True)
    p_mod.add_argument("--umbral-silencio", type=float, default=0.01)
    p_mod.add_argument("--pre-enfasis", type=float, default=0.97)

    p_audio = sub.add_parser("audio", help="Genera WAV, analiza FFT/MFCC y clasifica con HMM")
    p_audio.add_argument("--frecuencia", type=float, default=440.0)
    p_audio.add_argument("--salida", type=Path, required=True)
    p_audio.add_argument("--reporte", type=Path, default=None)

    p_sint = sub.add_parser("sintetizar", help="Sintetiza una vocal por formantes a WAV")
    p_sint.add_argument("--vocal", default="a")
    p_sint.add_argument("--f0", type=float, default=120.0)
    p_sint.add_argument("--duracion", type=float, default=0.2)
    p_sint.add_argument("--salida", type=Path, required=True)

    p_rec = sub.add_parser("reconocer", help="Evalúa DTW vs HMM sobre carpetas <etiqueta>/*.wav")
    p_rec.add_argument("--carpeta", type=Path, required=True)

    p_ent = sub.add_parser("entrenar-voz", help="Entrena HMM con .wav y exporta JSON")
    p_ent.add_argument("--carpeta", type=Path, required=True)
    p_ent.add_argument("--salida", type=Path, required=True)
    p_ent.add_argument("--umbral", type=float, default=0.65)

    p_grp = sub.add_parser(
        "agrupar", help="Agrupa textos de intenciones con clustering no supervisado"
    )
    p_grp.add_argument("--metodo", choices=("kmeans", "aglomerativo"), default="kmeans")
    p_grp.add_argument("--k", type=int, default=7)

    p_img = sub.add_parser(
        "imagen", help="Simula flexografía y extrae métricas digitales (Módulo 18)"
    )
    p_img.add_argument("--entrada", type=Path, required=True)
    p_img.add_argument("--salida", type=Path, default=None)
    p_img.add_argument("--colores", type=int, choices=(1, 2), default=1)
    p_img.add_argument("--lpi", type=int, default=65)
    p_img.add_argument("--tintas", default="negro")
    p_img.add_argument("--papel", default="Kraft marrón")
    return parser


def _despachar(args: argparse.Namespace) -> dict[str, object]:
    if args.comando == "inspeccionar":
        return ejecutar_inspeccion(args.texto)
    if args.comando == "evaluar":
        return ejecutar_evaluacion(
            corpus_intenciones=args.corpus_intenciones,
            calibrar=args.calibrar,
            incluir_mlp=args.incluir_mlp,
        )
    if args.comando == "modificar-audio":
        return ejecutar_modificar_audio(
            args.entrada,
            args.salida,
            umbral_silencio=args.umbral_silencio,
            coef_pre_enfasis=args.pre_enfasis,
        )
    if args.comando == "sintetizar":
        return ejecutar_sintesis(args.vocal, args.f0, args.duracion, args.salida)
    if args.comando == "reconocer":
        return ejecutar_reconocimiento(args.carpeta)
    if args.comando == "entrenar-voz":
        return ejecutar_entrenar_voz(args.carpeta, args.salida, args.umbral)
    if args.comando == "agrupar":
        return ejecutar_agrupar(args.metodo, args.k)
    if args.comando == "imagen":
        return ejecutar_imagen(
            args.entrada,
            args.salida,
            colores=args.colores,
            lpi=args.lpi,
            tintas=args.tintas,
            papel=args.papel,
        )
    resultado = ejecutar_audio(args.frecuencia, args.salida)
    if args.reporte is not None:
        args.reporte.parent.mkdir(parents=True, exist_ok=True)
        args.reporte.write_text(json.dumps(resultado, indent=2, ensure_ascii=False), "utf-8")
    return resultado


def main(argv: list[str] | None = None) -> int:
    args = _construir_parser().parse_args(argv)
    resultado = _despachar(args)
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
