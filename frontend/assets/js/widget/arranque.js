// SPDX-License-Identifier: AGPL-3.0-or-later
// Arranque del widget de Chatwoot (épica #580): pasa el token de la configuración del formulario.
// Solo se incluye en modo asistido (el bloque de filtro de index.html lo publica).
import { montarWidget } from './montaje.js';

montarWidget(window.MP_FORMULARIO && window.MP_FORMULARIO.chatwootToken);
