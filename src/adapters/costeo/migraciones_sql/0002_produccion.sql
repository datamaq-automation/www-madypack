-- 0002: esquema de producción (solo esquema, sin datos). Portable: MySQL y sqlite.
-- Diseño: docs/referencia/importador-produccion.md. Las filas no se borran: cada importación es una versión.
CREATE TABLE IF NOT EXISTS produccion_mensual (
  periodo CHAR(7) NOT NULL,
  fuente VARCHAR(100) NOT NULL,
  bolsas_buenas INT NOT NULL,
  version_importacion VARCHAR(64) NOT NULL,
  PRIMARY KEY (periodo, fuente)
);
CREATE TABLE IF NOT EXISTS tirada (
  id_tirada VARCHAR(64) NOT NULL PRIMARY KEY,
  fecha DATE NOT NULL,
  medida VARCHAR(40) NOT NULL,
  papel VARCHAR(40) NOT NULL,
  cantidad_buena INT NOT NULL,
  cantidad_mala INT NOT NULL,
  kilos_papel DECIMAL(12, 3) NOT NULL,
  kilos_buenos DECIMAL(12, 3) NOT NULL,
  kilos_malos DECIMAL(12, 3) NOT NULL
);
CREATE TABLE IF NOT EXISTS importacion (
  version VARCHAR(64) NOT NULL PRIMARY KEY,
  fecha DATETIME NOT NULL,
  huella_archivo CHAR(64) NOT NULL,
  conteos VARCHAR(500) NOT NULL
);
