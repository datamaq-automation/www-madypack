// SPDX-License-Identifier: AGPL-3.0-or-later
import test from 'node:test';
import assert from 'node:assert/strict';
import { base64ABlobPng } from '../../../static/js/asistente/vista_previa_logo.js';

test('base64ABlobPng decodifica un PNG en Blob en memoria', async () => {
  const b64 = Buffer.from([0x89, 0x50, 0x4e, 0x47]).toString('base64');
  const blob = base64ABlobPng(b64);
  assert.equal(blob.type, 'image/png');
  const buf = Buffer.from(await blob.arrayBuffer());
  assert.deepEqual([...buf], [0x89, 0x50, 0x4e, 0x47]);
});
