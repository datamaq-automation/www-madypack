
## Preparar un release sin desplegar (issue #494)
`scripts/release.sh preparar [COMMIT] [--salida CARPETA] [--base RAMA]` arma el paquete del commit (por defecto `origin/develop`) con `empaquetar.sh` y escribe `INFORME.md` al lado: commit, SHA256 del paquete (verificado) y del instalador, hash de la portada en modo original (`MADY_CTA_FILTRO=false`), commits y PR incluidos sobre `origin/main`, y la lista de lo que **no** verifica. No se conecta a ningún servidor ni pide credenciales; el despliegue sigue siendo `scripts/desplegar-produccion.sh` y lo decide el dueño.
