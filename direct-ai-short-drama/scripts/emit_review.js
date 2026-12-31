// In a Node host, send exactly the bytes accepted by audio-preview. No playback verdict.
const {createHash, randomUUID} = require('node:crypto');
const {execFile} = require('node:child_process');
const {readFile} = require('node:fs/promises');
const {join} = require('node:path');
const {promisify} = require('node:util');

async function emitReview(host, report) {
  if (report?.ready !== true || report.review_only !== true || report.mime !== 'audio/wav'
      || report.rate !== 24000 || report.channels !== 1 || !Number.isSafeInteger(report.frames)
      || report.frames <= 0 || report.bytes !== 44 + 2 * report.frames
      || report.seconds !== report.frames / 24000) {
    throw Error('Missing or invalid audio-preview report');
  }
  const wav = await readFile(report.path);
  if (wav.length !== report.bytes || createHash('sha256').update(wav).digest('hex') !== report.sha256
      || wav.toString('latin1', 0, 4) !== 'RIFF' || wav.readUInt32LE(4) !== wav.length - 8
      || wav.toString('latin1', 8, 16) !== 'WAVEfmt ' || wav.readUInt32LE(16) !== 16
      || wav.readUInt16LE(20) !== 1 || wav.readUInt16LE(22) !== 1 || wav.readUInt32LE(24) !== 24000
      || wav.readUInt32LE(28) !== 48000 || wav.readUInt16LE(32) !== 2 || wav.readUInt16LE(34) !== 16
      || wav.toString('latin1', 36, 40) !== 'data' || wav.readUInt32LE(40) !== wav.length - 44) {
    throw Error('Changed or malformed preview. Recheck the original locally.');
  }
  await host.emitAudio('data:audio/wav;base64,' + wav.toString('base64'));
}

// Use the executable itself, including on Windows. Never pass paths through a shell.
async function playReview(host, python, project, input) {
  if (!input?.source || !/^[a-f0-9]{64}$/.test(input.sha256)) throw Error('Missing preview_input');
  const args = ['-B', join(__dirname, 'drama.py'), project, 'audio-preview',
    'audio-' + randomUUID(), input.source, '--sha256', input.sha256];
  const {stdout} = await promisify(execFile)(python, args, {windowsHide: true});
  const report = JSON.parse(stdout);
  if (report.input?.sha256 !== input.sha256) throw Error('Wrong preview source');
  await emitReview(host, report);
}

module.exports = {emitReview, playReview};
