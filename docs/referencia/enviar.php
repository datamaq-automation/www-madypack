<?php
/**
 * MadyPack · Envío del formulario de cotización
 * ---------------------------------------------------------------
 * Recibe el formulario de index.html y:
 *   1. manda un mail con el detalle a MadyPack,
 *   2. manda un mail de confirmación al cliente con el resumen de su pedido,
 *   3. guarda cada pedido en datos/cotizaciones.csv (la base de clientes,
 *      se abre con Excel o Google Sheets).
 *
 * Requisito: hosting con PHP 7.4 o superior (la mayoría lo tiene).
 * Solo hay que revisar el bloque CONFIGURACIÓN.
 */

// ===================== CONFIGURACIÓN =====================
const MAIL_DESTINO      = 'contacto@madypack.com.ar';  // a dónde llegan las cotizaciones
const MAIL_REMITENTE    = 'web@madypack.com.ar';                // casilla del MISMO dominio del sitio (si no, puede caer en spam)
const MAIL_RESPUESTAS   = 'contacto@madypack.com.ar';  // si el cliente responde la confirmación, le llega a esta casilla
const MAIL_CONFIRMACION = true;                                 // false para no mandarle confirmación al cliente
const GUARDAR_CSV       = true;                                 // false si no quieren guardar la base de datos
const MAX_ENVIOS_HORA   = 5;                                    // envíos por hora desde una misma conexión (antispam)
const WHATSAPP_URL      = 'https://api.whatsapp.com/send/?phone=541125794649&text=%C2%A1Hola%21%20Estoy%20en%20su%20web%20y%20quiero%20hacerles%20una%20consulta%20espec%C3%ADfica%20y%20r%C3%A1pida%20sobre%20las%20bolsas%20de%20papel.%20%C2%BFMe%20ayudan%3F&type=phone_number&app_absent=0&utm_source=web';
// =========================================================

header('X-Content-Type-Options: nosniff');
date_default_timezone_set('America/Argentina/Buenos_Aires');

$quiereJson = isset($_SERVER['HTTP_ACCEPT']) && strpos($_SERVER['HTTP_ACCEPT'], 'application/json') !== false;
$dirDatos   = __DIR__ . '/datos';

function responder(bool $ok, bool $json, int $code = 200): void {
    if ($json) {
        http_response_code($code);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['ok' => $ok]);
    } else {
        // Navegador sin JavaScript: vuelve a la página y muestra el mensaje
        header('Location: index.html?' . ($ok ? 'enviado=1' : 'error=1') . '#cotizar', true, 303);
    }
    exit;
}

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    header('Location: index.html#cotizar', true, 303);
    exit;
}

// ---------- Antispam ----------
// 1) Campo trampa: las personas no lo ven; los robots lo completan.
if (!empty($_POST['web'])) responder(true, $quiereJson);           // se le "agradece" al robot y no se envía nada
// 2) Un formulario completado en menos de 3 segundos es casi seguro un robot
//    (el tiempo lo mide la página; sin JavaScript este control no aplica).
$t = (int)($_POST['t'] ?? 0);
if ($t > 0 && $t < 3000) responder(true, $quiereJson);
// 3) Límite de envíos por hora desde una misma conexión.
function superaLimite(string $dir): bool {
    if (!is_dir($dir)) @mkdir($dir, 0750, true);
    $archivo = $dir . '/limite.json';
    $clave   = hash('sha256', ($_SERVER['REMOTE_ADDR'] ?? '') . '|madypack');   // no se guarda la IP, solo una huella
    $ahora   = time();
    $fp = @fopen($archivo, 'c+');
    if (!$fp) return false;
    flock($fp, LOCK_EX);
    $registro = json_decode(stream_get_contents($fp) ?: '{}', true) ?: [];
    foreach ($registro as $k => $marcas) {                               // descarta lo de hace más de una hora
        $registro[$k] = array_values(array_filter($marcas, fn($m) => $m > $ahora - 3600));
        if (!$registro[$k]) unset($registro[$k]);
    }
    $supera = count($registro[$clave] ?? []) >= MAX_ENVIOS_HORA;
    if (!$supera) $registro[$clave][] = $ahora;
    ftruncate($fp, 0); rewind($fp); fwrite($fp, json_encode($registro));
    flock($fp, LOCK_UN); fclose($fp);
    return $supera;
}
if (superaLimite($dirDatos)) responder(false, $quiereJson, 429);

// ---------- Limpieza y validación ----------
function campo(string $k, int $max = 160): string {
    $v = trim((string)($_POST[$k] ?? ''));
    $v = preg_replace('/[\r\n\t]+/', ' ', $v);          // evita inyección de cabeceras
    return mb_substr($v, 0, $max, 'UTF-8');
}
function texto_largo(string $k, int $max = 1000): string {
    $v = str_replace(["\r\n", "\r"], "\n", (string)($_POST[$k] ?? ''));
    $v = preg_replace("/\n{3,}/", "\n\n", trim($v));    // respeta los saltos de línea, sin excesos
    return mb_substr($v, 0, $max, 'UTF-8');
}
$datos = [
    'Nombre y apellido'  => campo('nombre', 120),
    'Empresa'            => campo('empresa', 120),
    'Email'              => campo('email', 160),
    'Celular'            => campo('celular', 40),
    'Cantidad'           => campo('cantidad', 12),
    'Tamaño'             => campo('tamano', 60),
    'Manija'             => campo('manija', 20),
    'Tipo de papel'      => campo('papel', 20),
    'Logo personalizado' => campo('logo', 20),
    'Comentarios'        => texto_largo('mensaje', 1000),
    'Acepta promociones' => (($_POST['novedades'] ?? '') === 'Sí') ? 'Sí' : 'No',
];

$opciones = [
    'Manija'             => ['Con manija', 'Sin manija', 'Mixto'],
    'Tipo de papel'      => ['Kraft', 'Blanco', 'Mixto'],
    'Logo personalizado' => ['Con logo', 'Sin logo', 'Mixto'],
    // Medidas del desplegable "Tamaño" (si se agregan en index.html, sumarlas también acá)
    'Tamaño'             => ['12 x 8 x 19 cm', '12 x 8 x 26 cm', '12 x 8 x 41 cm', '16 x 10 x 24 cm', '22 x 10 x 30 cm',
                             '22 x 10 x 41 cm', '26 x 12 x 36 cm', '28 x 16 x 38 cm', '30 x 12 x 32 cm', '30 x 12 x 41 cm'],
];
foreach ($opciones as $k => $validas) {
    if ($datos[$k] !== '' && !in_array($datos[$k], $validas, true)) $datos[$k] = '';
}

$errores = [];
if ($datos['Nombre y apellido'] === '') $errores[] = 'nombre';
if (!filter_var($datos['Email'], FILTER_VALIDATE_EMAIL)) $errores[] = 'email';
if ($datos['Celular'] !== '' && strlen(preg_replace('/\D/', '', $datos['Celular'])) < 8) $errores[] = 'celular';   // opcional; si lo completan, que sea válido
if ($datos['Cantidad'] !== '') {
    $n = (int)preg_replace('/\D/', '', $datos['Cantidad']);
    if ($n < 1000) $errores[] = 'cantidad';
    $datos['Cantidad'] = number_format($n, 0, ',', '.') . ' unidades';
}
if ($errores) responder(false, $quiereJson, 422);

$fecha = date('d/m/Y H:i');

// ---------- Utilidades para armar los mails ----------
function e(string $s): string { return htmlspecialchars($s, ENT_QUOTES, 'UTF-8'); }

/** Tabla con secciones; $claves define qué campos y en qué orden. */
function tabla(array $datos, array $secciones): string {
    $filas = '';
    foreach ($secciones as $titulo => $claves) {
        $filas .= '<tr><th colspan="2" style="text-align:left;padding:10px;background:#1e3a7b;color:#ffffff;">' . e($titulo) . '</th></tr>';
        foreach ($claves as $k) {
            $v = $datos[$k];
            if ($v === '')            $valor = '<span style="color:#94a3b8;">—</span>';
            elseif ($k === 'Email')   $valor = '<a href="mailto:' . e($v) . '" style="color:#0b6bcb;">' . e($v) . '</a>';
            else                      $valor = nl2br(e($v));
            $filas .= '<tr><th style="text-align:left;vertical-align:top;width:38%;padding:10px;background:#eef1f6;border:1px solid #d6dde8;">' . e($k) . '</th>'
                    . '<td style="padding:10px;border:1px solid #d6dde8;">' . $valor . '</td></tr>';
        }
    }
    return '<table cellpadding="0" cellspacing="0" role="presentation" style="width:100%;border-collapse:collapse;font-size:14px;line-height:20px;">' . $filas . '</table>';
}

function texto_plano(array $datos, array $claves): string {
    $t = '';
    foreach ($claves as $k) $t .= str_pad($k . ':', 22) . ($datos[$k] !== '' ? $datos[$k] : '—') . "\n";
    return $t;
}

function enviar_mail(string $para, string $asunto, string $texto, string $html, string $responderA): bool {
    $limite = 'mp_' . bin2hex(random_bytes(8));
    $cuerpo = "--$limite\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: base64\r\n\r\n"
            . chunk_split(base64_encode($texto))
            . "--$limite\r\nContent-Type: text/html; charset=UTF-8\r\nContent-Transfer-Encoding: base64\r\n\r\n"
            . chunk_split(base64_encode($html))
            . "--$limite--";
    $cabeceras = [
        'MIME-Version: 1.0',
        'Content-Type: multipart/alternative; boundary="' . $limite . '"',
        'From: =?UTF-8?B?' . base64_encode('MadyPack') . '?= <' . MAIL_REMITENTE . '>',
        'Reply-To: ' . $responderA,
        'X-Mailer: PHP/' . PHP_VERSION,
    ];
    return @mail($para, '=?UTF-8?B?' . base64_encode($asunto) . '?=', $cuerpo, implode("\r\n", $cabeceras), '-f' . MAIL_REMITENTE);
}

$secciones = [
    'Datos de contacto'  => ['Nombre y apellido', 'Empresa', 'Email', 'Celular'],
    'Detalle del pedido' => ['Cantidad', 'Tamaño', 'Manija', 'Tipo de papel', 'Logo personalizado', 'Comentarios'],
    'Comunicaciones'     => ['Acepta promociones'],
];

// ---------- 1. Mail para MadyPack ----------
$html = '<!DOCTYPE html><html lang="es"><body style="margin:0;padding:24px;background:#ffffff;">'
      . '<div style="font-family:Arial,Helvetica,sans-serif;color:#0f172a;max-width:640px;">'
      . '<h2 style="margin:0 0 4px;font-size:20px;color:#1e3a7b;">Nueva solicitud de cotización</h2>'
      . '<p style="margin:0 0 16px;font-size:13px;color:#4b5563;">Enviada desde la web el ' . $fecha . ' h</p>'
      . tabla($datos, $secciones)
      . '<p style="margin:16px 0 0;font-size:13px;color:#4b5563;">Respondé este mail para contestarle directo al cliente.</p>'
      . '</div></body></html>';
$texto = "Nueva solicitud de cotización ($fecha)\n\n" . texto_plano($datos, array_keys($datos));
$asunto = 'Cotización web · ' . $datos['Nombre y apellido'] . ($datos['Cantidad'] !== '' ? ' · ' . $datos['Cantidad'] : '');

$enviado = enviar_mail(MAIL_DESTINO, $asunto, $texto, $html, $datos['Email']);

// ---------- 2. Confirmación para el cliente ----------
// Contenido fijo de MadyPack + resumen del pedido. Por seguridad NO incluye los comentarios
// (texto libre): así nadie puede usar el formulario para mandarle mensajes propios a terceros.
$confirmado = false;
if ($enviado && MAIL_CONFIRMACION) {
    $nombre = mb_substr(preg_split('/\s+/', $datos['Nombre y apellido'])[0], 0, 40, 'UTF-8');
    $resumen = [
        'Tu pedido'          => ['Cantidad', 'Tamaño', 'Manija', 'Tipo de papel', 'Logo personalizado'],
        'Tus datos de contacto' => ['Nombre y apellido', 'Empresa', 'Email', 'Celular', 'Acepta promociones'],
    ];
    $c_html = '<!DOCTYPE html><html lang="es"><body style="margin:0;padding:24px;background:#eef1f6;">'
        . '<div style="font-family:Arial,Helvetica,sans-serif;color:#0f172a;max-width:600px;margin:0 auto;background:#ffffff;border-radius:16px;padding:32px;">'
        . '<p style="margin:0 0 24px;font-size:22px;font-weight:bold;color:#1e3a7b;letter-spacing:.5px;">MADYPACK</p>'
        . '<h1 style="margin:0 0 12px;font-size:22px;line-height:30px;color:#1e3a7b;">¡Gracias por contactarte, ' . e($nombre) . '!</h1>'
        . '<p style="margin:0 0 12px;font-size:15px;line-height:24px;color:#4b5563;">Recibimos tu solicitud de cotización. Un asesor de MadyPack va a analizar tu pedido y se va a poner en contacto con vos por e-mail muy pronto.</p>'
        . '<p style="margin:0 0 24px;font-size:15px;line-height:24px;color:#4b5563;">Te dejamos el resumen de lo que nos enviaste. Si querés corregir o sumar algo, respondé este mail.</p>'
        . tabla($datos, $resumen)
        . '<p style="margin:24px 0 16px;font-size:15px;line-height:24px;color:#4b5563;">¿Es urgente? Escribinos por WhatsApp:</p>'
        . '<p style="margin:0 0 32px;"><a href="' . e(WHATSAPP_URL) . '" style="display:inline-block;padding:12px 24px;background:#0b6bcb;color:#ffffff;text-decoration:none;font-weight:bold;font-size:14px;border-radius:8px;">Consultar por WhatsApp</a></p>'
        . '<p style="margin:0;padding-top:16px;border-top:1px solid #d6dde8;font-size:12px;line-height:18px;color:#4b5563;">'
        . 'MadyPack · Cooperativa de trabajo<br>Ruta Panamericana km 36.7, Garín, Buenos Aires<br>'
        . 'atencionalcliente@madypack.com.ar · WhatsApp +54 9 11 2579-4649<br><br>'
        . 'Recibiste este mail porque completaste el formulario de cotización en nuestra web. Si no fuiste vos, podés ignorarlo.<br>'
        . 'Para pedir acceso, corrección o eliminación de tus datos, o darte de baja de las novedades, respondé este mail.</p>'
        . '</div></body></html>';
    $c_texto = "¡Gracias por contactarte, $nombre!\n\n"
        . "Recibimos tu solicitud de cotización. Un asesor de MadyPack va a analizar tu pedido y se va a poner en contacto con vos por e-mail muy pronto.\n"
        . "Si querés corregir o sumar algo, respondé este mail.\n\n"
        . "TU PEDIDO\n" . texto_plano($datos, $resumen['Tu pedido'])
        . "\nTUS DATOS DE CONTACTO\n" . texto_plano($datos, $resumen['Tus datos de contacto'])
        . "\n¿Es urgente? Escribinos por WhatsApp: " . WHATSAPP_URL . "\n\n"
        . "MadyPack · Cooperativa de trabajo\nRuta Panamericana km 36.7, Garín, Buenos Aires\n"
        . "atencionalcliente@madypack.com.ar · WhatsApp +54 9 11 2579-4649\n\n"
        . "Recibiste este mail porque completaste el formulario de cotización en nuestra web. Si no fuiste vos, podés ignorarlo.\n"
        . "Para pedir acceso, corrección o eliminación de tus datos, o darte de baja de las novedades, respondé este mail.\n";
    $confirmado = enviar_mail($datos['Email'], 'Recibimos tu solicitud de cotización · MadyPack', $c_texto, $c_html, MAIL_RESPUESTAS);
}

// ---------- 3. Base de datos de clientes (CSV) ----------
if (GUARDAR_CSV) {
    if (!is_dir($dirDatos)) @mkdir($dirDatos, 0750, true);
    $archivo = $dirDatos . '/cotizaciones.csv';
    $nuevo = !file_exists($archivo);
    if ($fp = @fopen($archivo, 'a')) {
        if (flock($fp, LOCK_EX)) {
            if ($nuevo) {
                fwrite($fp, "\xEF\xBB\xBF");   // para que Excel lea bien los acentos
                fputcsv($fp, array_merge(['Fecha'], array_keys($datos), ['Mail a MadyPack', 'Confirmación al cliente']), ';');
            }
            // Evita que una celda que empieza con = + - @ se ejecute como fórmula en Excel
            $seguro = array_map(fn($v) => preg_match('/^[=+\-@]/', $v) ? "'" . $v : $v, array_values($datos));
            fputcsv($fp, array_merge([$fecha], $seguro, [$enviado ? 'Sí' : 'No', $confirmado ? 'Sí' : 'No']), ';');
            flock($fp, LOCK_UN);
        }
        fclose($fp);
    }
}

responder($enviado, $quiereJson, $enviado ? 200 : 500);
