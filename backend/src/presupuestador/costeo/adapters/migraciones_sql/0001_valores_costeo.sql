-- 0001: valores del costeo con historial y vigencia (sin datos). Portable: MySQL y sqlite.
CREATE TABLE IF NOT EXISTS valores_costeo (
  clave VARCHAR(200) NOT NULL,
  desde DATE NOT NULL,
  hasta DATE NULL,
  contenido VARCHAR(500) NOT NULL,
  registrado_por VARCHAR(100) NOT NULL,
  registrado_en DATETIME NOT NULL,
  PRIMARY KEY (clave, desde)
);
