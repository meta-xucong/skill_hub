// No network, model or microphone. Capture the exact payload that would be sent.
const test = require('node:test');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {mkdtemp, rm, writeFile} = require('node:fs/promises');
const {tmpdir} = require('node:os');
const {join} = require('node:path');
const {emitReview, playReview} = require('../scripts/emit_review.js');

const digest = bytes => createHash('sha256').update(bytes).digest('hex');

async function fixture(t) {
  const dir = await mkdtemp(join(tmpdir(), 'voice-'));
  t.after(() => rm(dir, {recursive:true, force:true}));
  const path = join(dir, 'preview.wav');
  const wav = Buffer.alloc(4844);
  wav.write('RIFF');
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write('WAVEfmt ', 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(24000, 24);
  wav.writeUInt32LE(48000, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write('data', 36);
  wav.writeUInt32LE(4800, 40);
  await writeFile(path, wav);
  const sent = [];
  return {wav, sent, host:{emitAudio: data => sent.push(data)},
    report:{ready:true, review_only:true, path, frames:2400, seconds:.1, bytes:wav.length,
      sha256:digest(wav), mime:'audio/wav', rate:24000, channels:1}};
}

test('send exactly the checked buffer once', async t => {
  const {wav, report, sent, host} = await fixture(t);
  await emitReview(host, report);
  assert.deepEqual(sent, ['data:audio/wav;base64,' + wav.toString('base64')]);
});

test('no attachment after validation if even one sample changed', async t => {
  const {wav, report, sent, host} = await fixture(t);
  wav[45] = 1;
  await writeFile(report.path, wav);
  await assert.rejects(emitReview(host, report));
  assert.equal(sent.length, 0);
});

test('broken header or unverified result cannot reach the emitter', async t => {
  const {wav, report, sent, host} = await fixture(t);
  for (const bad of [{ready:false}, {mime:'audio/mpeg'}, {frames:0}, {seconds:1}, {channels:2}]) {
    await assert.rejects(emitReview(host, {...report, ...bad}));
  }
  for (const pos of [0, 4, 8, 16, 20, 22, 24, 28, 32, 34, 36, 40]) {
    const damaged = Buffer.from(wav);
    damaged[pos] ^= 1;
    await writeFile(report.path, damaged);
    await assert.rejects(emitReview(host, {...report, sha256:digest(damaged)}));
  }
  await assert.rejects(playReview(host, 'unused', 'unused', {source:'unknown.mp4'}));
  assert.equal(sent.length, 0);
});

test('host refusal propagates without another attempt', async t => {
  const {report} = await fixture(t);
  let calls = 0;
  await assert.rejects(emitReview({emitAudio() { calls++; throw Error('refused'); }}, report), /refused/);
  assert.equal(calls, 1);
});
